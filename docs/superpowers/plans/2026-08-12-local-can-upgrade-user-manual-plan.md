# CAN升级上位机（Local离线版）中英双语使用说明书实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 根据当前 Local 离线版上位机和授权签发工具，生成一份仿参考 Word 风格、可供普通用户和授权管理员实际操作的中英双语详细使用说明书。

**Architecture:** 采用“参考模板证据 + 当前源码事实 + 独立内容模型 + DOCX 构建脚本 + 结构/视觉 QA”的流水线。保留参考文档的 A4、双封面、修订表、双语目录、页眉页脚和工程手册风格，但用当前 Local 业务事实重写正文；所有缺失截图以可替换的行内占位框表示，避免使用旧版截图造成误导。

**Tech Stack:** Bundled Python 3、python-docx、OOXML、Pillow、Word COM（若当前登录会话可用）、文档技能包审计/渲染脚本。

## Global Constraints

- 仅覆盖 `Local/` 离线版，不混入 Cloud 云端注册、网页审核、`.canlic` 或在线登录流程。
- 中英双语；操作步骤先中文、后英文，编号和含义一一对应。
- 同册包含普通用户与管理员签发流程；管理员章节明确标注“仅限授权管理员”。
- 参考文件 `Local/VCU3.0刷写上位机_使用说明书.docx` 必须保持字节不变。
- 事实优先级：当前 Local 源码 > 当前 Local 测试 > 当前 Local README/ARCHITECTURE > 打包目录 > 旧手册。
- 不写入真实密码、Ed25519 私钥内容、固件 AES/HMAC 密钥内容或其他生产秘密。
- 截图缺失时使用双语占位框，不虚构当前界面，不误用旧版界面。
- 最终文件名固定为 `CAN升级上位机（Local离线版）使用说明书_V1.0_中英双语.docx`。
- 最终 DOCX 必须经过结构审计；渲染条件可用时逐页渲染检查，否则明确记录 LibreOffice/Word 自动化不可用的限制并使用替代结构 QA。

---

## 文件结构

- Create: `tmp/vcu_manual_authoring/artifact.md` — 参考 DOCX 的页面、样式、组件、槽位和保真约束。
- Create: `tmp/vcu_manual_authoring/manual_content.yaml` — 中英文章节、步骤、警告、表格和图位的单一内容源。
- Create: `tmp/vcu_manual_authoring/build_manual.py` — 根据内容模型和参考视觉标记生成 DOCX。
- Create: `tmp/vcu_manual_authoring/verify_manual.py` — 检查标题、双语配对、占位框、敏感内容、目录字段和 OOXML 结构。
- Create: `tmp/vcu_manual_authoring/qa/` — 参考/最终渲染、审计和检查结果；仅作为内部 QA。
- Create: `CAN升级上位机（Local离线版）使用说明书_V1.0_中英双语.docx` — 最终交付物。

## Task 1: 提炼参考 Word 模板

**Files:**
- Create: `tmp/vcu_manual_authoring/artifact.md`
- Read: `Local/VCU3.0刷写上位机_使用说明书.docx`
- Read: `tmp/vcu_manual_authoring/reference_paragraphs.json`
- Read: `tmp/vcu_manual_authoring/reference_styles.json`
- Read: `tmp/vcu_manual_authoring/reference_tables.json`
- Read: `tmp/vcu_manual_authoring/reference_package.json`

**Interfaces:**
- Consumes: 参考 DOCX 和现有结构化审计结果。
- Produces: `artifact.md`，供构建器确定页面、标题、正文、表格、页眉页脚、图题和占位框规则。

- [ ] **Step 1: 记录参考文件身份与结构**

在 `artifact.md` 记录：绝对路径、SHA-256 `27626662E63B7C4ACA234BD66530D32F515361519B3811B30B81D929EEC981A5`、8 个 section、48 个媒体文件、A4 页面和各 section 边距。

- [ ] **Step 2: 记录视觉角色**

从参考 styles、paragraphs 和 OOXML 中记录中文/英文封面、修订表、目录、Heading 1/2/3、正文、图题、表格、页眉横幅、内部文件提示、页脚和页码的准确字体、字号、段距、对齐、边框、底纹及分页行为。

- [ ] **Step 3: 记录内容流与可复用组件**

明确双封面 → 双语修订履历 → 双语目录 → 分章正文 → 图片/图题 → 附录的顺序，并定义截图占位框、警告框、检查表、权限对照表和故障表如何从参考样式派生。

