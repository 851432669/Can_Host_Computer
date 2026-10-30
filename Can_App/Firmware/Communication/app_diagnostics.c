#include "app_diagnostics.h"
#include "app_transmit.h"
#include "persistence.h"

static volatile uint8_t pending, requested_command, requested_field, requested_guard;
static uint32_t snapshot[39];
static uint8_t snapshot_valid;

/* 功能：CAN中断仅登记一个顺序请求，主机逐片等待，避免中断内ADC/SPI。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback；下层：主循环请求邮箱。 */
void AppDiagnosticsRequest(uint8_t command, uint8_t field, uint8_t guard)
{
    if (pending) return;
    requested_command = command;
    requested_field = field;
    requested_guard = guard;
    pending = 1U;
}

/* 功能：查询0号字段锁存同一快照；显式动作只允许保留区EEPROM写验。
 * 上层：AppRuntimeTick；下层：AppDiagnosticValue、PersistenceTest、AppQueueTx。 */
void AppDiagnosticsTick(void)
{
    CAN_TxHeaderTypeDef header = {0};
    uint8_t command, field, guard, i, status = 0U, data[8];
    uint32_t value = 0U, primask;
    if (!pending || HAL_CAN_GetTxMailboxesFreeLevel(&hcan) == 0U) return;
    primask = __get_PRIMASK(); __disable_irq();
    command = requested_command; field = requested_field; guard = requested_guard;
    pending = 0U;
    if (!primask) __enable_irq();
    if (command == APP_CMD_DIAGNOSTIC)
    {
        if (field >= 39U) status = 3U;
        else
        {
            if (field == 0U || !snapshot_valid)
            {
                for (i = 0U; i < 39U; ++i) snapshot[i] = AppDiagnosticValue(i);
                snapshot_valid = 1U;
            }
            value = snapshot[field];
        }
    }
    else if (field != 1U || guard != 0xA5U) status = 3U;
    else if (!PersistenceTest()) status = 2U;
    else value = 1U;
    data[0] = command; data[1] = status; data[2] = field; data[3] = 0U;
    data[4] = (uint8_t)value; data[5] = (uint8_t)(value >> 8);
    data[6] = (uint8_t)(value >> 16); data[7] = (uint8_t)(value >> 24);
    header.StdId = CAN_ID_APP_RESPONSE; header.IDE = CAN_ID_STD;
    header.RTR = CAN_RTR_DATA; header.DLC = 8U;
    AppQueueTx(&header, data, 0U);
}
