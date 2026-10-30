#ifndef APP_MODE_H
#define APP_MODE_H
#include "app_types.h"
/* Runtime 调用；Indicators 层唯一持有 LED7 的 App 常亮/闪烁策略。 */
void AppModeStart(void);
void AppModeTick(void);
#endif