- [ ] **Step 4: 记录保真与允许偏离项**

允许正文扩展到 35–50 页、重新生成目录和替换全部旧版业务正文；必须保持 A4、双语开篇、正式工程手册风格、页眉页脚层级和黑色主视觉。

- [ ] **Step 5: 验证参考文档未变化**

Run:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\Local\VCU3.0刷写上位机_使用说明书.docx'
```

Expected: SHA-256 为 `27626662E63B7C4ACA234BD66530D32F515361519B3811B30B81D929EEC981A5`。

## Task 2: 核验当前 Local 业务事实

**Files:**
- Read: `Local/CanPython_Local/app/auth/service.py`
- Read: `Local/CanPython_Local/app/auth/store.py`
- Read: `Local/CanPython_Local/app/auth/permissions.py`
- Read: `Local/CanPython_Local/app/gui/login_window.py`
- Read: `Local/CanPython_Local/app/gui/main_window.py`
- Read: `Local/CanPython_Local/app/gui/pages/connection_page.py`
- Read: `Local/CanPython_Local/app/gui/pages/flash_page.py`
- Read: `Local/CanPython_Local/app/gui/pages/user_page.py`
- Read: `Local/CanPython_Local/app/gui/widgets/usage_history.py`
- Read: `Local/CanPython_Local/app/gui/widgets/date_range_selector.py`
- Read: `Local/CanPython_Local/app/services/bootloader.py`
- Read: `Local/CanPython_Local/app/firmware_tools/codec.py`
- Read: `Local/CanPython_Local/app/canbus/hardware.py`
- Read: `Local/CanPython_Local/app/gui/config.py`
- Read: `Local/CanPython_Local/app/storage/audit.py`
- Read: `Local/LocalAuthAdmin/main.py`
- Read: `Local/LocalAuthAdmin/issuance_store.py`
- Read: corresponding tests in `Local/CanPython_Local/tests/` and `Local/LocalAuthAdmin/tests/`

**Interfaces:**
- Consumes: 当前实现和测试。
- Produces: 已核验的流程字段、UI 标签、状态、错误和安全约束，写入 `manual_content.yaml`。

- [ ] **Step 1: 核验账号与申请类型**

列出注册、忘记密码/重置密码、授权延期申请的实际入口、字段、文件扩展名、导入条件、一次性约束、机器绑定和错误提示。

- [ ] **Step 2: 核验管理员签发行为**

列出管理员工具的申请读取、角色选择、天数设置、账号去重、签发输出、历史数据库和私钥异常。

- [ ] **Step 3: 核验权限**

确认普通用户与管理员的功能矩阵，特别是 App 切换按钮的隐藏和控制器二次权限校验。

- [ ] **Step 4: 核验 CAN 连接选项**

确认硬件型号、通道范围、显示波特率、驱动路径、连接成功定义和设备应答超时含义。

- [ ] **Step 5: 核验固件、密钥与烧录状态机**

确认 BIN/HEX/IHX 解析、A/B 地址范围、容量、向量表、48 字节密钥、自动 App→Boot、擦除非活动槽、断点续传、HMAC/CRC/向量表校验、成功与失败提示。

- [ ] **Step 6: 核验历史和本地路径**

确认 SQLite/日志路径、每页条数、筛选条件、耗时记录、异常中断恢复和密钥指纹行为。

- [ ] **Step 7: 运行事实相关测试**

Run:

```powershell
& 'C:\Users\zeng_weibo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m pytest `
  Local\CanPython_Local\tests\test_local_auth.py `
  Local\CanPython_Local\tests\test_permissions.py `
  Local\CanPython_Local\tests\test_audit_history.py `
  Local\CanPython_Local\tests\test_gui_history.py `
  Local\LocalAuthAdmin\tests\test_issuance_store.py -q
