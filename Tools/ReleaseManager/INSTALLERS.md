# 签发/日志工具测试安装包

维护者：Zeng_weibo。安装包采用固定NSIS3.13便携编译器，不注册MySQL或其他后台服务。
此入口仅处理根build内已校验的测试候选，不等于正式发布，也不修改VERSION/CHANGELOG或推送Git。

## 工具链

官方压缩包：https://sourceforge.net/projects/nsis/files/NSIS%203/3.13/nsis-3.13.zip/download
官方SHA256：`ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8`。
下载到`build/installer-toolchain/nsis-3.13.zip`，校验后解压到同级`nsis-3.13/`。
不运行系统安装，不修改PATH；编译入口核对压缩包哈希。

## 构建与实际验收

先完成候选EXE构建、自检，仅为管理员工具执行：

```powershell
python -m Tools.ReleaseManager.installer viewer <根build内候选目录>
python -m Tools.ReleaseManager.installer_smoke viewer <同一候选目录>
```

只接受`viewer`；Local、Cloud不生成安装器，仅保留独立EXE。构建中间产物在候选目录`installers/`。
安装器自检通过后，安装包及同次构建的免安装EXE一起交付到`Tools/CanAuditViewer/dist/`，无需每次安装。
文件名保留软件版本号，测试轮次追加`_test<轮次标识>`，不覆盖旧包；校验清单留在根build。
自检在`build/installer-smoke/<随机目录>`执行实际安装、已安装EXE启动/安全检查、卸载及数据保留验证。
安装器`/TESTROOT=`模式跳过真实注册表和开始菜单，不用此模式分发正式安装。

## 安装及数据

默认程序目录为`%LOCALAPPDATA%/Programs/CanHostComputer/Test/viewer`，可在安装页编辑或浏览选择。
只选择程序目录，DB固定放在所选目录，与EXE并列；正常安装仅在当前用户注册卸载入口和开始菜单。
用户主动运行安装器才安装，不自动部署服务器、安装驱动或启动CAN写操作。

管理员签发库为`<程序目录>/issued_authorizations.db`，整库SQLCipher加密，备份在同目录`backups`。
恢复凭据从Windows保管库自动加载，使用独立HKDF上下文派生账本密钥，不输出/创建管理员私钥文件。
缺少匹配凭据时不创建替代库。SQLCipher库与最近两份备份均加密，备份失败明确提示但不伪报已提交签发失败。
初始化标记保存在Windows保管库，主库丢失无备份时停止签发；有有效加密备份则恢复并提示核对最新记录。
上一安装目录和旧AppData加密库优先迁移，再兼容旧标准路径及安装器找到的CAN仓库明文库。
所有记录逐条验签，旧文件不删除。更换安装目录时，安装器记录原安装位置供只读迁移使用。
多份不同签发历史、错误密钥、未知格式或损坏记录均拒绝，不静默选空库或拼接历史。

升级及卸载只处理程序和自己创建的快捷方式/配置，不递归删除运行目录，不删除账本、账号、日志、许可证或保管库。
安装包不携带真实数据库或私钥。换电脑使用管理员功能仍需受控迁移匹配凭据，并保管原账本和备份。
同盘备份不能防整盘丢失；同用户恶意进程、管理员和内存读取仍可能提取运行中的秘密。
当前用户安装模式下，应选择当前用户可写入的目录，数据库失败时不偷偷回退到另一目录。
