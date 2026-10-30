#ifndef APP_TYPES_H
#define APP_TYPES_H

#include "app_config.h"
#include "app_version_config.h"
#include "main.h"

#define CAN_ID_BOOT_COMMAND 0x600U
#define CAN_ID_APP_COMMAND 0x602U
#define CAN_ID_APP_RESPONSE 0x581U
#define APP_CMD_RESET_BOOT 0x03U
#define APP_CMD_INFO 0x04U
#define APP_CMD_DEVICE_INFO 0x05U
#define APP_CONFIRM_DELAY_MS 3000U
#define APP_BASE_ADDRESS APP_VECTOR_ADDRESS
#define APP_SLOT_NUMBER APP_COMPILED_SLOT
#define PARAM_PAGE_ADDRESS UPGRADE_STATE_ADDRESS

extern CAN_HandleTypeDef hcan;

#endif
