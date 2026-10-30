# App 编译与目录迁移说明

## 编译方法

1. 安装 Keil MDK、ARM Compiler 6 和 STM32F1 设备支持包。
2. 在 `Core/Inc/app_version_config.h` 中设置型号、主版本号、次版本号；编译不依赖 Python。
3. 打开 `MDK-ARM/CAN.uvprojx`，选择 `CAN_App_Primary` Target。
4. 如果当前电脑没有工程记录的编译器版本，在 Target 设置中选择本机已安装的兼容 ARM Compiler 6。
5. 执行 Rebuild，BIN、HEX、AXF 和构建日志统一输出到 `MDK-ARM/CAN/Primary/`。

## 为什么换电脑或路径不需要修改命令

工程不再使用固定的 `D:\Keil_v5` 路径，采用 Keil 自带的路径变量：

```text
编译前：无需版本生成命令，版本直接来自 C 配置头文件
编译后："$J\..\bin\fromelf.exe" --bin -o "$L@L.bin" "#L"
```

- `$J`：当前所选编译器的系统头文件目录，通过 `\..\bin` 找到该工具链的 fromelf。
- `$L`：当前 Target 的输出目录。
- `@L`：链接输出的文件名，不包含扩展名。
- `#L`：链接输出 AXF 文件的完整路径。

上述变量含义见 [Keil 官方 Key Sequence 文档](https://www.keil.com/support/man/docs/uv4/uv4_ut_keysequence.asp)。

路径均加双引号，可用于包含空格的目录。移动或复制时请保留整个 `Can_App` 文件夹及其内部目录结构，不要仅复制 `MDK-ARM` 或工程文件。旧输出文件没有删除；后续烧录请选择 `CAN/Primary` 下本次编译生成的文件。

## 保持不变的配置

App 仍固定链接到 Primary 地址 `0x08008000`，空间为 `0xB000`（44 KB）；这属于 STM32 Flash 分区，不是电脑文件路径，不能为迁移工程随意修改。CAN 升级时由 Bootloader 将固件下载到 Secondary，再交换到 Primary。

版本采用“型号_主版本号_次版本号”，当前为 `1_0_0`。唯一维护入口是
`Core/Inc/app_version_config.h` 的 `APP_MODEL_ID`、`APP_VERSION_MAJOR`、`APP_VERSION_MINOR`。
只改三个十进制整数即可，数值编码和文字版本自动跟随。主次版本分别为 0..999，
完整编码必须在 1..4294967295 范围内；例如 `20_20_20` 编码为 `20020020`。

手动修改后重新编译并烧录 HEX，上位机才会读到新版本。不要改固件文件名来模拟版本变化。
两个 LED Target 共用此配置；若需生成不同版本，分别修改配置并编译对应 Target。
Keil 已取消自动生成版本头文件，因此不会覆盖手动修改，也不再维护 Boot 自身版本。

仅保留手动 C 配置；JSON 配置、Python 版本生成脚本及版本管理软件已移除。
Local/Cloud 上位机中的版本解码函数只负责读取和显示 STM32 上报值，不修改 App 版本。
