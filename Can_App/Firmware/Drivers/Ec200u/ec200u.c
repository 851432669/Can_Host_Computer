#include "ec200u.h"
#include "ec200u_power.h"
#include "app_serial.h"
#include "app_status_adc.h"
#include "app_module_config.h"
#include <string.h>

static Ec200uState state;
static const char *commands[] = {
    "AT\r\n", "ATE0\r\n", "AT+CMEE=2\r\n", "AT+CPIN?\r\n",
    "AT+CSQ\r\n", "AT+CEREG?\r\n", "AT+CGATT?\r\n", "AT+CGSN\r\n"
};
static char line[128];
static uint16_t used;
static uint8_t index_at, waiting, overflow, reply_seen, failures;
static uint32_t deadline, next_at, last_reply;

/* 功能：解析AT应答中的十进制字段，允许空格，拒绝缺失数字和溢出。
 * 上层：ParseLine；下层：纯字符运算，不引入scanf库。 */
static uint8_t Number(const char **text, uint32_t *out)
{
    uint32_t value = 0U;
    uint8_t seen = 0U;
    while (**text == ' ' || **text == '\t') ++*text;
    while (**text >= '0' && **text <= '9')
    {
        if (value > 6553U) return 0U;
        value = value*10U + (uint32_t)(*(*text)++ - '0');
        seen = 1U;
    }
    *out = value; return seen;
}

/* 功能：只解析完整应答行，缓存 SIM/信号/注册/IMEI，不把无 SIM 当 MCU 故障。
 * 上层：Ec200uTick；下层：Number、有界字符串处理及模块缓存。 */
static void ParseLine(void)
{
    uint32_t first, second;
    const char *p;
    if (strcmp(line, "OK") == 0)
    {
        last_reply = HAL_GetTick();
        reply_seen = 1U;
        failures = 0U;
        state.ever_ok = 1U;
        state.last_ok = HAL_GetTick();
        waiting = 0U;
    }
    else if (strstr(line, "ERROR"))
    {
        /* 无SIM也是有效AT应答，不应因业务错误反复重启模块。 */
        last_reply = HAL_GetTick();
        reply_seen = 1U;
        failures = 0U;
        if (strstr(line, "SIM not inserted") || strstr(line, "SIM failure"))
            state.sim = 3U;
        waiting = 0U;
    }
    else if (strncmp(line, "+CPIN:", 6U) == 0)
        state.sim = strstr(line, "READY") ? 1U : (strstr(line, "SIM PIN") ? 2U : 3U);
    else if (strncmp(line, "+CSQ:", 5U) == 0)
    {
        p = line+5; if (Number(&p, &first)) state.rssi = first;
    }
    else if (strncmp(line, "+CEREG:", 7U) == 0)
    {
        p = line+7;
        if (Number(&p, &first))
        {
            while (*p == ' ') ++p;
            if (*p == ',') { ++p; if (Number(&p, &second)) first = second; }
            state.registration = first;
        }
    }
    else if (strncmp(line, "+CGATT:", 7U) == 0)
    {
        p = line+7; if (Number(&p, &first)) state.attached = first;
    }
    else if (strlen(line) == 15U && strspn(line, "0123456789") == 15U)
        memcpy(state.imei, line, 15U);
}

/* 功能：配置原理图上的三极管控制引脚；释放复位/PWRKEY，DTR 保持唤醒。
 * 上层：AppModulesStart；下层：HAL GPIO，不改变 PA6 电源使能。 */
void Ec200uStart(void)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_GPIOB_CLK_ENABLE();
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0 | GPIO_PIN_1, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_2, GPIO_PIN_SET);
    gpio.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOB, &gpio);
    memset(&state, 0, sizeof(state));
    index_at = waiting = overflow = reply_seen = failures = 0U;
    used = 0U;
    state.rssi = state.registration = state.attached = 99U;
    next_at = HAL_GetTick() + 3000U;
    Ec200uPowerStart(HAL_GetTick());
}

/* 功能：把独立电源状态机动作映射到原板三极管，恢复时清除过期网络快照。
 * 上层：Ec200uTick；下层：Ec200uPowerTick、HAL GPIO；不驱动PA4、不复位STM32。 */
static uint8_t PowerTick(uint32_t now)
{
    uint8_t responsive = reply_seen && (uint32_t)(now - last_reply) < APP_MODEM_REPLY_STALE_MS;
    uint8_t action = Ec200uPowerTick(now, AppStatusLevel(), responsive, failures);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, action & EC_POWER_KEY ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_1, action & EC_POWER_RESET ? GPIO_PIN_SET : GPIO_PIN_RESET);
    if (action & EC_POWER_INVALIDATE)
    {
        state.ever_ok = reply_seen = 0U;
        state.sim = 0U;
        state.rssi = state.registration = state.attached = 99U;
    }
    if (action & (EC_POWER_INVALIDATE | EC_POWER_RESTART_AT))
    {
        waiting = index_at = overflow = failures = 0U;
        used = 0U;
        next_at = now;
    }
    return action & EC_POWER_BLOCK_AT;
}

/* 功能：每轮最多处理192字节，AT等待/按键/复位均采用期限状态机。
 * 上层：AppModulesTick；下层：AppSerialRead/Write、ParseLine、PowerTick。 */
void Ec200uTick(void)
{
    uint8_t byte;
    uint16_t budget = 192U;
    uint32_t now = HAL_GetTick();
    while (budget-- && AppSerialRead(0U, &byte))
    {
        if (byte == '\n')
        {
            line[used] = 0;
            if (!overflow && used)
                ParseLine();
            used = overflow = 0U;
        }
        else if (byte != '\r')
        {
            if (used < sizeof(line) - 1U)
                line[used++] = (char)byte;
            else
                overflow = 1U;
        }
    }
    if (PowerTick(now)) return;
    if (waiting && (int32_t)(now - deadline) >= 0)
    {
        ++state.timeouts;
        if (failures < 255U) ++failures;
        waiting = 0U;
    }
    if (!waiting && (int32_t)(now - next_at) >= 0)
    {
        if (AppSerialWrite(commands[index_at]))
        {
            waiting = 1U;
            deadline = now + 1500U;
            next_at = now + 1800U;
            index_at = (index_at + 1U) % 8U;
        }
    }
}

/* 功能：返回只读模块快照，通讯有效性由 last_ok 的新鲜度决定。
 * 上层：AppDiagnostics；下层：静态状态。 */
const Ec200uState *Ec200uGet(void) { return &state; }
