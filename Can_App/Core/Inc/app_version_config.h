#ifndef APP_VERSION_CONFIG_H
#define APP_VERSION_CONFIG_H

/* 功能：App 版本的唯一维护入口，常亮和闪烁 Target 共用本文件。
 * 上层：app_version.h、app_types.h；下层：无文件生成或运行时依赖。
 * 只支持手动维护，不使用 JSON、Python 生成脚本或版本管理软件。
 * 发布前只修改下面三个整数，再重新编译并烧录 HEX。
 * 显示格式：型号_主版本号_次版本号，例如 20_20_20，不补前导零。 */
#define APP_MODEL_ID       1
#define APP_VERSION_MAJOR  0
#define APP_VERSION_MINOR  6

/* CAN 及 Flash 描述符保持原 32 位字段，不改变升级认证数据格式。 */
#define APP_VERSION_CODE \
    (APP_MODEL_ID * 1000000U + APP_VERSION_MAJOR * 1000U + APP_VERSION_MINOR)

/* 两级字符串化自动跟随三个数值，避免手动维护文字版本与数值版本不一致。 */
#define APP_VERSION_STRINGIFY_INNER(value) #value
#define APP_VERSION_STRINGIFY(value) APP_VERSION_STRINGIFY_INNER(value)
#define APP_VERSION_TEXT \
    APP_VERSION_STRINGIFY(APP_MODEL_ID) "_" \
    APP_VERSION_STRINGIFY(APP_VERSION_MAJOR) "_" \
    APP_VERSION_STRINGIFY(APP_VERSION_MINOR)

#if (APP_MODEL_ID < 0) || (APP_VERSION_MAJOR < 0) || (APP_VERSION_MAJOR > 999) || \
    (APP_VERSION_MINOR < 0) || (APP_VERSION_MINOR > 999)
#error "App model must be nonnegative; major/minor must be in 0..999"
#endif

/* 用 64 位常量先检查边界，避免 32 位乘法溢出后误通过检查。 */
#if (APP_MODEL_ID * 1000000ULL + APP_VERSION_MAJOR * 1000ULL + APP_VERSION_MINOR) > 0xFFFFFFFFULL
#error "App version code exceeds uint32_t"
#endif
#if (APP_MODEL_ID == 0) && (APP_VERSION_MAJOR == 0) && (APP_VERSION_MINOR == 0)
#error "App version code zero is reserved for unknown"
#endif

#endif /* APP_VERSION_CONFIG_H */
