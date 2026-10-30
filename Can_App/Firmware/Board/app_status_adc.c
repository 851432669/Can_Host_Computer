#include "app_status_adc.h"
#include "app_module_config.h"

static ADC_HandleTypeDef adc;
static uint32_t next_at, started_at;
static uint32_t filtered, raw;
static uint8_t ready, busy, valid, level;

/* 功能：PA4 专用模拟输入，初始化 ADC1 通道4及校准，不驱动 STATUS。
 * 上层：AppModulesStart；下层：HAL ADC/RCC/GPIO；故障仅使本模块不可用。 */
void AppStatusAdcStart(void)
{
    GPIO_InitTypeDef gpio = {0};
    ADC_ChannelConfTypeDef channel = {0};
    RCC_PeriphCLKInitTypeDef clock = {0};
    gpio.Pin = GPIO_PIN_4;
    gpio.Mode = GPIO_MODE_ANALOG;
    gpio.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOA, &gpio);
    clock.PeriphClockSelection = RCC_PERIPHCLK_ADC;
    clock.AdcClockSelection = RCC_ADCPCLK2_DIV2;
    if (HAL_RCCEx_PeriphCLKConfig(&clock) != HAL_OK)
        return;
    __HAL_RCC_ADC1_CLK_ENABLE();
    adc.Instance = ADC1;
    adc.Init.ScanConvMode = ADC_SCAN_DISABLE;
    adc.Init.ContinuousConvMode = DISABLE;
    adc.Init.DiscontinuousConvMode = DISABLE;
    adc.Init.ExternalTrigConv = ADC_SOFTWARE_START;
    adc.Init.DataAlign = ADC_DATAALIGN_RIGHT;
    adc.Init.NbrOfConversion = 1U;
    channel.Channel = ADC_CHANNEL_4;
    channel.Rank = ADC_REGULAR_RANK_1;
    channel.SamplingTime = ADC_SAMPLETIME_239CYCLES_5;
    if (HAL_ADC_Init(&adc) == HAL_OK &&
        HAL_ADC_ConfigChannel(&adc, &channel) == HAL_OK &&
        HAL_ADCEx_Calibration_Start(&adc) == HAL_OK)
        ready = 1U;
}

/* 功能：分时启动/收集转换，四分之一权重滤波并以迟滞门限判断状态。
 * 上层：AppModulesTick；下层：HAL_ADC；不等待转换、不假定未供电等于关机。 */
void AppStatusAdcTick(void)
{
    uint32_t now = HAL_GetTick(), mv;
    if (!ready)
        return;
    if (busy && __HAL_ADC_GET_FLAG(&adc, ADC_FLAG_EOC))
    {
        raw = HAL_ADC_GetValue(&adc);
        mv = (raw * APP_STATUS_VDDA_MV + 2047U) / 4095U;
        filtered = valid ? (filtered * 3U + mv) / 4U : mv;
        valid = 1U;
        if (filtered >= APP_STATUS_HIGH_MV)
            level = 2U;
        else if (filtered <= APP_STATUS_LOW_MV)
            level = 1U;
        HAL_ADC_Stop(&adc);
        busy = 0U;
    }
    if (busy && (uint32_t)(now - started_at) > 10U)
    {
        HAL_ADC_Stop(&adc);
        busy = valid = level = 0U;
    }
    if (!busy && (int32_t)(now - next_at) >= 0)
    {
        busy = HAL_ADC_Start(&adc) == HAL_OK;
        started_at = now;
        next_at = now + APP_STATUS_SAMPLE_MS;
    }
}

/* 功能：上报估算电压，未获得有效采样时返回协议无效标记。
 * 上层：AppDiagnostics；下层：滤波缓存。 */
uint32_t AppStatusMillivolts(void) { return valid ? filtered : 0xFFFFFFFFU; }

/* 功能：上报原始十二位采样值，供上位机与万用表交叉验证。
 * 上层：AppDiagnostics；下层：采样缓存。 */
uint32_t AppStatusRaw(void) { return valid ? raw : 0xFFFFFFFFU; }

/* 功能：输出未知/低电平/高电平，低电平不代表已证实模块关机。
 * 上层：Ec200uTick、AppDiagnostics；下层：迟滞判断缓存。 */
uint32_t AppStatusLevel(void) { return valid ? level : 0U; }
