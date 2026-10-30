#ifndef EC200U_H
#define EC200U_H
#include "app_types.h"
typedef struct {
    uint32_t last_ok, timeouts, sim, rssi, registration, attached;
    char imei[16];
    uint8_t ever_ok;
} Ec200uState;
void Ec200uStart(void);
void Ec200uTick(void);
const Ec200uState *Ec200uGet(void);
#endif