```

Expected: 测试全部通过；失败时先判断是环境缺失还是事实假设错误，不将失败断言写入手册。

## Task 3: 编写中英双语内容模型

**Files:**
- Create: `tmp/vcu_manual_authoring/manual_content.yaml`
- Read: `docs/superpowers/specs/2026-08-12-local-can-upgrade-user-manual-design.md`

**Interfaces:**
- Consumes: 已批准规格和 Task 2 的已核验事实。
- Produces: 构建器可迭代读取的章节、段落、步骤、表格、警告、检查表和图位数据。

- [ ] **Step 1: 写前置页内容**

定义中英文封面标题、文档版本、编制信息、内部文件提示、修订履历、目录标题、阅读对象和标识说明。

- [ ] **Step 2: 写 19 章内容**

按规格中的章节结构，为每章写：目的、适用角色、前置条件、中文步骤、对应英文步骤、成功判定、注意/警告、常见失败和恢复动作。

- [ ] **Step 3: 写用户端端到端流程**

确保注册、管理员签发、用户导入、首次登录形成闭环；忘记密码和延期各自形成独立闭环，不使用“同上”省略关键步骤。

- [ ] **Step 4: 写管理员端端到端流程**

确保申请核验、角色/天数、账号查重、签发、输出、签发历史、数据库备份和私钥安全均可独立执行。

- [ ] **Step 5: 写完整烧录流程**

覆盖烧录前检查、连接、固件、密钥、开始、自动进入 Boot、擦除、传输、断点续传、认证、槽位切换、运行 App、记录核对和失败恢复。

- [ ] **Step 6: 写附录和表格**

生成角色权限表、硬件/通道表、文件类型表、状态提示表、路径表、交付清单、烧录检查表、故障矩阵和中英术语表。

- [ ] **Step 7: 写截图占位清单**

至少包含规格列出的登录、注册、申请、签发、导入、用户中心、重置、延期、CAN、历史、固件、密钥、烧录、续传、App 切换和日志界面；每项包含图号、双语图题、建议截图内容和建议宽度。

- [ ] **Step 8: 运行内容静态检查**

检查中文和英文数量配对、步骤编号连续、无 `TBD`/`TODO`、无 Cloud 专有术语、无旧 `license.lic` 主流程、无真实秘密。

## Task 4: 构建 DOCX

**Files:**
- Create: `tmp/vcu_manual_authoring/build_manual.py`
- Create: `CAN升级上位机（Local离线版）使用说明书_V1.0_中英双语.docx`
- Read: `tmp/vcu_manual_authoring/artifact.md`
- Read: `tmp/vcu_manual_authoring/manual_content.yaml`

**Interfaces:**
- Consumes: 模板证据和内容模型。
- Produces: 可编辑、可更新目录、带图位和页码的最终 DOCX 候选文件。

- [ ] **Step 1: 建立文档基线**

构建器从参考 DOCX 的视觉标记派生样式，创建新文档而不修改参考文件；显式设置 A4、边距、页眉/页脚距离、字体和段落节奏。

- [ ] **Step 2: 定义真实样式和编号**

创建/规范化 Title、Subtitle、Heading 1/2/3、中文正文、英文正文、图题、表题、警告、注意、代码/路径和表格文字样式；步骤使用真实 Word 编号定义。

- [ ] **Step 3: 构建双封面和修订履历**

写入中文封面、英文封面、双语修订表，并保留参考文档正式工程手册风格。

- [ ] **Step 4: 构建目录**

插入目录字段或确定性静态目录；所有章节使用真实 Heading 样式，设置 Word 打开时更新字段。

- [ ] **Step 5: 构建章节组件**

按内容模型写入章节、双语步骤、警告框、注意框、表格、清单和附录；避免连续多页无视觉锚点的密集文字。

- [ ] **Step 6: 构建截图占位框**

用行内图形或单元格组件创建浅灰边框占位，写入“待补截图 / Screenshot pending”、截图内容提示和图号；图题与占位同页。

- [ ] **Step 7: 添加页眉页脚与页码**

复用参考品牌横幅或其等效元素，加入内部文件提示和 `PAGE` 字段；封面与正文使用正确的不同首页/分节逻辑。

- [ ] **Step 8: 保存候选文件并检查打开性**

使用 bundled Python 的 `python-docx` 重新打开候选 DOCX，确认没有包损坏或缺失关系。

## Task 5: 结构化验证

**Files:**
- Create: `tmp/vcu_manual_authoring/verify_manual.py`
- Create: `tmp/vcu_manual_authoring/qa/verification.json`
- Read: `CAN升级上位机（Local离线版）使用说明书_V1.0_中英双语.docx`

**Interfaces:**
- Consumes: DOCX 候选文件和设计规格。
- Produces: 机器可读的 QA 结果；任何失败均阻止交付。

- [ ] **Step 1: 检查完整性和结构**

验证 DOCX 可打开、section/页眉/页脚存在、Heading 1/2/3 使用正确、目录字段存在、PAGE 字段存在、表格列宽和图位组件有效。

- [ ] **Step 2: 检查内容覆盖**

验证 19 章全部出现，注册/重置/延期/管理员签发/CAN/固件/密钥/烧录/A-B/历史/故障/维护均有中英文内容。

- [ ] **Step 3: 检查术语和范围**

禁止出现 Cloud 主流程术语：`在线注册`、`网页审核`、`offline.canlic`、`.canlic`；允许在“本手册不适用”说明中出现时必须显式标注为排除项。

- [ ] **Step 4: 检查秘密和占位**

禁止私钥 PEM 正文、96 位真实固件密钥、真实密码；允许“待补截图 / Screenshot pending”，禁止 `TBD`、`TODO` 和作者内部注释。

- [ ] **Step 5: 运行文档技能审计**

Run:

```powershell
& $BundledPython $DocumentSkill\scripts\section_audit.py $FinalDocx
& $BundledPython $DocumentSkill\scripts\heading_audit.py $FinalDocx
& $BundledPython $DocumentSkill\scripts\images_audit.py $FinalDocx
& $BundledPython $DocumentSkill\scripts\fields_report.py $FinalDocx
& $BundledPython $DocumentSkill\scripts\style_lint.py $FinalDocx --json tmp\vcu_manual_authoring\qa\style-lint.json
```

Expected: 无包错误；页面为 A4 纵向；标题、图片、字段和样式审计结果与构建意图一致。

## Task 6: 渲染和逐页视觉检查

**Files:**
- Create: `tmp/vcu_manual_authoring/qa/render-<iteration>/page-*.png`
- Modify: `tmp/vcu_manual_authoring/build_manual.py` 或 `manual_content.yaml`（仅在发现问题时）
- Modify: `CAN升级上位机（Local离线版）使用说明书_V1.0_中英双语.docx`

**Interfaces:**
- Consumes: 结构验证通过的 DOCX。
- Produces: 逐页通过的最终 DOCX，或明确的渲染环境限制和替代验证记录。

- [ ] **Step 1: 首选技能渲染器**

Run:

```powershell
& $BundledPython $DocumentSkill\render_docx.py $FinalDocx `
  --output_dir tmp\vcu_manual_authoring\qa\render-1 --emit_pdf
```

