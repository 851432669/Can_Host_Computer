# 双电脑分支、PR 与发布规范

维护者：Zeng_weibo。适用仓库：私有 `851432669/Can_Host_Computer`。

A/B 的职责、交付格式、依赖交接和审查方合并步骤见 [HANDOFF.md](HANDOFF.md)。

## 1. 稳定主线与分支树

保留现有 `master`，不额外创建 `main` 或长期开发主线；本机远程别名由原 `main` 统一为 `origin`。
远程别名重命名只影响本机 Git 配置，不改变 GitHub 仓库、默认分支或提交历史。

```text
origin/master                         稳定主线：只通过 PR 集成
├── feat/a/<issue>-<slug>              A 电脑：新增功能 → PR → master
├── fix/a/<issue>-<slug>               A 电脑：修复问题 → PR → master
├── feat/b/<issue>-<slug>              B 电脑：新增功能 → PR → master
├── fix/b/<issue>-<slug>               B 电脑：修复问题 → PR → master
├── docs|test|refactor|chore/...       其他单一职责任务 → PR → master
└── release/vX.Y.Z                    统一版本/日志 PR → master → EXE 与标签

archive/*                            仅本地历史归档，不参与日常合并
vX.Y.Z                               标签，不是开发分支，不覆盖
```

上图是命名规划，不是预先创建这些空分支。`feat/a` 等目录前缀本身不得成为永久分支。
每项任务建立一条完整分支；不要让两台电脑长期各自维护一条分叉主线。
工具生成 `codex/feat/a/...` 等前缀时允许保留，其余规则一致。

## 2. 本次旧分支整理记录（2026-10-24）

| 原本地分支 | 整理后的本地分支 | 相对 v1.2.0 主线的核查结果 |
|---|---|---|
| master | master | 保持默认主线，基线 da9e5ad |
| dev | archive/dev | 主线包含其全部提交，主线领先 17 个提交 |
| master2 | archive/master2 | 主线包含其全部提交，主线领先 32 个提交 |
| backup-before-clean | archive/backup-before-clean | 仍有 1 个主线外提交，必须保留 |
| backup-before-large-file-cleanup | archive/backup-before-large-file-cleanup | 仍有 2 个主线外提交，必须保留 |

独有提交不代表该分支更适合当前产品，不能直接整分支合回主线。
远端旧 `origin/dev` 暂时保留并停用，不删除、不改写；归档分支不自动推送到远端。
本机已归档分支只重命名，不删除提交；如确需恢复，可在确认目标名空闲后反向 `git branch -m`。
本次不移动历史标签，不修改用户已有业务改动、暂存文档、数据库、私钥或 EXE。

## 3. feat 与 fix 必须区分清楚

| 类型 | 使用条件 | 示例 |
|---|---|---|
| feat | 新增用户原先没有的功能或对外能力 | 新增设备查询页面、增加导出格式 |
| fix | 修复已有明确预期行为，不是新增需求 | 修复连接超时、UID 丢失、按钮无响应 |
| refactor | 调整内部结构，对外行为保持不变 | 拆分控制器、复用两版公共逻辑 |
| docs | 仅文档、注释和协作说明 | 更新操作说明、分支规范 |
| test | 仅测试或测试夹具 | 增加掉电恢复用例 |
| chore | 工具链、仓库配置、构建等维护 | 调整打包配置、固定编译器版本 |

改动大不等于 feat：修复复杂缺陷仍是 fix。新页面用 feat，修复现有页面错位用 fix。
紧急修复仍建 fix 分支并优先审查，不获得直接推送 master 的特权。
破坏兼容的改动须明确声明 `BREAKING CHANGE`，先经用户确认，不因类型名自动决定版本。

分支格式：`<type>/<machine>/<issue>-<slug>`，machine 为 `a`、`b` 或发布/审查维护人 `review`。
slug 使用小写英文和连字符；Issue 号写纯数字。以下数字均为示例，不是已创建的任务：

```text
feat/a/12-ticket-center
fix/b/13-login-timeout
refactor/a/14-device-controller
docs/b/15-cloud-guide
codex/chore/review/git-collaboration  本次协作规则初始化，无需虚构 Issue
release/v1.2.1                      版本由发布负责人决定，不能照抄创建
```

## 4. 任务领取和提交约定

- GitHub Issue 写清：执行电脑、需求、允许改动文件、验收条件、测试、依赖 Issue/PR。
- 领取前检查是否已有对应分支/PR，按用户分配的 machine 处理；不要重复领取或替另一电脑改代码。
- 按 auth/UI/设备协议等功能切分任务，公共逻辑同时维护 Local、Cloud；不要一台只改 Local、另一台只改 Cloud。
- 对 main_window.py、协议定义、VERSION 等共享热点指定负责人，不能认为不同模块必然没有冲突。
- PR 小而完整，一项 Issue 一个 PR；发现范围外问题先另报，不顺手扩展或重写整个模块。
- 提交示例：`feat(ui): 新增工单查询入口`、`fix(auth): 修复授权到期判断`、`docs(workflow): 明确双机合并规则`。
- 新提交作者和提交者统一 Zeng_weibo；机器身份写在分支和 Issue 中，不借此改作者名。
- 只 add 明确的任务文件，提交前逐项核对 staged diff。不要复制本机账号库、密钥或 EXE 给另一电脑。

两台电脑各自克隆仓库，不共享 `.git`，不要用网盘同步运行中的工作区。
首次只配置本仓库，不修改全局设置：

