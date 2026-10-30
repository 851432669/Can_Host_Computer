#ifndef PARAMETER_STORE_H
#define PARAMETER_STORE_H
#include "app_types.h"
#define PARAMETER_BYTES 16U
typedef struct {
    uint32_t magic, schema, generation;
    uint8_t payload[PARAMETER_BYTES];
    uint32_t crc;
} ParameterRecord;
uint32_t ParameterCrc(const uint8_t *bytes, uint16_t count);
uint8_t ParameterValid(const ParameterRecord *record);
void ParameterPrepare(ParameterRecord *record, uint32_t generation, const uint8_t *payload);
#endif
