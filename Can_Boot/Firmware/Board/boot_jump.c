#include "boot_jump.h"
#include "boot_vectors.h"
#include "string.h"

/* 清理中断及外设后跳转 App */

/* 功能：关闭 CAN、SysTick 和遗留中断，切换 VTOR/MSP 后进入 App。
 * 上层：BootRuntimeTick、HandleFinish、HandleJumpApp、HandleRollback。
 * 下层：AppIsValid、HAL_CAN_DeInit、HAL_CAN_DeactivateNotification、HAL_CAN_Stop、HAL_DeInit。 */
void JumpToApp(uint32_t address)
{
    /* 跳转前必须关闭外设和中断。替换 MSP 后，由 App 重新配置自己的向量表、
     * 时钟和 CAN。 */
    uint32_t app_stack;
    uint32_t app_reset;
    uint32_t index;
    AppEntryType app_entry;

    if (!AppIsValid(address))
    {
        return;
    }

    app_stack = *(const uint32_t *)address;
    app_reset = *(const uint32_t *)(address + 4U);
    app_entry = (AppEntryType)app_reset;

    (void)HAL_CAN_DeactivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING | CAN_IT_TX_MAILBOX_EMPTY);
    HAL_CAN_Stop(&hcan);
    HAL_CAN_DeInit(&hcan);
    __HAL_RCC_CAN1_FORCE_RESET();
    __HAL_RCC_CAN1_RELEASE_RESET();
    HAL_DeInit();
    __disable_irq();
    SysTick->CTRL = 0U;
    SysTick->LOAD = 0U;
    SysTick->VAL = 0U;
    /* 清除 Boot 遗留的全部使能和待处理中断，防止 App 重新开中断后，在自己的
       CAN 句柄尚未初始化时立即响应旧 CAN 中断。 */
    for (index = 0U; index < 8U; ++index)
    {
        NVIC->ICER[index] = 0xFFFFFFFFU;
        NVIC->ICPR[index] = 0xFFFFFFFFU;
    }
    SCB->VTOR = address;
    __set_CONTROL(0U);
    __set_MSP(app_stack);
    __DSB();
    __ISB();
    app_entry();
}
