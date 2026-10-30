#ifndef CAN_APP_APP_BOARD_H
#define CAN_APP_APP_BOARD_H

#include "app_types.h"

/* 时钟 GPIO CAN 板级初始化及错误入口：供上层通过明确接口调用，不暴露模块静态状态。 */
void SystemClock_Config(void);
void AppBoardCanInit(void);
void AppBoardGpioInit(void);
void Error_Handler(void);
#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line);
#endif

#endif
