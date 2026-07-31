#ifndef APP_CONFIG_H
#define APP_CONFIG_H

#include <stdint.h>

#define APP_SLOT_A_ADDRESS    0x08008000U
#define APP_SLOT_B_ADDRESS    0x08013000U
#define APP_SLOT_SIZE         0x0000B000U
#define UPGRADE_STATE_ADDRESS 0x0801E800U
#define UPGRADE_MAGIC         0xB00710ADU

#if defined(APP_SLOT_A) && defined(APP_SLOT_B)
#error "Only one APP_SLOT_x define may be selected"
#elif defined(APP_SLOT_A)
#define APP_COMPILED_SLOT     0U
#define APP_VECTOR_ADDRESS    APP_SLOT_A_ADDRESS
#elif defined(APP_SLOT_B)
#define APP_COMPILED_SLOT     1U
#define APP_VECTOR_ADDRESS    APP_SLOT_B_ADDRESS
#else
#error "Select CAN_App_A or CAN_App_B so APP_SLOT_A/APP_SLOT_B is defined"
#endif

#endif
