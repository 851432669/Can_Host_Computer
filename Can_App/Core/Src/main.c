#include "app_runtime.h"

/* 功能：初始化 App 并驱动各功能的非阻塞调度。
 * 上层：CMSIS 启动文件；下层：Runtime 层。 */
int main(void)
{
  AppRuntimeStart();
  while (1)
    AppRuntimeTick();
}
