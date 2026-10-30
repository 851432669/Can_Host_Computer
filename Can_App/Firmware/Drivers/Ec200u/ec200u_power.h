#ifndef EC200U_POWER_H
#define EC200U_POWER_H
#include <stdint.h>

/* 输出动作由AT驱动映射到PB0/PB1；本层只计算时序，不读取或驱动硬件。 */
#define EC_POWER_KEY 1U
#define EC_POWER_RESET 2U
#define EC_POWER_BLOCK_AT 4U
#define EC_POWER_RESTART_AT 8U
#define EC_POWER_INVALIDATE 16U

/* 上层Ec200uStart初始化；Tick接收STATUS(0未知/1低/2高)、近期应答和连续超时数。 */
void Ec200uPowerStart(uint32_t now);
uint8_t Ec200uPowerTick(uint32_t now, uint32_t level,
                        uint8_t responsive, uint8_t failures);
#endif
