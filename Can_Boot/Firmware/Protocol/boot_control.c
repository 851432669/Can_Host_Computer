#include "boot_control.h"
#include "boot_flash.h"
#include "boot_indicators.h"
#include "boot_jump.h"
#include "boot_response.h"
#include "boot_upgrade_flag.h"
#include "boot_vectors.h"
#include "string.h"

/* 进入升级和直接运行 App */

/* 功能：放弃当前升级请求并直接跳转可启动 App。
 * 上层：ProcessFrame。
 * 下层：CurrentAppAddress、CurrentAppIsBootable、ErasePage、EraseUpgradeRequest、HAL_Delay、JumpToApp等接口，完整关系见函数体。 */
void HandleJumpApp(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];
    uint8_t status;

    if (!CurrentAppIsBootable(ctx))
    {
        SendResponse(command, STATUS_NO_APP, 0U, 0U);
        return;
    }
    if (UpgradeRequested())
    {
        /* “不升级，运行 App”表示明确放弃已保存任务；先清除续传状态，
           再清除升级请求标志。 */
        status = ErasePage(RESUME_STATE_ADDRESS);
        if (status == STATUS_OK)
            status = EraseUpgradeRequest();
        if (status != STATUS_OK)
        {
            SendResponse(command, status, 0U, 0U);
            return;
        }
    }
    SendResponse(command, STATUS_OK, 0U, 0U);
    HAL_Delay(50U);
    /* 升级请求已经清除，可直接跳转活动App，不再复位并重复等待8秒。 */
    JumpToApp(CurrentAppAddress(ctx));
}

/* 功能：写请求标志，选择下载存储地址并进入升级等待。
 * 上层：ProcessFrame。
 * 下层：BootIndicatorsSelectUpdate、HAL_GetTick、SendResponse、SetUpgradeRequest。 */
void HandleEnterUpdate(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];
    uint8_t status;

    status = SetUpgradeRequest();
    if (status == STATUS_OK)
    {
        ctx->update_selected = 1U;
        ctx->target_address =
            (ctx->image_state == BOOT_IMAGE_STATE_LEGACY_B) ? APP_PRIMARY_ADDRESS : APP_SECONDARY_ADDRESS;
        ctx->update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
        BootIndicatorsSelectUpdate();
    }
    SendResponse(command, status, 0U, 0U);
}
