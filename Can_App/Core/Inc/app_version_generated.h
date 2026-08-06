#ifndef APP_VERSION_GENERATED_H
#define APP_VERSION_GENERATED_H

/* 此文件由 tools/app_version.py 生成，请勿手工修改。 */
#if defined(APP_SLOT_A)
#define APP_VERSION_MAJOR 2U
#define APP_VERSION_MINOR 0U
#define APP_VERSION_PATCH 1U
#define APP_VERSION_CODE  2000001U
#define APP_VERSION_TEXT  "2.0.1"
#define APP_VERSION_SLOT  "A"
#elif defined(APP_SLOT_B)
#define APP_VERSION_MAJOR 1U
#define APP_VERSION_MINOR 1U
#define APP_VERSION_PATCH 1U
#define APP_VERSION_CODE  1001001U
#define APP_VERSION_TEXT  "1.1.1"
#define APP_VERSION_SLOT  "B"
#else
#error "APP_SLOT_A or APP_SLOT_B must be defined"
#endif

#endif /* APP_VERSION_GENERATED_H */
