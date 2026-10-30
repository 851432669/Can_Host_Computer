#ifndef APP_DIAGNOSTICS_H
#define APP_DIAGNOSTICS_H
#include "app_types.h"
#define APP_CMD_DIAGNOSTIC 0x06U
#define APP_CMD_DIAGNOSTIC_ACTION 0x07U
/* ISR只登记命令，Runtime在主循环采样快照和发送应答；查询不触发LED。 */
void AppDiagnosticsRequest(uint8_t command, uint8_t field, uint8_t guard);
void AppDiagnosticsTick(void);
uint32_t AppDiagnosticValue(uint8_t field);
#endif
