# EXE 与 Git 版本管理

三款桌面软件共用 `VERSION`，初版 **1.0.0**。STM32 App 固件独立管理。

| 变更 | 命令参数 | 示例 |
|---|---|---|
| Bug 修复 | patch | 1.0.0 → 1.0.1 |
| 新增小功能 | minor | 1.0.1 → 1.1.0 |
| 大更新 | major | 1.1.0 → 2.0.0 |

## 日常发布

dev 每个任务 PR 的开发集成编号见 DEV_INTEGRATION.md：使用 dev-r0001 等附注标签及确认后的说明，
不改变本文件的正式 X.Y.Z 规则、不自动 prepare/release、打包或晋升 master。

双机协作规则见根目录 `GIT_WORKFLOW.md`。master 为稳定主线，dev 为开发集成分支，远程为 origin。
A/B 只能从最新 origin/dev 建任务分支，PR → dev，不分别升级版本或发布，不从 master 开发。
下列 prepare 由维护人在用户确认日志后、从已验收 dev 建立的 `release/vX.Y.Z` 分支执行。
版本/日志 PR 先合入 dev，再通过 dev → master 晋升 PR（merge commit）进入主线。
release 仅在已同步、干净的 master 且发布白名单无改动时执行，此时复用 HEAD，不产生主线提交。
晋升后维护人将 master 非强制同步回 dev；若 dev 已有新工作，走保留历史的同步 PR，不覆盖。
若 `changed_sources()` 非空，停止并先通过 PR 集成，不能利用旧 release 的自动提交能力绕过审查。
本节是流程约束，不代表 GitHub 分支保护或自动合并已经启用。

在仓库根目录 PowerShell 运行（也可将 python 换为安装的完整路径）：

```powershell
python Tools/ReleaseManager/cli.py prepare patch --message "修复某项问题"
python Tools/ReleaseManager/cli.py release --message "修复某项问题"
```

一次发布只执行一次 prepare，不是每次代码保存或每次编译都增版本。
release 只接受干净且发布白名单无改动的 master：先测试，再构建并校验三款 EXE，最后生成 Git 附注标签。
它不再隐式提交源码；有已暂存说明书、其他已跟踪改动或未集成源码时直接停止，不推送远端。
首次 1.0.0 基线已经建立，后续一律走已确认日志、版本PR和晋升PR流程。

本地交付的正式及测试 EXE 均直接位于各项目 `dist/`，不创建版本子目录。
Local使用`Local/CanPython_Local/dist`，Cloud使用`Cloud/CanPython_Cloud/dist`，合并管理员工具使用`Tools/CanAuditViewer/dist`。
安装包必须同时提供同次构建的免安装EXE，两者并排放入该项目dist，用户可直接运行EXE进行测试。
同软件版本的测试轮次在文件名追加`_test<轮次标识>`，例如`CAN加密日志查看器_v1.3.0_test20261027-181908-5289cb.exe`；
安装包对应`CAN加密日志查看器_TestSetup_v1.3.0_test20261027-181908-5289cb.exe`。测试后缀不代表正式升级软件版本。
文件名如 `CAN升级上位机_Local_v1.1.3.exe`，区分 Local / Cloud / 查看器，并保留版本号避免覆盖。
历史版本目录保持不动，不自动搬移或删除；旧位置已存在的同版本 EXE 也会阻止重复构建。
软件标题、`--version`、Windows 文件属性与标签 `vX.Y.Z` 一致。
校验清单统一存入仓库根目录 `build/release-manifest_vX.Y.Z.json`（源码提交号、北京时间、大小、SHA256），
不再附加到客户端 dist；每个版本独立留存。
右上角“版本动态”展示内置的 `CHANGELOG.md`，更新根目录履历后重新发布即可同步，
不需要联网下载，也不把设备 App 固件版本混入软件历史。
该用户侧日志每版尽量两至三条短句，直接在对话中展示，通过单个确认窗口让用户修改确认，不创建用户日志草稿文件；确认后才写入CHANGELOG，同版本Git发布说明沿用确认后的内容。
代码侧历史另在根`DEVELOPER_CHANGELOG.md`按最初版本到当前版本简要累积，由开发维护，不在软件内展示。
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
测试候选可先在根build完成构建/自检，再用`python -m Tools.ReleaseManager.candidate_delivery <候选目录> <local|cloud|viewer>`交付到dist；
管理员安装器自检成功后会同步交付安装包和同次免安装EXE，校验记录留在原候选目录。
发布若中途失败，已经集成的源码和构建产物会保留，正式标签只在三款都验证成功后生成。
请检查失败原因，不要随意重复发布、删除私钥或强行移动标签。

## 管理员密钥与数据安全

