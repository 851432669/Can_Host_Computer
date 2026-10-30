#include "lc76g.h"
#include "app_serial.h"
#include "app_module_config.h"

static Lc76gState state;
static char line[160];
static uint16_t used;
static uint8_t discard;

/* 功能：开漏释放 PA7 复位，由定位电源域外部上拉，不向未供电模块灌入3.3V。
 * 上层：AppModulesStart；下层：HAL GPIO。 */
void Lc76gStart(void)
{
    GPIO_InitTypeDef gpio = {0};
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, GPIO_PIN_SET);
    gpio.Pin = GPIO_PIN_7;
    gpio.Mode = GPIO_MODE_OUTPUT_OD;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOA, &gpio);
}

/* 功能：主循环有界收集定位报文，溢出丢整行，超时清除旧定位有效性。
 * 上层：AppModulesTick；下层：AppSerialRead、Lc76gParse、HAL_GetTick。 */
void Lc76gTick(void)
{
    uint8_t byte;
    uint16_t budget = 192U;
    uint32_t now = HAL_GetTick();
    while (budget-- && AppSerialRead(1U, &byte))
    {
        if (byte == '$') { used = discard = 0U; }
        if (byte == '\n')
        {
            line[used] = 0;
            if (!discard) Lc76gParse(line, now, &state);
            used = discard = 0U;
        }
        else if (byte != '\r')
        {
            if (used < sizeof(line)-1U) line[used++] = (char)byte;
            else discard = 1U;
        }
    }
    if (!state.seen || now-state.last_fix > APP_GNSS_STALE_MS)
        state.fix = 0U;
}

/* 功能：提供只读定位缓存，不触发串口操作。
 * 上层：AppDiagnostics；下层：静态缓存。 */
const Lc76gState *Lc76gGet(void) { return &state; }
