#ifndef LC76G_H
#define LC76G_H
#include <stdint.h>
typedef struct {
    int32_t latitude_e7, longitude_e7;
    uint32_t last_sentence, last_fix, utc, speed_cms, satellites, bad_checksum;
    uint8_t seen, fix, quality, rmc_valid;
} Lc76gState;
void Lc76gStart(void);
void Lc76gTick(void);
const Lc76gState *Lc76gGet(void);
void Lc76gParse(char *line, uint32_t now, Lc76gState *state);
uint32_t NmeaUtc(const char *date, const char *time);
uint8_t NmeaUnsigned(const char *text, uint32_t max, uint32_t *out);
uint8_t NmeaSpeed(const char *text, uint32_t *out);
uint8_t NmeaCoordinate(const char *text, char side, int32_t *out);
#endif
