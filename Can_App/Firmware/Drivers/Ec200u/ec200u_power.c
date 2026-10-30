#include "ec200u_power.h"
#include "app_module_config.h"

enum { IDLE, KEY, RESET, SETTLING };
static uint8_t phase, low_tracking, attempts, key_issued;
static uint32_t deadline, next_key, next_reset, low_since, last_key;

/* 功能：初始化可重复恢复的模块时序，不依赖“历史上是否曾成功开机”。
 * 上层：Ec200uStart；下层：静态时序状态，不访问GPIO或阻塞主循环。 */
void Ec200uPowerStart(uint32_t now)
{
    phase = IDLE;
    low_tracking = attempts = key_issued = 0U;
    deadline = low_since = last_key = now;
    next_key = now + APP_MODEM_REPLY_STALE_MS;
    next_reset = now + APP_MODEM_NO_REPLY_RESET_MS;
}

/* 功能：按到期时间释放按键/复位，给模块留启动时间；应答恢复后提前恢复AT调度。
 * 上层：Ec200uPowerTick；下层：纯时序及输出动作位。 */
static uint8_t Advance(uint32_t now, uint8_t responsive)
{
    if (phase == KEY || phase == RESET)
    {
        if ((int32_t)(now - deadline) < 0)
            return EC_POWER_BLOCK_AT | (phase == KEY ? EC_POWER_KEY : EC_POWER_RESET);
        phase = SETTLING;
        deadline = now + APP_MODEM_BOOT_WAIT_MS;
    }
    if (!responsive && (int32_t)(now - deadline) < 0)
        return EC_POWER_BLOCK_AT;
    phase = IDLE;
    low_tracking = 0U;
    return EC_POWER_RESTART_AT;
}

/* 功能：STATUS持续低且连续探测失败才重发开机；未知电平不操作，防止盲目切换。
 * 上层：Ec200uTick；下层：Advance、板级配置；不把STATUS低误认为VBAT已供电。
 * 改动：移除一次性power_attempted限制；三次尝试后冷却，支持MCU不断电的模块重上电。 */
uint8_t Ec200uPowerTick(uint32_t now, uint32_t level,
                        uint8_t responsive, uint8_t failures)
{
    if (phase != IDLE)
        return Advance(now, responsive);
    if (responsive)
    {
        attempts = low_tracking = 0U;
        next_key = now + APP_MODEM_REPLY_STALE_MS;
        next_reset = now + APP_MODEM_NO_REPLY_RESET_MS;
        return 0U;
    }
    if (level != 1U)
        low_tracking = 0U;
    else if (!low_tracking)
    {
        low_tracking = 1U;
        low_since = now;
    }
    if (level == 1U && failures >= 2U &&
        (uint32_t)(now - low_since) >= APP_MODEM_STATUS_LOW_MS &&
        (!key_issued || (uint32_t)(now - last_key) >= APP_MODEM_POWER_RETRY_MS) &&
        (int32_t)(now - next_key) >= 0)
    {
        key_issued = 1U;
        last_key = now;
        phase = KEY;
        deadline = now + APP_MODEM_PWRKEY_MS;
        if (++attempts >= APP_MODEM_POWER_TRIES)
        {
            attempts = 0U;
            next_key = now + APP_MODEM_POWER_COOLDOWN_MS;
        }
        else
            next_key = now + APP_MODEM_POWER_RETRY_MS;
        return EC_POWER_KEY | EC_POWER_BLOCK_AT | EC_POWER_INVALIDATE;
    }
    if (level == 2U && failures >= 2U && (int32_t)(now - next_reset) >= 0)
    {
        phase = RESET;
        deadline = now + APP_MODEM_RESET_MS;
        next_reset = now + APP_MODEM_RESET_RETRY_MS;
        return EC_POWER_RESET | EC_POWER_BLOCK_AT | EC_POWER_INVALIDATE;
    }
    return 0U;
}