```powershell
git remote -v
# 若仅有旧别名 main，且 URL 正确、origin 不存在，再执行；新 clone 默认就是 origin。
git remote rename main origin
git config --local pull.ff only
git config --local push.default simple
git config --local user.name Zeng_weibo
git config --local user.email 851432669@qq.com
```

## 5. 两台电脑的每日开发循环

以下例子在仓库根目录执行，任务名/Issue 号必须替换为真实任务：

```powershell
git status --short
# 必须先确认工作区干净；有既有改动时停下处理，不自动 stash/reset/清理。
git fetch origin
git switch master
git pull --ff-only origin master
git switch -c feat/a/12-ticket-center origin/master

# 完成当前任务并通过相应测试后，只暂存明确文件：
git add -- path/to/changed-file.py
git diff --cached
git commit -m "feat(ui): 新增工单查询入口"

# 仅用户授权推送/开 PR 后执行：
git push -u origin feat/a/12-ticket-center
gh pr create --base master --head feat/a/12-ticket-center
```

PR 描述关联真实 Issue，例如 `Closes #12`；不要对示例编号执行关闭。
每条有写操作的命令失败后立即停止，不能继续执行下一步掩盖错误。

分支开发期间同步主线：

```powershell
git status --short
git fetch origin
git merge origin/master
```

此时应在自己的任务分支，并先处理未提交改动。冲突不能按“全部取我的/对方的”粗暴覆盖。
已经推送/共享的分支优先 merge，不默认 rebase。只有用户明确授权且确认独占后才使用
`--force-with-lease`；普通 `--force` 禁止。审查后有代码变更，必须再次测试和复审。

## 6. 测试、审查与合并

- Local：在 `Local/CanPython_Local` 运行 `python -m unittest discover -s tests -q`。
- Cloud 客户端：在 `Cloud/CanPython_Cloud` 运行同一命令。
- 查看器：在 `Tools/CanAuditViewer` 运行同一命令。
- 发布工具：在 `Tools/ReleaseManager` 运行同一命令。
- 源码 Qt 测试可设置 `$env:QT_QPA_PLATFORM='offscreen'`；不要给打包 EXE 指定已裁剪的 offscreen 插件。
- 修改公共设备逻辑须跑两版测试和一致性检查；修改原生模块/打包逻辑须按 RELEASING.md 运行原生回归。
- 服务器/网页/固件变更在 Issue 中另列对应构建和测试；模型通过不等于真板验证。
- 纯协作文档 PR 可执行 diff/引用/分支检查，并说明为何未跑设备或 GUI 测试。

审查人检查需求是否实现、越权/回归风险、测试可信性、两版兼容、敏感数据与改动范围。
审查结论记录具体 PR head SHA。`--comment` 不等于 `--approve`；同一 GitHub 账号不能正式批准自己创建的 PR。
没有独立审查身份时，先做代码审查评论，由用户确认合并，不伪造强制审查已完成。

推荐确认后使用 squash merge，一个任务形成一个清晰提交；用户未授权时不自动合并/关闭 Issue。
开发 A/B 只负责分支和 PR，不执行合并。合并执行统一交给审查集成方，先核实用户授权，再将已审查完整 SHA
传给 `gh pr merge --squash --match-head-commit`；不使用 --admin/--auto，不默认删除任务分支。
详细前置条件见 HANDOFF.md；head SHA 相同或显示 CLEAN 不能代替集成测试与风险确认。
新提交或解决冲突后，旧结论不能直接沿用。合并后两台电脑开始下一任务前重新同步 master。
删除已合并分支需另行确认，先核对 PR 和剩余提交；squash 后 `git branch --merged` 不能单独证明可删。

当前没有启用完整的服务端保护/必需 CI，本文件是协作约定而非技术门禁。
未来需启用：PR 才能合并、必需测试、讨论解决、更新后重新审查、管理员不绕过；确认账号计划支持后另行配置。
不为了获得免费保护把仓库公开，不在带管理员密钥的日常目录执行不可信 PR 或 CI。

## 7. 统一发布，不让两个 agent 各自改版本

1. 开发 PR 不修改 VERSION/CHANGELOG、不生成正式标签，也不自动发布 EXE。
2. 功能 PR 集成后，由发布负责人汇总批次：fix 对应 patch，feat 通常 minor，破坏兼容通常 major；同批取最高影响级别。
3. 先把最终更新日志交给用户确认，确认后从最新 master 创建 `release/vX.Y.Z`。
4. 在发布分支运行一次 `prepare`，提交版本元数据和确认后的日志，开发布 PR 并审查。
5. 发布 PR 合并后，在干净、同步后的 master 核对发布白名单无改动，再运行 `release`。
6. 当前 release 工具在有白名单改动时会自动提交，不能用它绕过发布 PR；无改动时它复用 HEAD，构建并打标签。
7. 全量/原生回归、EXE 校验全部成功后，才发布标签；推送标签需用户明确授权，不直接推送 master。
8. VERSION、EXE、文件属性和标签一致；正式 EXE 仍平铺 dist，保留版本号，不覆盖已有文件。

```powershell
# 发布负责人在同步后的 master、确认工作区和暂存区干净后只读检查：
python -c "from Tools.ReleaseManager.git_release import changed_sources; print(changed_sources())"
# 必须输出 []，才允许在主线执行 release；不是让你先提交主线改动。
```

协作规范本身的文档修改不自动增加桌面软件版本。本次仍保留 VERSION=1.2.0，不打新发布标签。
