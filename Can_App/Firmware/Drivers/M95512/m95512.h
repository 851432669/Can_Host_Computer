#ifndef M95512_H
#define M95512_H
#include "app_types.h"
uint8_t M95512Start(void);
uint8_t M95512Status(uint8_t *status);
uint8_t M95512Read(uint16_t address, uint8_t *data, uint16_t count);
uint8_t M95512WritePage(uint16_t address, const uint8_t *data, uint16_t count);
#endif
