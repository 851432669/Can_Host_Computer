#include "app_receive.h"
#include "app_activity.h"
#include "app_info.h"
#include "app_transmit.h"
#include "app_upgrade_scheduler.h"
#include "app_diagnostics.h"

/* HAL 接收回调、静默查询与升级请求分发 */

/* 功能：适配 HAL 接收中断，静默过滤查询并交接普通帧。
 * 上层：HAL_CAN_IRQHandler（中断适配入口）。
 * 下层：AppEchoFrame、AppIndicatorsRx、AppSendDeviceInfo、AppSendInfo、AppUpgradeRequest、HAL_CAN_GetRxMessage。 */
void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle)
{
    CAN_RxHeaderTypeDef header;
    uint8_t data[8];
    if (HAL_CAN_GetRxMessage(handle, CAN_RX_FIFO0, &header, data) == HAL_OK)
    {
        /* GUI后台的模式/设备信息查询保持静默，其余CAN接收仍触发LED6。 */
        if (!((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
              ((header.StdId == CAN_ID_BOOT_COMMAND) || (header.StdId == CAN_ID_APP_COMMAND)) && (header.DLC >= 1U) &&
              ((data[0] == APP_CMD_INFO) || (data[0] == APP_CMD_DEVICE_INFO) ||
               (data[0] == APP_CMD_DIAGNOSTIC) || (data[0] == APP_CMD_DIAGNOSTIC_ACTION))))
            AppIndicatorsRx();
        /* GUI总是先用0x600探测Boot。App运行时必须静默忽略该状态查询，不能把它
         * 当普通帧回显到0x581，否则会同时触发LED6和LED5。 */
        if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) && (header.StdId == CAN_ID_BOOT_COMMAND) &&
            (header.DLC >= 1U) && ((data[0] == APP_CMD_INFO) || (data[0] == APP_CMD_DEVICE_INFO)))
        {
            return;
        }
        if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
            (header.StdId == CAN_ID_APP_COMMAND) && (header.DLC >= 2U) &&
            ((data[0] == APP_CMD_DIAGNOSTIC) || (data[0] == APP_CMD_DIAGNOSTIC_ACTION)))
        {
            AppDiagnosticsRequest(data[0], data[1], header.DLC >= 3U ? data[2] : 0U);
            return;
        }
        if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) && (header.StdId == CAN_ID_APP_COMMAND) &&
            (header.DLC >= 2U) && (data[0] == APP_CMD_RESET_BOOT) && (data[1] == 0xA5U))
        {
            /* Flash 擦除和写入由主循环执行，不能放在本中断服务函数中。 */
            AppUpgradeRequest();
        }
        else if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) && (header.StdId == CAN_ID_APP_COMMAND) &&
                 (header.DLC >= 1U) && (data[0] == APP_CMD_INFO))
        {
            AppSendInfo();
        }
        else if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) && (header.StdId == CAN_ID_APP_COMMAND) &&
                 (header.DLC >= 2U) && (data[0] == APP_CMD_DEVICE_INFO))
        {
            AppSendDeviceInfo(data[1]);
        }
        else if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA))
        {
            /* 普通标准数据帧通过 0x581 原样回显，使 App 运行时仍可验证 CAN 收发。 */
            AppEchoFrame(data, (uint8_t)header.DLC);
        }
    }
}
