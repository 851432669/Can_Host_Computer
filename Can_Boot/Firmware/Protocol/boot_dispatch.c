#include "boot_dispatch.h"
#include "boot_control.h"
#include "boot_data.h"
#include "boot_finish.h"
#include "boot_queries.h"
#include "boot_response.h"
#include "boot_rollback.h"
#include "boot_security_metadata.h"
#include "boot_start.h"
#include "string.h"

/* 协议帧校验及命令分发 */

/* 功能：校验标准帧与 DLC，刷新有效升级报文计时，再分发命令。
 * 上层：BootRuntimeTick。
 * 下层：HAL_GetTick、HandleAbort、HandleData、HandleDeviceInfo、HandleEnterUpdate、HandleFinish等接口，完整关系见函数体。 */
void ProcessFrame(BootContext *ctx, const BootRxFrame *frame)
{
    /* 在此严格执行“安全元数据 -> START -> 顺序 DATA -> FINISH”状态机；
     * 乱序或非预期命令不会推进 Flash 写入状态。 */
    uint8_t command;

    if ((frame->header.IDE != CAN_ID_STD) || (frame->header.RTR != CAN_RTR_DATA) || (frame->header.DLC == 0U))
    {
        return;
    }

    command = frame->data[0];
    /* 仅真正参与升级的报文刷新35秒空闲计时。GUI的CMD_INFO状态轮询不能让
     * STM32永久停留在Boot模式。 */
    if (ctx->update_selected &&
        (((frame->header.StdId == CAN_ID_DATA) && (command == CMD_DATA)) ||
         ((frame->header.StdId == CAN_ID_COMMAND) &&
          ((command == CMD_PROGRESS) || (command == CMD_SEC_NONCE) || (command == CMD_AUTH_TAG) ||
           (command == CMD_START) || (command == CMD_FINISH) || (command == CMD_ABORT)))))
    {
        ctx->update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
    }
    if (frame->header.StdId == CAN_ID_COMMAND)
    {
        if ((command == CMD_JUMP_APP) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
            HandleJumpApp(ctx, frame);
        else if ((command == CMD_ROLLBACK) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
            HandleRollback(ctx, frame);
        else if ((command == CMD_ENTER_UPDATE) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
            HandleEnterUpdate(ctx, frame);
        else if (command == CMD_INFO)
            HandleInfo(ctx, frame);
        else if ((command == CMD_DEVICE_INFO) && (frame->header.DLC >= 2U))
            HandleDeviceInfo(ctx, frame);
        else if (command == CMD_PROGRESS)
            HandleProgress(ctx, frame);
        else if ((command == CMD_SEC_NONCE) || (command == CMD_AUTH_TAG))
            HandleSecNonce(ctx, frame);
        else if ((command == CMD_START) && (frame->header.DLC == 7U))
            HandleStart(ctx, frame);
        else if (command == CMD_FINISH)
            HandleFinish(ctx, frame);
        else if (command == CMD_ABORT)
            HandleAbort(ctx, frame);
        else
            SendResponse(command, STATUS_BAD_CMD, 0U, 0U);
    }
    else if ((frame->header.StdId == CAN_ID_DATA) && (command == CMD_DATA))
        HandleData(ctx, frame);
}
