# EXE 与 Git 版本管理

三款桌面软件共用 `VERSION`，初版 **1.0.0**。STM32 App 固件独立管理。

| 变更 | 命令参数 | 示例 |
|---|---|---|
| Bug 修复 | patch | 1.0.0 → 1.0.1 |
| 新增小功能 | minor | 1.0.1 → 1.1.0 |
| 大更新 | major | 1.1.0 → 2.0.0 |

## 日常发布

在仓库根目录 PowerShell 运行（也可将 python 换为安装的完整路径）：

```powershell
python Tools/ReleaseManager/cli.py prepare patch --message "修复某项问题"
python Tools/ReleaseManager/cli.py release --message "修复某项问题"
```

一次发布只执行一次 prepare，不是每次代码保存或每次编译都增版本。
release 会先测试，提交三款软件的白名单源码，构建并校验 EXE，最后生成 Git 附注标签。
它不会提交已暂存的其他说明书、服务器或固件改动，不会推送远端。
首次 1.0.0 基线直接运行 release，不运行 prepare。

新发布 EXE 直接位于各项目 `dist/`，不再创建版本子目录。
文件名如 `CAN升级上位机_Local_v1.1.3.exe`，区分 Local / Cloud / 查看器，并保留版本号避免覆盖。
历史版本目录保持不动，不自动搬移或删除；旧位置已存在的同版本 EXE 也会阻止重复构建。
软件标题、`--version`、Windows 文件属性与标签 `vX.Y.Z` 一致。
校验清单统一存入仓库根目录 `build/release-manifest_vX.Y.Z.json`（源码提交号、北京时间、大小、SHA256），
不再附加到客户端 dist；每个版本独立留存。
右上角“版本动态”展示内置的 `CHANGELOG.md`，更新根目录履历后重新发布即可同步，
不需要联网下载，也不把设备 App 固件版本混入软件历史。
新文件的 Author/CompanyName、发布清单与新 Git 提交/标签署名统一为 `Zeng_weibo`；
不修改第三方许可证作者，不重写旧 Git 历史。只有用户明确授权时才单独推送远端。
演示 HEX 来自 STM32 编译产物，不包含在桌面源码提交内，清单单独记录其哈希。
第三方 Python/Qt 等依赖由当前环境提供；版本标签不是依赖的离线镜像。

## 单独测试与打包

```powershell
python Tools/ReleaseManager/cli.py status
python Tools/ReleaseManager/cli.py test
python Tools/ReleaseManager/cli.py build local
python Tools/ReleaseManager/cli.py build cloud
python Tools/ReleaseManager/cli.py build viewer
```

build 仅构建，不提交或打标签，不视为正式发布；已有 EXE 禁止覆盖。
发布若中途失败，已成功的源码提交/EXE 会保留，正式标签只在三款都验证成功后生成。
请检查失败原因，不要随意重复发布、删除私钥或强行移动标签。

## 管理员密钥与数据安全

查看器发行目录的 `admin-only/audit_admin_private.dpapi` 只供原 Windows 管理员使用，
独立于 EXE，不提交 Git；跨电脑配发应使用查看器提供的密码加密密钥备份功能。
不要将管理员密钥配发给普通用户，也不要上传到公共代码仓库。
客户端只内置管理员公钥；固件协议内置模块与历史本地授权逻辑保持不变。

注意：旧仓库历史中已跟踪过 LocalAuthAdmin / CloudAuthAdmin 的签发私钥。
本次白名单保护后续提交，不会自动删除旧历史中的文件。当前仓库不要公开或推送到公共远端。
历史清理与签发密钥轮换需要单独规划，不要直接删除正在使用的私钥。
