#ifndef APP_VERSION_H
#define APP_VERSION_H

/* 单一Primary App版本由 app_versions.json 维护，Keil构建前调用
 * tools/app_version.py 生成下面的头文件。 */
#include "app_version_generated.h"

/* Bootloader 会在镜像中扫描此描述符。版本反码和尾标记可降低普通代码字节被
 * 误识别为版本记录的概率；used 属性用于防止链接器将其删除。 */
#define APP_VERSION_DESCRIPTOR_MAGIC   0x31565041U /* "APV1" */
#define APP_VERSION_DESCRIPTOR_TRAILER 0xC35AA53CU

__attribute__((used, aligned(4)))
static const uint32_t app_version_descriptor[4] = {
  APP_VERSION_DESCRIPTOR_MAGIC,
  APP_VERSION_CODE,
  ~APP_VERSION_CODE,
  APP_VERSION_DESCRIPTOR_TRAILER
};

#if (APP_VERSION_MINOR > 999U) || (APP_VERSION_PATCH > 999U)
#error "APP minor and patch versions must be in the range 0..999"
#endif

#endif /* APP_VERSION_H */
