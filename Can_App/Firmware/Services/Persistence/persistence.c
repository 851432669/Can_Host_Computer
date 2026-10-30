#include "persistence.h"
#include "m95512.h"
#include "app_module_config.h"
#include <string.h>

static PersistenceState state;
static ParameterRecord record, verify;
static uint8_t ready, pending, slot, write_slot;
static uint16_t address, cursor, length;
static uint32_t started_at;
static uint8_t test_data[128], test_read[128];
static uint16_t event_index;

/* 功能：只读载入参数双副本；不自动格式化，不破坏未识别的已有内容。
 * 上层：AppModulesStart；下层：M95512Start/Read/Status、ParameterValid。 */
void PersistenceStart(void)
{
    ParameterRecord first, second;
    uint8_t status = 0U, a, b;
    ready = M95512Start();
    if (!ready || !M95512Status(&status)) { ready = 0U; ++state.errors; return; }
    if (!M95512Read(0U, (uint8_t *)&first, 32U) ||
        !M95512Read(128U, (uint8_t *)&second, 32U))
    { ready = 0U; ++state.errors; return; }
    state.health = 1U; /* 读事务完成，但 SPI 无 ACK，不伪报写验成功。 */
    a = ParameterValid(&first); b = ParameterValid(&second);
    if (a || b)
    {
        slot = b && (!a || (int32_t)(second.generation-first.generation) > 0);
        record = slot ? second : first;
        state.parameters = 1U; state.generation = record.generation;
    }
}

/* 功能：显式申请最后128字节写验，不写参数和事件区。
 * 上层：AppDiagnosticsAction；下层：本模块状态机，返回0表示忙或不可用。 */
uint8_t PersistenceTest(void)
{
    uint16_t i;
    if (!ready || pending) return 0U;
    /* 每次反相原内容，避免写保护时旧测试图样恰好相同而误判写入成功。 */
    if (!M95512Read(APP_EEPROM_TEST_ADDRESS, test_data, sizeof(test_data)))
    {
        state.test = 3U; state.health = 0U; ++state.errors;
        return 0U;
    }
    for (i = 0U; i < sizeof(test_data); ++i)
        test_data[i] = (uint8_t)~test_data[i];
    pending = 1U; state.test = 1U;
    cursor = 0U; length = 128U; address = APP_EEPROM_TEST_ADDRESS;
    return 1U;
}

/* 功能：申请参数更新，旧副本在新副本写入和CRC回读验证前不动。
 * 上层：后续参数配置业务接口；下层：ParameterPrepare、PersistenceTick。 */
uint8_t PersistenceSave(const uint8_t *payload)
{
    if (!ready || pending) return 0U;
    ParameterPrepare(&record, state.generation+1U, payload);
    write_slot = state.parameters ? !slot : 0U;
    address = write_slot ? 128U : 0U;
    cursor = 0U; length = sizeof(record); pending = 2U;
    return 1U;
}

/* 功能：提供128条循环事件接口，事件区0x0100至0x10FF，调用方自行限频。
 * 上层：后续事件服务；下层：ParameterPrepare、PersistenceTick；不自动写入。 */
uint8_t PersistenceAppendEvent(uint32_t code, uint32_t value)
{
    uint8_t payload[16] = {0};
    uint32_t now = HAL_GetTick();
    if (!ready || pending) return 0U;
    memcpy(payload, &code, 4U); memcpy(payload+4, &value, 4U); memcpy(payload+8, &now, 4U);
    ParameterPrepare(&record, 0U, payload);
    address = 0x100U + (event_index++ % 128U)*32U;
    cursor = 0U; length = sizeof(record); pending = 3U;
    return 1U;
}

/* 功能：统一收尾，写验成功才提升健康状态；失败保留原参数副本。
 * 上层：PersistenceTick；下层：服务缓存。 */
static void Finish(uint8_t ok)
{
    uint8_t kind = pending & 0x0FU;
    if (!ok) { ++state.errors; state.health = 0U; }
    else state.health = 2U;
    if (kind == 1U) state.test = ok ? 2U : 3U;
    if (kind == 2U && ok)
    {
        state.parameters = 1U; state.generation = record.generation; slot = write_slot;
    }
    pending = 0U;
}

/* 功能：按页拆分写入，WIP分轮轮询并超时，完成后读取比对，不阻塞等待写周期。
 * 上层：AppModulesTick；下层：M95512Read/Status/WritePage、Finish。 */
void PersistenceTick(void)
{
    uint8_t status;
    uint16_t chunk;
    const uint8_t *data;
    if (!pending) return;
    data = (pending & 0x0FU) == 1U ? test_data : (const uint8_t *)&record;
    if (pending & 0x80U)
    {
        if (!M95512Status(&status) || HAL_GetTick()-started_at > 30U)
        { Finish(0U); return; }
        if (status & 1U) return;
        pending &= 0x0FU;
        if (cursor == length)
        {
            uint8_t *out = pending == 1U ? test_read : (uint8_t *)&verify;
            Finish(M95512Read(address, out, length) && memcmp(data, out, length) == 0);
            return;
        }
    }
    chunk = APP_EEPROM_PAGE_SIZE - ((address+cursor) % APP_EEPROM_PAGE_SIZE);
    if (chunk > length-cursor) chunk = length-cursor;
    if (!M95512WritePage(address+cursor, data+cursor, chunk)) { Finish(0U); return; }
    cursor += chunk; started_at = HAL_GetTick(); pending |= 0x80U;
}

/* 功能：向CAN诊断提供只读快照，不进行SPI事务。
 * 上层：AppDiagnostics；下层：服务缓存。 */
const PersistenceState *PersistenceGet(void) { return &state; }
