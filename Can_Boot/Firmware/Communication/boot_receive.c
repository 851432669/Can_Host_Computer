#include "boot_receive.h"
#include "boot_indicators.h"
#include "string.h"

/* CAN 中断到主循环的单邮箱交接 */
static volatile BootRxFrame rx_frame;
static volatile uint8_t rx_pending;

/* 功能：适配 HAL 接收中断，静默过滤查询并交接普通帧。
 * 上层：HAL_CAN_IRQHandler（中断适配入口）。
 * 下层：BootIndicatorsRx、HAL_CAN_GetRxMessage。 */
void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle)
{
    CAN_RxHeaderTypeDef header;
    uint8_t data[8];
    uint8_t i;
    if (HAL_CAN_GetRxMessage(handle, CAN_RX_FIFO0, &header, data) == HAL_OK)
    {
        /* 查询途中发生NRST时也不闪LED、不刷新升级空闲计时。 */
        if (header.IDE == CAN_ID_STD && header.RTR == CAN_RTR_DATA &&
            header.StdId == CAN_ID_APP_QUERY && header.DLC >= 1U &&
            (data[0] == CMD_APP_DIAGNOSTIC || data[0] == CMD_APP_DIAGNOSTIC_ACTION))
            return;
        if (!rx_pending)
        {
            rx_frame.header = header;
            for (i = 0U; i < 8U; ++i)
                rx_frame.data[i] = data[i];
            rx_pending = 1U;
        }
        /* GUI周期发送的模式/设备信息查询不触发LED6，其余CAN报文保持原指示。 */
        if (!((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) && (header.StdId == CAN_ID_COMMAND) &&
              (header.DLC >= 1U) && ((data[0] == CMD_INFO) || (data[0] == CMD_DEVICE_INFO))))
            BootIndicatorsRx();
    }
}

/* 功能：在短临界区取出 ISR 单邮箱帧，保持原单帧交接语义。
 * 上层：BootRuntimeTick。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t BootCanTakeFrame(BootRxFrame *frame)
{
    if (!rx_pending)
        return 0U;
    __disable_irq();
    *frame = rx_frame;
    rx_pending = 0U;
    __enable_irq();
    return 1U;
}
