#ifndef PERSISTENCE_H
#define PERSISTENCE_H
#include "parameter_store.h"
typedef struct {
    uint32_t health, parameters, generation, test, errors;
} PersistenceState;
void PersistenceStart(void);
void PersistenceTick(void);
uint8_t PersistenceTest(void);
uint8_t PersistenceSave(const uint8_t *payload);
uint8_t PersistenceAppendEvent(uint32_t code, uint32_t value);
const PersistenceState *PersistenceGet(void);
#endif