Expected: 生成每页 PNG；若唯一失败原因为缺少 LibreOffice，进入 Step 2。

- [ ] **Step 2: 尝试本机 Word PDF 导出**

仅在当前用户登录会话允许 Word COM 时，打开最终 DOCX、更新字段、导出 PDF，再用已配置的 PDF 渲染能力生成逐页 PNG。若 COM 返回无登录会话/不可用，不反复重试。

- [ ] **Step 3: 逐页检查**

在 100% 缩放下检查每页：乱码、裁切、重叠、孤立标题/图题、断表、过窄单元格、过密段落、异常空白、目录/页码、页眉页脚和占位框。

- [ ] **Step 4: 修订并重新渲染**

发现问题后修改构建脚本或内容模型，重新生成 DOCX，并使用新的 `render-<iteration>` 目录重新渲染；旧 QA 目录不复用。

- [ ] **Step 5: 无渲染器时执行替代 QA**

若 LibreOffice 缺失且 Word COM 因会话限制不可用，记录该事实；执行完整结构审计、DOCX 包完整性、页面几何、表格几何、段落 keep 属性、图片内联属性和字段检查，不声称完成逐页视觉渲染。

## Task 7: 最终交付检查

**Files:**
- Read: `CAN升级上位机（Local离线版）使用说明书_V1.0_中英双语.docx`
- Read: `tmp/vcu_manual_authoring/qa/verification.json`
- Read: latest render or fallback QA outputs

**Interfaces:**
- Consumes: 全部内容、结构和视觉检查结果。
- Produces: 用户可下载的单一最终 DOCX。

- [ ] **Step 1: 最终散列与参考保护检查**

确认参考文件 SHA-256 仍为记录值；记录最终文件大小和 SHA-256。

- [ ] **Step 2: 最终搜索**

在正文、表格、页眉、页脚、文本框和 OOXML 中搜索：`TBD`、`TODO`、内部工具标记、乱码替代字符、Cloud 主流程、真实秘密和旧 `license.lic` 主流程。

- [ ] **Step 3: 最终打开性检查**

用 bundled Python 重新打开 DOCX，并确认段落、表格、section、媒体、关系和字段数量非零且符合预期。

- [ ] **Step 4: 只交付最终 DOCX**

不向用户交付 QA PNG、PDF、构建脚本或内容 YAML，除非用户另行要求。

