#ifndef APP_VERSION_H
#define APP_VERSION_H

/*
 * Application software version.
 *
 * Increment these three values before building a new release.  Both Keil
 * targets (CAN_App_A and CAN_App_B) include this file, so a release produces
 * matching A/B images with the same software version.
 */
#define APP_VERSION_MAJOR  1U
#define APP_VERSION_MINOR  0U
#define APP_VERSION_PATCH  0U

/* Must match firmware_versions.version_code on the upgrade server. */
#define APP_VERSION_CODE  ((APP_VERSION_MAJOR * 1000000U) + \
                           (APP_VERSION_MINOR * 1000U) + \
                           APP_VERSION_PATCH)
#define APP_VERSION_TEXT  "1.0.0"

/* Bootloader locates this descriptor in either App slot. */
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
