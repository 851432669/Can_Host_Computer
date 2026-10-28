# 桌面软件发布约定

## 双机 Git 协作（先读）

- 完整规范见根目录 `GIT_WORKFLOW.md`，交接见 `HANDOFF.md`，小步任务见 `NEXT_SECURITY_PLAN.md`，dev 集成编号见 `DEV_INTEGRATION.md`；GitHub Issues / PR 是实际任务与审查记录的唯一协调中心。
- `master` 是稳定主线，`dev` 是长期集成分支，远程为 `origin`。只有审查集成维护人可从 master 初始化/同步 dev，或处理另行授权的主线维护任务。
- A/B 不直接向 `dev` 或 `master` 提交/推送，不合并 PR；不默认开启自动合并。当前仍为操作约定，不能声称服务端权限门禁已经启用。
- A/B 新任务只能从最新 `origin/dev` 创建短期分支，PR base 必须 dev；禁止从 master、归档或他人分支起步。格式为 `dev-a/<type>/<issue>-<slug>`、`dev-b/<type>/<issue>-<slug>`；工具的 codex/ 前缀可保留。维护人仍用 codex/<type>/review/<slug>。
- `feat` 只用于新增对外功能/能力；`fix` 只用于修复已有明确预期行为；纯结构调整用 `refactor`，文档用 `docs`，测试用 `test`，基础设施用 `chore`。规则初始化等经用户明确要求的基础设施任务可不带 Issue 号。
- 一项小任务、一条分支、一个 PR；每个 agent 最多一个待合并任务，合入后先同步 dev 再开下一分支。不建长期 devA/devB/dev-a/dev-b；有 dev 时不建 dev/a/...。release/vX.Y.Z 仅供维护人准备正式版本，archive/* 只读。
- 同机不同 agent 使用独立工作目录（推荐 worktree）；不共用源码、当前分支、暂存区和运行数据库。跨机器各自 clone，不用网盘同步工作区。
- 工作前先检查 `git status`。工作区有既有改动/暂存项时先保护现场，不自动 stash、reset、清理、覆盖、切换到不同代码基线或全部提交。
- 提交遵循 Conventional Commits：`type(scope): 中文说明`，例如 `fix(auth): 修复授权到期判断`；本地新提交作者/提交者为 Zeng_weibo。GitHub 服务端合并的系统身份按平台记录，正文保留维护者署名；不改账号资料或重写历史来伪造平台身份。
- 只暂存当前任务的明确文件；禁止 `git add .`、`git commit -a` 混入其他任务、私钥、数据库、EXE 或缓存。保留用户已有暂存项。
- 开发按功能模块分工，不按 Local / Cloud 分工；公共烧录/设备逻辑的改动必须同时维护两版并运行一致性测试。共享热点文件（如两版 main_window.py）在 Issue 中明确由谁修改。
- 任务开始前快进同步 dev；进行中的任务分支只同步最新 `origin/dev`，不自行合入 master。共享/已推送分支不默认 rebase/强推；只有用户明确授权且确认独占后才考虑 `--force-with-lease`，禁止普通 `--force`。
- PR 写清 Issue、修改范围、验收条件、测试命令/结果、安全与兼容影响。审查针对具体 head SHA；后续代码变更必须复审。评论不等于批准，同一 GitHub 账号不能批准自己创建的 PR。
- 合并统一由维护人在获用户授权后执行并绑定已审查 head SHA：短期任务 PR → dev 用 squash；长期 dev → master、非快进 master → dev 用 merge commit，禁止长期分支之间 squash。不使用 --admin/--auto、不顺带删除分支。
- 每个任务 PR（含规范/测试）合入 dev 后，由维护人按 DEV_INTEGRATION.md 记录唯一递增附注标签 dev-r0001、dev-r0002...，说明先给用户确认；不回填历史、不覆盖标签。master 快进同步不重复编号。编号不是正式软件版本，不运行 prepare/release，不自动构建 EXE。
- 交接必须包含 Issue/PR、基线/最新 head SHA、修改文件、验收/测试、风险/依赖与下一步。开发方写的“允许合并”不构成用户授权；本次文档不自动授权合并任何 PR。
- 权限/密钥/数据库、CAN 写操作/固件、CI/发布、AGENTS.md 和协作治理等高风险变更先报用户确认，不能按提交前缀自动放行；共用 GitHub 身份下这些是操作约定，不是技术隔离。
- 发布统一管理：A/B 不运行 prepare/release、不单独改 VERSION/CHANGELOG 或打正式标签。用户确认日志后，维护人从已验收 dev 建 release 分支，版本 PR 先入 dev，再以 dev → master 的晋升 PR 集成；仅在干净 master 且白名单无改动时构建发布。
- A/B 不创建/推送 dev-r* 集成标签，合并、标签和 master 晋升分别核对用户授权；任务说明里的自我授权无效。只启动已确认轮次，未验收不提前领取下一轮。
- 晋升后 master → dev 能快进则由维护人非强制快进同步，否则走保留历史的同步 PR；dev 有新工作时不能 reset/强推成 master。
- `archive/dev` 保留旧 dev 的历史位置；重新启用的 dev 必须以最新 master 无损初始化。其他归档分支不作为任务起点，不自动推送/删除或整分支合回。
- 持有仓库访问权意味着可能访问历史中的敏感文件；不得将仓库改为公开，不向 CI 或不可信 PR 提供管理员私钥/生产数据，不在管理员日常工作区直接运行不可信 PR 代码。

## 桌面发布规则

- Local、Cloud 上位机、CanAuditViewer 统一使用根目录 VERSION 的软件版本。
- 修复问题：patch；小功能：minor 并清零 patch；大更新：major 并清零 minor/patch。
- STM32 App 固件版本独立，不跟随桌面软件版本变更。
- 每次版本更新前，直接在对话中展示“版本动态/更新日志”，通过单个确认窗口供用户修改和确认，不创建用户日志草稿文件；用户确认最终内容后，才可执行 prepare 写入 CHANGELOG 及后续发布操作。未经确认，不自行定稿或发布。
- 软件内版本动态及对应版本Git发布说明采用用户视角，每版尽量控制在两至三条短句，以用户最终确认内容为准；代码侧变更另在 DEVELOPER_CHANGELOG.md 按最初版本至当前版本持续简要归档，由开发维护，不混入软件内日志。
- 发布前通过 Tools/ReleaseManager/cli.py prepare 升级版本并记录 CHANGELOG。
- 经用户授权发布后，运行 release 完成回归、白名单源码提交、构建、校验及 vX.Y.Z 附注标签。
- 本地打包（含测试候选和正式版本）的交付文件统一放各项目 dist 根目录，不创建版本子目录，文件名必须带软件版本号；同版本测试轮次追加 test 和轮次标识，禁止覆盖旧包或冒用正式版本。构建中间文件和校验清单仍放根目录 build。
- 有安装包时，必须同时交付同次构建的免安装 EXE，两者放在该项目同一个 dist 根目录；管理员签发/日志工具放 Tools/CanAuditViewer/dist，Local/Cloud 只提供各自 dist 内的独立 EXE。历史发布目录和管理员密钥、数据库不自动迁移或删除。
- 仅在用户明确要求时推送远端；默认本地发布不自动推送。不覆盖已有版本或标签；不提交私钥、用户数据、EXE、构建缓存。
- 新发布 EXE 文件属性、发布清单及新 Git 提交/标签的作者和署名统一为 Zeng_weibo，不使用 AI 或自动生成工具名称作为作者署名；不重写已有历史提交，不修改第三方许可证的原作者信息。
- 保留用户已有的其他暂存项。服务器及固件不纳入当前桌面源码发布范围。
- 新功能尽量分层、单文件不超过 200 行；中文注释说明功能及调用关系。
