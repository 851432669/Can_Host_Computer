#include "boot_startup.h"
#include "boot_scheduler.h"

/* 功能：持有升级上下文并驱动主循环，入口不直接处理协议或 Flash。
 * 上层：CMSIS 启动文件；下层：Runtime 层。 */
int main(void)
{
  static BootContext context;
  BootRuntimeStart(&context);
  while (1)
    BootRuntimeTick(&context);
}
