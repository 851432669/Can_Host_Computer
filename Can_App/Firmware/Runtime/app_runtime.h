#ifndef CAN_APP_APP_RUNTIME_H
#define CAN_APP_APP_RUNTIME_H

#include "app_types.h"

/* App 主循环运行编排，无阻塞闪烁延时：供上层通过明确接口调用，不暴露模块静态状态。 */
void AppRuntimeStart(void);
void AppRuntimeTick(void);

#endif
