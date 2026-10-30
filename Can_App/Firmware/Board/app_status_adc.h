#ifndef APP_STATUS_ADC_H
#define APP_STATUS_ADC_H
#include "app_types.h"
void AppStatusAdcStart(void);
void AppStatusAdcTick(void);
uint32_t AppStatusMillivolts(void);
uint32_t AppStatusRaw(void);
uint32_t AppStatusLevel(void);
#endif
