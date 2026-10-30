#ifndef APP_VERSION_H
#define APP_VERSION_H

/* App 版本直接在配置头文件中维护，不依赖 Python 编译前生成。 */
#include "app_version_config.h"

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

#endif /* APP_VERSION_H */
