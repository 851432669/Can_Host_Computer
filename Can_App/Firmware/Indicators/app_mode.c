#include "app_mode.h"

#if APP_LED7_MODE == APP_LED7_MODE_BLINK
static uint32_t next_at;
#endif

/* 功能：接替原 LED14，用 PA9 低电平表示 App 正常运行。
 * 上层：AppRuntimeStart；下层：HAL_GPIO_WritePin、HAL_GetTick。 */
void AppModeStart(void)
{
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
#if APP_LED7_MODE == APP_LED7_MODE_BLINK
    next_at = HAL_GetTick() + 500U;
#endif
}

/* 功能：闪烁 Target 每 500ms 翻转 LED7，普通 Target 保持常亮。
 * 上层：AppRuntimeTick；下层：HAL_GPIO_TogglePin、HAL_GetTick。 */
void AppModeTick(void)
{
#if APP_LED7_MODE == APP_LED7_MODE_BLINK
    if ((int32_t)(HAL_GetTick() - next_at) >= 0)
    {
        HAL_GPIO_TogglePin(GPIOA, GPIO_PIN_9);
        next_at = HAL_GetTick() + 500U;
    }
#endif
}
