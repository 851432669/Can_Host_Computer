#include "parameter_store.h"
#include <string.h>

/* 功能：计算参数/事件记录 CRC32，独立于升级分区和 MCU CRC 外设。
 * 上层：ParameterPrepare、ParameterValid；下层：纯位运算。 */
uint32_t ParameterCrc(const uint8_t *bytes, uint16_t count)
{
    uint32_t crc = 0xFFFFFFFFU;
    uint8_t bit;
    while (count--)
    {
        crc ^= *bytes++;
        for (bit = 0U; bit < 8U; ++bit)
            crc = (crc >> 1) ^ ((crc & 1U) ? 0xEDB88320U : 0U);
    }
    return ~crc;
}

/* 功能：拒绝空白、旧结构和损坏记录，序号仅在 CRC 验证后使用。
 * 上层：PersistenceStart/Tick；下层：ParameterCrc。 */
uint8_t ParameterValid(const ParameterRecord *record)
{
    return record->magic == 0x3150524DU && record->schema == 1U &&
        record->crc == ParameterCrc((const uint8_t *)record, 28U);
}

/* 功能：封装32字节记录，参数双页交替写入，旧有效页在新页验读前保留。
 * 上层：PersistenceSave；下层：ParameterCrc、memcpy。 */
void ParameterPrepare(ParameterRecord *record, uint32_t generation, const uint8_t *payload)
{
    record->magic = 0x3150524DU;
    record->schema = 1U;
    record->generation = generation;
    memcpy(record->payload, payload, PARAMETER_BYTES);
    record->crc = ParameterCrc((const uint8_t *)record, 28U);
}
