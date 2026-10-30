#ifndef APP_SERIAL_H
#define APP_SERIAL_H
#include "app_types.h"
/* 0=EC200U/USART2，1=LC76G/USART3；中断收发与业务解析隔离。 */
void AppSerialInit(void);
uint8_t AppSerialRead(uint8_t port, uint8_t *byte);
uint8_t AppSerialWrite(const char *text);
uint32_t AppSerialErrors(uint8_t port);
#endif
