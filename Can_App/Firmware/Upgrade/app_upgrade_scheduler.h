#ifndef CAN_APP_APP_UPGRADE_SCHEDULER_H
#define CAN_APP_APP_UPGRADE_SCHEDULER_H

#include "app_types.h"

/* 三秒试运行确认与升级复位调度：供上层通过明确接口调用，不暴露模块静态状态。 */
void AppUpgradeStart(void);
void AppUpgradeTick(void);
void AppUpgradeRequest(void);
void AppUpgradeResetIfDue(void);

#endif