查看器及签发页自动使用当前Windows凭据保管库中的匹配私钥，运行时只加载到内存。
新构建不生成或复制 `admin-only` 私钥文件，界面不提供私钥选择、生成或备份导出。
历史管理员密钥文件保留不删；仅在受控初始化时导入原匹配私钥到保管库，不轮换日志恢复公钥。
不要将管理员密钥配发给普通用户，也不要上传到公共代码仓库。
客户端只内置管理员公钥；固件协议内置模块与历史本地授权逻辑保持不变。

注意：旧仓库历史中已跟踪过 LocalAuthAdmin / CloudAuthAdmin 的签发私钥。
本次白名单保护后续提交，不会自动删除旧历史中的文件。当前仓库不要公开或推送到公共远端。
历史清理与签发密钥轮换需要单独规划，不要直接删除正在使用的私钥。

## 原生编译及离线完整性校验（1.2.0 已发布）

本阶段说明及边界见 `Tools/ReleaseManager/SECURITY_PHASE1.md`。
在仓库根目录安装固定版本的隔离工具链，不修改全局 Python：

```powershell
python -m pip install --target build/native-toolchain-stable -r Tools/ReleaseManager/native-requirements.txt
python Tools/ReleaseManager/cli.py native local
python Tools/ReleaseManager/cli.py native cloud
python Tools/ReleaseManager/cli.py test-native local
python Tools/ReleaseManager/cli.py test-native cloud
```

源码回归不代替原生回归。后续 build/release 会编译敏感模块，并在原生全量回归通过后打包。
缺少工具链或模块校验失败则停止，不回退 Python；普通用户使用 EXE 不需要安装这些工具。
构建缓存按产品、模块及源码指纹隔离，并禁用跨模块编译对象缓存；链接后核对实际嵌入常量与本次生成数据。
编译中间文件仅留在根 build，禁止加入客户端 dist 或提交 Git。编译成功不替代常量核对及真实原生回归。
`--check-security-components` 仅检查客户端发行包，不登录、不连接服务器、不打开 CAN。

对已有清单作只读校验：

```powershell
python Tools/ReleaseManager/cli.py verify --manifest build/release-manifest_v1.1.3.json --hash-only
```

哈希模式需要先信任清单来源，不证明发布者身份。
管理员日后配发独立发布密钥后，可使用 `sign-manifest --manifest <清单> --private-key <密码加密私钥>`，
并使用 `verify --manifest <清单> --public-key <可信公钥> --signature <签名文件>` 离线验签。
密码交互输入，不写在命令参数中；本阶段没有生成生产发布密钥，也不复用普通账号授权密钥。

## 实际 EXE 自检门禁（1.3.0）

构建后自动执行本版本 EXE 的 --version 及安全组件自检；查看器执行隐藏窗口初始化自检。
客户端自检还实际执行合成黄金向量的AES/HMAC/认证解密，避免遗漏密码学后端依赖。
只接受对应产品/版本的 ASCII 成功标识与退出码0，超时、缺标识、版本不符或哈希变化均停止。
临时 AppData、数据目录及隔离 DLL/Qt 环境下运行，不登录、不联网、不打开 CAN；
查看器自检不加载管理员私钥、不扫描真实日志，普通启动行为保持不变。

finalize 在标签前重新校验三款实际 EXE、重新运行自检、重新检查主线和源码；
不接受缺少某产品、旧成功记录或构建期间提交变化。全部清单写入先完成，正式Git标签为最后动作；
候选清单中出现预定标签名并不证明标签已存在，仍需核对Git实际标签。失败不自动重试或覆盖已有 EXE/标签。
自检记录放根 build/smoke-<product>_v<version>.json，正式清单同时记录与 EXE 哈希绑定的最终自检结果。
标准输出与诊断输出独立捕获：版本/成功标识只能出现在stdout，stderr仅保留诊断，不能伪装成功。
版本查询要求stdout有且仅有一个完整ASCII版本行且值正确；其他行原样保留，不把附带诊断当成版本。
失败也记录本次输出、退出码及状态，不以自动重试掩盖失败；超过上限只保留有界内容并拒绝发布。
这些检查只验证受信任源码的发行路径，不是用于执行陌生 EXE 的安全沙箱，也不等于发布者签名。

授权及密钥接口调用、兼容边界、残余风险和下一步见 Tools/ReleaseManager/SECURITY_CHAIN.md。

## 共享账号与管理员工具扩展（开发中）

viewer 入口已包含本地授权签发页。源码白名单加入 Local/LocalAuthAdmin 的代码/测试，
继续排除其 keys、data、applicant、dist、build、私钥和数据库。构建不自动复制管理员资料。
Local account_grant 与 Cloud account_license 加入原生安全白名单，两版对应的 runtime 白名单同步。
原生验证可传输出子目录，限于 build/native/<产品> 内；任务31的构建不替换已有默认profile。
Cloud服务器源码仍不属于桌面发行白名单，需另行验收和部署；不将桌面打包成功当作云端已上线。
当前 VERSION 保持1.3.0；新增能力的正式版本与日志由用户确认后再 prepare/release。
