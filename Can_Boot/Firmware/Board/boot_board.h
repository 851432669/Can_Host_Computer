#ifndef CAN_BOOT_BOOT_BOARD_H
#define CAN_BOOT_BOOT_BOARD_H

#include "boot_types.h"

/* 时钟 GPIO CAN 参数和故障停机：供上层通过明确接口调用，不暴露模块静态状态。 */
void SystemClock_Config(void);
void BootBoardCanInit(void);
void BootBoardGpioInit(void);
void Error_Handler(void);
#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line);
#endif

#endif
