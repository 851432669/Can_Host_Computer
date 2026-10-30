#include "app_info.h"
#include "app_confirmation.h"
#include "app_transmit.h"

/* 静默状态查询、UID 及版本上报 */

/* 功能：按协议 v2 静默上报 Primary 状态及 App 版本。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback。
 * 下层：AppQueueTx、AppReadBootImageState。 */
void AppSendInfo(void)
{
    /* 协议v2上报Primary角色；GUI不再把物理存储区误当成两个独立App。 */
    CAN_TxHeaderTypeDef header = {0};
    const uint32_t version = APP_VERSION_CODE;
    uint8_t data[8] = {APP_CMD_INFO,
                       0U,
                       AppReadBootImageState(),
                       2U, /* Primary/Secondary Swap information protocol version. */
                       (uint8_t)version,
                       (uint8_t)(version >> 8),
                       (uint8_t)(version >> 16),
                       (uint8_t)(version >> 24)};
    header.StdId = CAN_ID_APP_RESPONSE;
    header.IDE = CAN_ID_STD;
    header.RTR = CAN_RTR_DATA;
    header.DLC = 8U;
    AppQueueTx(&header, data, 0U);
}

/* 功能：分片上报 STM32 UID、Flash 和 App 版本，查询不触发 LED。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback。
 * 下层：AppQueueTx。 */
void AppSendDeviceInfo(uint8_t part)
{
    /* 经典 CAN 每帧只有 8 字节，因此 96 位 UID 分为第 1～3 片返回；
     * 第 4 片返回当前编译的 App 版本码。 */
    CAN_TxHeaderTypeDef header = {0};
    uint8_t data[8] = {APP_CMD_DEVICE_INFO, 0U, part, 0U, 0U, 0U, 0U, 0U};
    uint32_t value = 0U;
    if (part == 0U)
    {
        uint32_t flash_kb = *(const uint16_t *)0x1FFFF7E0U;
        if (flash_kb > 255U)
            flash_kb = 255U;
        value = 1U | (1U << 8) | (flash_kb << 24);
    }
    else if ((part >= 1U) && (part <= 3U))
        value = *(const uint32_t *)(0x1FFFF7E8U + ((uint32_t)(part - 1U) * 4U));
    else if (part == 4U)
        value = APP_VERSION_CODE;
    else
        data[1] = 3U;
    data[4] = (uint8_t)value;
    data[5] = (uint8_t)(value >> 8);
    data[6] = (uint8_t)(value >> 16);
    data[7] = (uint8_t)(value >> 24);
    header.StdId = CAN_ID_APP_RESPONSE;
    header.IDE = CAN_ID_STD;
    header.RTR = CAN_RTR_DATA;
    header.DLC = 8U;
    AppQueueTx(&header, data, 0U);
}
