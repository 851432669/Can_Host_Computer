"""Bilingual content source for the Local offline CAN upgrade manual."""

TITLE_CN = "STM32 CAN升级上位机（Local离线版）使用说明书"
TITLE_EN = "STM32 CAN Upgrade Tool (Local Offline Edition) User Manual"
VERSION = "V1.0"
RELEASE_DATE = "2026-08-13"
CLASSIFICATION_CN = "内部使用"
CLASSIFICATION_EN = "Internal Use"


def p(cn, en):
    return {"cn": cn, "en": en}


def step(cn, en):
    return {"cn": cn, "en": en}


def fig(cn, en, note_cn="此处预留软件实机截图，正式发布前可替换。", note_en="Reserved for an actual software screenshot; replace before formal release if available."):
    return {"cn": cn, "en": en, "note_cn": note_cn, "note_en": note_en}


def table(headers, rows, widths=None):
    return {"headers": headers, "rows": rows, "widths": widths}


FRONT_MATTER = {
    "document_control": [
        ["文档名称 / Document", f"{TITLE_CN}\n{TITLE_EN}"],
        ["文档版本 / Version", VERSION],
        ["适用版本 / Applicable Edition", "Local离线版 / Local Offline Edition"],
        ["发布日期 / Release Date", RELEASE_DATE],
        ["保密级别 / Classification", f"{CLASSIFICATION_CN} / {CLASSIFICATION_EN}"],
        ["编制说明 / Basis", "依据当前上位机、LocalAuthAdmin签发工具、Bootloader与App实现编制。\nPrepared from the current client, LocalAuthAdmin signing tool, Bootloader, and App implementation."],
    ],
    "revision_history": [
        ["V1.0", RELEASE_DATE, "首次发布：Local离线授权、账号、CAN连接、固件烧录、A/B恢复与审计流程。\nInitial release covering local authorization, accounts, CAN connection, flashing, A/B recovery, and audit workflows.", "待填写 / To be filled"],
    ],
    "audience": p(
        "本手册面向生产烧录人员、现场服务工程师、测试工程师、软件管理员和授权签发管理员。普通操作员重点阅读第4、5、12～17章；授权管理员还应完整阅读第6～11章。",
        "This manual is intended for production programmers, field-service engineers, test engineers, software administrators, and authorization-signing administrators. Operators should focus on Chapters 4, 5, and 12–17; authorization administrators should also read Chapters 6–11 in full.",
    ),
    "quick_start": [
        step("确认已获得账号或注册申请材料，且账号授权未到期。", "Confirm that an account or registration request is available and that the account authorization has not expired."),
        step("安装并连接受支持的CAN适配器，确认终端电阻、CAN_H/CAN_L与地线正确。", "Install and connect a supported CAN adapter; verify termination, CAN_H/CAN_L, and ground wiring."),
        step("启动上位机并登录；首次使用时按离线文件流程完成注册授权。", "Start the client and sign in; for first use, complete registration through the offline file workflow."),
        step("在“CAN连接”页选择硬件、通道和125 kbps，点击“连接并读取状态”。", "On CAN Connection, select hardware, channel, and 125 kbps, then click Connect and Read Status."),
        step("在“固件烧录”页选择正确A/B目标固件和48字节密钥文件。", "On Firmware Flashing, select the correct A/B target image and the 48-byte key file."),
        step("点击“烧录并运行App”，保持供电和CAN连接，直至提示烧录完成并跳转App。", "Click Flash and Run App. Keep power and CAN connected until the tool reports completion and App startup."),
        step("核对结果、目标信息和历史记录；失败时先保存日志再按第18章排查。", "Verify the result, target information, and history. On failure, preserve logs before troubleshooting with Chapter 18."),
    ],
}


CHAPTERS = [
    {
        "no": 1,
        "cn": "文档说明",
        "en": "About This Manual",
        "sections": [
            {
                "title": p("1.1 编制目的", "1.1 Purpose"),
                "body": [
                    p("本手册给出Local离线版STM32 CAN升级上位机的完整使用方法，覆盖账号申请、离线授权、登录、CAN连接、固件与密钥准备、标准烧录、断点恢复、App控制、历史审计和故障处理。", "This manual provides the complete operating method for the Local Offline STM32 CAN Upgrade Tool, including account requests, offline authorization, sign-in, CAN connection, firmware and key preparation, standard flashing, resume, App control, audit history, and troubleshooting."),
                    p("手册中的英文是功能对照翻译。实际软件按钮以当前中文界面为准；当界面版本升级时，应以软件实际显示和发布说明为准。", "English text is a functional translation. The current Chinese user interface is authoritative; when the software is upgraded, follow the actual UI and release notes."),
                ],
            },
            {
                "title": p("1.2 适用范围", "1.2 Scope"),
                "body": [
                    p("本手册仅适用于Local离线版。账号申请和授权文件通过受控介质传递，不依赖网络服务。客户端负责生成申请和验证签名；管理员工具负责使用私钥签发授权。", "This manual applies only to the Local Offline Edition. Request and authorization files are transferred through controlled media without a network service. The client creates requests and verifies signatures; the administrator tool signs authorizations with the private key."),
                ],
                "table": table(
                    ["对象 / Item", "包含 / Included", "不包含 / Not Included"],
                    [
                        ["客户端 / Client", "账号、授权导入、CAN连接、烧录、历史 / Accounts, authorization import, CAN connection, flashing, history", "授权文件签发 / Signing authorization files"],
                        ["管理员工具 / Admin tool", "申请核对、签名、签发台账 / Request review, signing, issuance ledger", "CAN烧录 / CAN flashing"],
                        ["目标设备 / Target", "Bootloader、App A/B分区、安全校验 / Bootloader, App A/B slots, security validation", "账号管理 / Account management"],
                    ],
                    [1900, 3600, 3600],
                ),
            },
            {
                "title": p("1.3 术语和约定", "1.3 Terms and Conventions"),
                "table": table(
                    ["术语 / Term", "说明 / Description"],
                    [
                        ["Boot / Bootloader", "负责接收、校验和写入固件的目标端引导程序。\nTarget boot program that receives, validates, and writes firmware."],
                        ["App", "目标设备中的应用程序；存在A、B两个可切换分区。\nApplication on the target; two switchable slots, A and B, are available."],
                        ["申请文件 / Request", "扩展名为*.canreq.json，由客户端生成并交管理员签发。\nA *.canreq.json file created by the client for administrator signing."],
                        ["授权文件 / Authorization", "扩展名为*.canauth.json，包含管理员Ed25519签名。\nA *.canauth.json file containing an administrator Ed25519 signature."],
                        ["机器ID / Machine ID", "以PC-开头的本机指纹，用于将申请和授权绑定到生成申请的电脑。\nA PC-prefixed fingerprint that binds the request and authorization to the originating computer."],
                        ["当前活动分区 / Active slot", "设备当前启动使用的App分区；标准升级写入另一非活动分区。\nThe App slot currently used for boot; standard upgrades write the other inactive slot."],
                    ],
                    [2400, 6700],
                ),
            },
        ],
    },
    {
        "no": 2,
        "cn": "安全要求与重要提示",
        "en": "Safety Requirements and Important Notices",
        "sections": [
            {
                "title": p("2.1 人员与权限", "2.1 Personnel and Permissions"),
                "body": [
                    p("固件烧录会改变目标设备的软件状态，只允许经过培训并获得相应账号权限的人员操作。管理员账号额外具备App切换能力，不能作为普通生产账号共享使用。", "Firmware flashing changes the target software state and may only be performed by trained personnel with appropriate account permissions. Administrator accounts additionally allow App switching and must not be shared as ordinary production accounts."),
                ],
                "callout": p("授权管理员必须在独立受控电脑上保管私钥。私钥不得发送给客户端用户、不得放入上位机安装包、不得通过聊天或普通邮件传递。", "Authorization administrators must keep the private key on an independently controlled computer. Never send it to client users, bundle it with the client, or transfer it through chat or ordinary email."),
            },
            {
                "title": p("2.2 烧录前安全检查", "2.2 Pre-flash Safety Check"),
                "steps": [
                    step("确认目标设备供电稳定，预计烧录期间不会断电、休眠或被拔线。", "Ensure stable target power and that no power loss, sleep, or cable removal is expected during flashing."),
                    step("确认CAN网络接线、极性、共地和终端电阻符合现场规范。", "Verify CAN wiring, polarity, common ground, and termination against site requirements."),
                    step("核对设备硬件型号、固件版本、A/B目标分区和生产密钥来源。", "Verify target hardware, firmware version, A/B target slot, and the source of the production key."),
                    step("关闭可能同时占用同一CAN适配器或通道的其他软件。", "Close other software that may use the same CAN adapter or channel."),
                    step("记录当前App/Boot状态和活动分区；需要变更活动App时必须使用管理员账号并经过确认。", "Record current App/Boot state and active slot. Changing the active App requires an administrator account and confirmation."),
                ],
            },
            {
                "title": p("2.3 中断与恢复原则", "2.3 Interruption and Recovery Principles"),
                "body": [
                    p("升级写入非活动分区。在最终HMAC、CRC、向量表和Flash校验全部通过前，原活动App仍作为回退版本。中断后不要随意更换固件或密钥；使用相同固件和相同密钥重新执行烧录，可从已保存断点继续，并可能重发少量数据包。", "The upgrade writes the inactive slot. Until final HMAC, CRC, vector-table, and flash checks all pass, the original active App remains the fallback. After interruption, do not arbitrarily change the image or key; rerun with the same image and key to resume from the saved breakpoint, with a small number of packets possibly retransmitted."),
                    p("目标进入升级状态后，如35秒内没有实际升级帧，Boot会清除升级请求并返回有效App。状态查询不会延长该时间，因此选好文件后应尽快启动烧录。", "After the target enters upgrade state, 35 seconds without actual upgrade frames causes Boot to clear the request and return to a valid App. Status queries do not extend this interval, so start flashing promptly after selecting files."),
                ],
            },
        ],
    },
    {
        "no": 3,
        "cn": "软件包、运行环境与文件管理",
        "en": "Package, Environment, and File Management",
        "sections": [
            {
                "title": p("3.1 客户端与管理员工具", "3.1 Client and Administrator Tool"),
                "body": [
                    p("客户端由操作员使用，完成账号申请、授权导入、登录和CAN烧录。管理员签发工具由授权管理员使用，核对申请并生成签名授权文件。两者应部署在不同权限边界内。", "Operators use the client for account requests, authorization import, sign-in, and CAN flashing. Authorization administrators use the signing tool to review requests and generate signed authorization files. Deploy them in separate permission boundaries."),
                ],
                "table": table(
                    ["组件 / Component", "典型文件或目录 / Typical File or Folder", "管理要求 / Control"],
                    [
                        ["上位机 / Client", "CAN升级上位机.exe", "按发布包安装；普通用户只需运行权限。\nInstall from the release package; normal users need run permission only."],
                        ["管理员工具 / Admin tool", "LocalAuthAdmin", "仅授权管理员访问。\nAuthorization administrators only."],
                        ["管理员私钥 / Private key", "keys/admin_private_key.pem", "独立备份、最小访问权限、禁止外发。\nIndependent backup, least privilege, never distribute."],
                        ["固件密钥 / Firmware key", "48字节二进制或96位十六进制文本 / 48-byte binary or 96-hex text", "按产品/项目受控，不写入文档或日志。\nControl by product/project; never paste into documents or logs."],
                    ],
                    [2100, 2800, 4200],
                ),
            },
            {
                "title": p("3.2 客户端数据位置", "3.2 Client Data Locations"),
                "table": table(
                    ["数据 / Data", "默认位置 / Default Location", "用途 / Purpose"],
                    [
                        ["账号授权库 / Account database", "%LOCALAPPDATA%\\STM32CANUpgrade\\data\\local_auth.db", "本机账号、授权和申请状态 / Local accounts, authorizations, and pending requests"],
                        ["升级历史 / Upgrade history", "%LOCALAPPDATA%\\STM32CANUpgrade\\data\\upgrade_history.db", "连接、升级和操作审计 / Connection, upgrade, and operation audit"],
                        ["界面设置 / UI settings", "%LOCALAPPDATA%\\STM32CANUpgrade\\data\\gui_settings.ini", "最近使用的硬件、通道、波特率、固件路径 / Last hardware, channel, bitrate, and firmware path"],
                        ["运行日志 / Log", "%LOCALAPPDATA%\\STM32CANUpgrade\\logs\\app.log", "排障日志；自动轮转 / Troubleshooting log; automatically rotated"],
                    ],
                    [2200, 4200, 2700],
                ),
                "callout": p("备份数据库前应退出上位机或管理员工具，确保文件未被写入。恢复或迁移账号数据库可能受机器绑定限制，不应把数据库复制当作授权迁移方法。", "Exit the client or administrator tool before backing up databases so files are not being written. Account databases are machine-bound; copying a database is not an authorization-migration method."),
            },
            {
                "title": p("3.3 驱动与设备准备", "3.3 Driver and Device Preparation"),
                "steps": [
                    step("按CAN适配器厂商要求安装与Windows版本匹配的驱动。", "Install the adapter vendor's driver that matches the Windows version."),
                    step("在设备管理器或厂商工具中确认适配器已识别且无错误状态。", "Confirm in Device Manager or the vendor utility that the adapter is recognized without errors."),
                    step("若使用多个同型号设备，记录设备编号与实际工位的对应关系。", "When multiple identical adapters are used, document device-number-to-workstation mapping."),
                    step("先关闭厂商监视工具，再启动本上位机，避免通道被占用。", "Close vendor monitoring utilities before starting the client to avoid channel contention."),
                ],
                "figure": fig("Windows设备与CAN适配器识别示例", "Example of Windows and CAN Adapter Recognition"),
            },
        ],
    },
    {
        "no": 4,
        "cn": "整体业务流程与角色分工",
        "en": "End-to-End Workflow and Role Separation",
        "sections": [
            {
                "title": p("4.1 首次使用总流程", "4.1 First-use Workflow"),
                "steps": [
                    step("用户在客户端填写注册信息并生成*.canreq.json申请文件。", "The user enters registration information in the client and creates a *.canreq.json request."),
                    step("通过受控介质把申请文件交给授权管理员；用户不得提供密码明文。", "Transfer the request to the authorization administrator through controlled media; the user must never provide the plaintext password."),
                    step("管理员核对账号、操作类型和机器ID，选择角色与有效期后签发*.canauth.json。", "The administrator verifies account, action, and machine ID, selects role and validity, and signs a *.canauth.json file."),
                    step("用户把授权文件带回原申请电脑，在注册页导入并完成注册。", "The user returns the authorization to the original request computer and imports it on the registration page."),
                    step("注册成功后进入主界面，连接CAN并完成烧录。", "After registration, the main window opens for CAN connection and flashing."),
                ],
                "figure": fig("首次注册与烧录端到端流程图", "End-to-end First Registration and Flashing Flow"),
            },
            {
                "title": p("4.2 日常使用总流程", "4.2 Daily-use Workflow"),
                "steps": [
                    step("启动客户端，使用本机已注册账号和密码登录。", "Start the client and sign in with the locally registered account and password."),
                    step("连接CAN并读取目标模式、版本和硬件状态。", "Connect CAN and read target mode, version, and hardware status."),
                    step("选择经过批准的固件和对应密钥，执行烧录。", "Select an approved firmware image and its corresponding key, then flash."),
                    step("核对成功提示、App状态和升级历史，完成工单记录。", "Verify the success message, App state, and upgrade history, then complete the work record."),
                ],
            },
            {
                "title": p("4.3 权限矩阵", "4.3 Permission Matrix"),
                "table": table(
                    ["功能 / Function", "普通用户 USER", "管理员 ADMIN", "授权签发管理员 / Signing Admin"],
                    [
                        ["本机账号登录 / Local sign-in", "允许 / Yes", "允许 / Yes", "按需 / As needed"],
                        ["CAN连接与标准烧录 / CAN connection and standard flash", "允许 / Yes", "允许 / Yes", "通常不操作 / Normally no"],
                        ["运行App、App复位到Boot / Run App, reset App to Boot", "允许 / Yes", "允许 / Yes", "通常不操作 / Normally no"],
                        ["App切换 / App switch", "不可见且禁止 / Hidden and denied", "允许，需确认 / Yes, confirmation required", "不由签发工具执行 / Not performed by signing tool"],
                        ["签发授权文件 / Sign authorization", "禁止 / No", "客户端角色不自动具备 / Client role alone does not grant", "允许，需私钥 / Yes, private key required"],
                        ["私钥保管 / Private-key custody", "禁止 / No", "禁止，除非另行授权 / No unless separately assigned", "必须 / Required"],
                    ],
                    [2600, 1900, 2100, 2600],
                ),
            },
            {
                "title": p("4.4 离线文件交接", "4.4 Offline File Handover"),
                "body": [
                    p("申请文件可用于管理员核对和签发，但仍应按内部资料管理。授权文件与申请、账号和机器ID绑定，而且只能成功消费一次。交接时建议使用唯一工单号命名文件夹，并记录发送方、接收方、时间、文件哈希和处理结果。", "A request file supports administrator review and signing but must still be managed as internal material. An authorization is bound to the request, account, and machine ID and can be consumed successfully only once. Use a unique work-order folder and record sender, recipient, time, file hash, and result."),
                ],
                "table": table(
                    ["阶段 / Stage", "建议文件夹 / Suggested Folder", "交接检查 / Handover Check"],
                    [
                        ["待签发 / Pending", "01_Request", "扩展名、账号、机器ID、操作类型 / Extension, account, machine ID, action"],
                        ["已签发 / Signed", "02_Authorization", "输出文件、签发人、有效期或动作 / Output, signer, validity or action"],
                        ["已导入 / Imported", "03_Consumed", "客户端结果、时间、失败截图（如有） / Client result, time, failure screenshot if any"],
                    ],
                    [2100, 2500, 4500],
                ),
            },
        ],
    },
    {
        "no": 5,
        "cn": "启动、登录与主界面",
        "en": "Startup, Sign-in, and Main Window",
        "sections": [
            {
                "title": p("5.1 启动客户端", "5.1 Starting the Client"),
                "steps": [
                    step("双击发布包中的上位机可执行文件。", "Double-click the client executable in the release package."),
                    step("如Windows显示安全提示，核对发布来源和签名后按组织策略处理。", "If Windows displays a security prompt, verify release source and signature and follow organizational policy."),
                    step("等待登录窗口“STM32 CAN升级工具”出现。不要同时启动多个实例。", "Wait for the STM32 CAN Upgrade Tool sign-in window. Do not start multiple instances."),
                ],
                "figure": fig("客户端登录窗口", "Client Sign-in Window"),
            },
            {
                "title": p("5.2 账号密码登录", "5.2 Account and Password Sign-in"),
                "steps": [
                    step("在“账号”输入本机已注册的账号。账号比较不区分大小写。", "Enter a locally registered account in Account. Account comparison is case-insensitive."),
                    step("在“密码”输入注册或重置后的密码。", "Enter the registered or reset password in Password."),
                    step("点击“登录”。客户端会验证本机账号、密码、签名、机器绑定和授权有效期。", "Click Sign In. The client verifies the local account, password, signature, machine binding, and authorization validity."),
                    step("登录成功后确认窗口标题包含当前账号。", "After success, confirm the window title contains the current account."),
                ],
                "callout": p("连续失败时不要反复猜测密码。先确认账号是在本机注册、授权未到期，再使用“忘记密码”流程。", "Do not repeatedly guess the password after failures. First confirm the account was registered on this computer and remains authorized, then use Forgot Password."),
            },
            {
                "title": p("5.3 主界面导航", "5.3 Main-window Navigation"),
                "body": [
                    p("左侧或主导航区域包含“CAN连接”“固件烧录”“用户中心”三个页面。普通用户不显示“App切换”；管理员登录后该按钮才可用。", "The main navigation contains CAN Connection, Firmware Flashing, and User Center. App Switch is hidden for normal users and becomes available only after administrator sign-in."),
                ],
                "figure": fig("主界面与三个功能页面", "Main Window and Three Functional Pages"),
            },
        ],
    },
    {
        "no": 6,
        "cn": "新账号注册申请",
        "en": "New-account Registration Request",
        "sections": [
            {
                "title": p("6.1 生成注册申请", "6.1 Creating a Registration Request"),
                "steps": [
                    step("在登录页点击“注册账号”。", "Click Register Account on the sign-in page."),
                    step("填写账号、姓名、密码和确认密码。账号不能为空且不超过64个字符；两次密码必须一致。", "Enter account, display name, password, and password confirmation. The account is required and limited to 64 characters; both password entries must match."),
                    step("点击“生成注册申请文件”，选择受控工作目录保存*.canreq.json。", "Click Generate Registration Request and save the *.canreq.json file in a controlled work folder."),
                    step("记录页面显示的账号和机器ID，并把申请文件交给授权管理员。", "Record the account and machine ID displayed and transfer the request to the authorization administrator."),
                ],
                "figure": fig("注册账号页面与申请文件保存", "Registration Page and Request-file Save"),
                "callout": p("申请文件含密码派生数据，但不含密码明文。仍应使用受控介质传递，不要在文件名中写入密码。", "The request contains password-derivation data, not the plaintext password. Still transfer it through controlled media and never include the password in the filename."),
            },
            {
                "title": p("6.2 等待签发期间", "6.2 While Waiting for Signing"),
                "body": [
                    p("不要清理本机账号数据库，不要换电脑重新导入，也不要删除申请状态。授权文件必须与这一次申请完全匹配。若重新生成申请，应把最新申请明确标识给管理员，旧申请及其授权不再作为本次处理材料。", "Do not clean the local account database, import on another computer, or remove pending request state. The authorization must exactly match this request. If a new request is created, clearly identify the latest request to the administrator and stop using the older request and authorization for this operation."),
                ],
            },
            {
                "title": p("6.3 导入注册授权", "6.3 Importing Registration Authorization"),
                "steps": [
                    step("回到原申请电脑的注册页面。", "Return to the registration page on the originating computer."),
                    step("点击“导入授权并完成注册”，选择管理员返回的*.canauth.json。", "Click Import Authorization and Complete Registration, then select the returned *.canauth.json."),
                    step("客户端验证签名、请求摘要、机器ID、账号和一次性使用状态。", "The client verifies signature, request digest, machine ID, account, and one-time-use status."),
                    step("成功后账号写入本机数据库并进入主界面；核对角色和到期时间。", "On success, the account is stored locally and the main window opens. Verify role and expiration time."),
                ],
                "figure": fig("导入注册授权与成功结果", "Importing Registration Authorization and Success Result"),
            },
        ],
    },
    {
        "no": 7,
        "cn": "管理员签发注册授权",
        "en": "Administrator Signing of Registration Authorization",
        "sections": [
            {
                "title": p("7.1 启动与私钥检查", "7.1 Startup and Private-key Check"),
                "steps": [
                    step("在受控签发电脑启动“CAN上位机本地授权签发工具”。", "Start the CAN Local Authorization Signing Tool on the controlled signing computer."),
                    step("确认“管理员私钥”指向批准的Ed25519私钥；默认相对路径为keys/admin_private_key.pem。", "Confirm Administrator Private Key points to the approved Ed25519 key; the default relative path is keys/admin_private_key.pem."),
                    step("如果私钥加密，在“私钥密码”输入密码；未加密时保持为空。", "If the private key is encrypted, enter its password; otherwise leave the field blank."),
                    step("确认签发数据库和私钥备份策略均处于正常状态。", "Confirm that issuance-database and private-key backup controls are in place."),
                ],
                "figure": fig("管理员签发工具主界面", "Administrator Signing Tool Main Window"),
            },
            {
                "title": p("7.2 打开并核对注册申请", "7.2 Opening and Reviewing a Registration Request"),
                "steps": [
                    step("点击“打开申请文件”，选择用户提交的*.canreq.json。", "Click Open Request File and select the submitted *.canreq.json."),
                    step("确认操作为REGISTER，核对账号、创建时间、请求ID和机器ID。", "Confirm action REGISTER and verify account, creation time, request ID, and machine ID."),
                    step("用工单或独立渠道核实用户身份和机器归属。不要只依据文件名签发。", "Verify user identity and machine ownership against the work order or an independent channel. Never sign based only on the filename."),
                    step("确认工具未提示账号重复。账号唯一性在签发前和实际签发时都会复核。", "Confirm that the tool does not report a duplicate account. Uniqueness is checked both when opening and at signing time."),
                ],
                "callout": p("账号唯一性依赖签发台账数据库。多个彼此独立的签发电脑无法保证全局唯一；组织应使用单一受控签发站或受控共享台账。", "Account uniqueness depends on the issuance ledger. Multiple independent signing computers cannot guarantee organization-wide uniqueness; use one controlled signing station or a controlled shared ledger."),
            },
            {
                "title": p("7.3 选择角色与有效期并签发", "7.3 Selecting Role and Validity, Then Signing"),
                "steps": [
                    step("在“账号授权/延长时长”选择1～3650天，按批准的授权期限填写。", "Set Account Authorization/Extension Days from 1 to 3650 according to approval."),
                    step("在“签发账号类型”选择普通用户USER或管理员用户ADMIN。管理员角色应最小化发放。", "Select normal USER or administrator ADMIN. Administrator-role issuance must be minimized."),
                    step("点击“签发授权文件”，再次核对确认对话框中的操作、账号和机器ID。", "Click Sign Authorization File and recheck action, account, and machine ID in the confirmation dialog."),
                    step("选择输出目录。工具先写临时文件、记录签发台账，再以原子方式生成*.canauth.json。", "Select the output folder. The tool writes a temporary file, records the issuance ledger, then atomically creates the *.canauth.json output."),
                    step("把授权文件、工单号和必要说明通过受控介质返回申请人，不发送私钥。", "Return the authorization, work-order number, and required instructions through controlled media. Never send the private key."),
                ],
                "figure": fig("注册申请预览、角色/有效期与签发确认", "Registration Preview, Role/Validity, and Signing Confirmation"),
            },
            {
                "title": p("7.4 签发台账与备份", "7.4 Issuance Ledger and Backup"),
                "body": [
                    p("签发记录保存在管理员工具data目录的issued_authorizations.db。当前工具不提供图形化历史查询页面；该数据库用于受控审计、重复账号判断和备份，禁止用数据库编辑器手工修改。", "Issuance records are stored in issued_authorizations.db under the administrator tool's data folder. The current tool has no graphical history viewer; the database supports controlled audit, duplicate-account checks, and backup and must not be manually edited."),
                ],
                "steps": [
                    step("退出管理员工具，确认不再签发。", "Exit the administrator tool and confirm that signing has stopped."),
                    step("按组织备份规则复制签发数据库和加密私钥备份，分别保存。", "Back up the issuance database and the encrypted private-key backup separately according to policy."),
                    step("记录备份时间、操作者、介质编号和校验值。", "Record backup time, operator, media identifier, and checksum."),
                    step("定期做恢复演练，但不得在生产台账上试验编辑。", "Perform periodic restore drills without experimenting on the production ledger."),
                ],
            },
        ],
    },
    {
        "no": 8,
        "cn": "延长账号授权",
        "en": "Extending Account Authorization",
        "sections": [
            {
                "title": p("8.1 用户生成延长申请", "8.1 User Creates an Extension Request"),
                "steps": [
                    step("在登录页点击“延长授权”。", "Click Extend Authorization on the sign-in page."),
                    step("输入现有账号。页面会显示本机记录的当前到期时间。", "Enter the existing account. The page displays the locally recorded expiration time."),
                    step("点击“生成延长授权申请”，保存*.canreq.json并提交管理员。", "Click Generate Extension Request, save the *.canreq.json, and submit it to the administrator."),
                ],
                "figure": fig("延长授权申请页面", "Authorization-extension Request Page"),
            },
            {
                "title": p("8.2 管理员签发延长授权", "8.2 Administrator Signs the Extension"),
                "steps": [
                    step("打开申请并确认操作为EXTEND_LICENSE。", "Open the request and confirm action EXTEND_LICENSE."),
                    step("核对账号、机器ID、当前角色和原授权到期时间。延长操作不能更改角色。", "Verify account, machine ID, current role, and original expiration. Extension cannot change the role."),
                    step("输入批准的延长天数并签发。", "Enter the approved extension days and sign."),
                    step("若原授权仍有效，新期限从原到期日继续累加；若已过期，则从签发时刻开始。", "If the original authorization is still valid, new days are added from the old expiration; if expired, the new period starts at signing time."),
                ],
                "figure": fig("管理员延长授权预览与签发", "Administrator Extension Preview and Signing"),
            },
            {
                "title": p("8.3 用户导入并验证", "8.3 User Imports and Verifies"),
                "steps": [
                    step("在原申请电脑的延长授权页面点击“导入授权并延长期限”。", "On the original computer, click Import Authorization and Extend Period."),
                    step("选择对应*.canauth.json，等待提示“账号授权期限已经延长”。", "Select the matching *.canauth.json and wait for the account-extension success message."),
                    step("返回登录或用户中心，核对新的到期时间。", "Return to sign-in or User Center and verify the new expiration time."),
                ],
            },
        ],
    },
    {
        "no": 9,
        "cn": "忘记密码与密码重置",
        "en": "Forgotten Password and Password Reset",
        "sections": [
            {
                "title": p("9.1 用户生成重置申请", "9.1 User Creates a Reset Request"),
                "steps": [
                    step("在登录页点击“忘记密码”。", "Click Forgot Password on the sign-in page."),
                    step("填写账号、新密码和确认新密码，两次输入必须一致。", "Enter account, new password, and confirmation; both passwords must match."),
                    step("点击“生成修改密码申请”，保存并提交*.canreq.json。", "Click Generate Password-change Request, save the *.canreq.json, and submit it."),
                ],
                "figure": fig("忘记密码与修改密码申请页面", "Forgot-password and Password-change Request Page"),
            },
            {
                "title": p("9.2 管理员核对与签发", "9.2 Administrator Review and Signing"),
                "steps": [
                    step("打开申请，确认操作为RESET_PASSWORD。", "Open the request and confirm action RESET_PASSWORD."),
                    step("通过工单或独立方式核实账号持有人身份和机器ID。", "Verify the account holder and machine ID through the work order or an independent method."),
                    step("确认角色、原授权起止时间和天数保持不变。重置密码不延长授权。", "Confirm role, original authorization dates, and days remain unchanged. Password reset does not extend authorization."),
                    step("签发并返回一次性授权文件。管理员看不到、也不需要用户的新密码明文。", "Sign and return the one-time authorization. The administrator neither sees nor needs the plaintext new password."),
                ],
            },
            {
                "title": p("9.3 导入重置授权", "9.3 Importing Reset Authorization"),
                "steps": [
                    step("在原电脑的密码重置页点击“导入授权并修改密码”。", "On the original computer, click Import Authorization and Change Password."),
                    step("选择对应授权文件，等待“密码已经修改，请使用新密码登录”。", "Select the matching authorization and wait for the password-changed success message."),
                    step("使用新密码登录并确认授权到期日没有变化。", "Sign in with the new password and confirm that the authorization expiration has not changed."),
                ],
            },
        ],
    },
    {
        "no": 10,
        "cn": "授权登录申请",
        "en": "Authorized One-time Login",
        "sections": [
            {
                "title": p("10.1 使用场景", "10.1 Use Case"),
                "body": [
                    p("“生成授权登录申请”用于管理员批准的一次性免密码登录。它不是永久绕过密码，也不能恢复已过期的账号授权。若用户需要长期使用，应重置密码；若授权过期，应先延长授权。", "Generate Authorized Login Request provides an administrator-approved one-time passwordless sign-in. It is not a permanent password bypass and cannot revive an expired account authorization. Reset the password for continued use, or extend the authorization if expired."),
                ],
                "callout": p("一次性授权登录成功后授权文件即被消费，不能再次使用，也不能复制给其他电脑或账号。", "After a successful authorized login, the file is consumed and cannot be reused or copied to another computer or account."),
            },
            {
                "title": p("10.2 申请、签发与导入", "10.2 Request, Signing, and Import"),
                "steps": [
                    step("在登录页填写账号，点击“生成授权登录申请”，保存*.canreq.json。", "Enter the account on the sign-in page, click Generate Authorized Login Request, and save the *.canreq.json."),
                    step("管理员打开申请，确认操作为LOGIN，并核对账号、机器ID和账号授权仍在有效期。", "The administrator opens the request, confirms action LOGIN, and verifies account, machine ID, and that authorization is still valid."),
                    step("管理员签发。LOGIN操作保留原角色、原授权日期和天数。", "The administrator signs. LOGIN preserves the original role, authorization dates, and days."),
                    step("用户在原电脑点击“导入授权文件”，选择返回的*.canauth.json。", "On the original computer, click Import Authorization File and select the returned *.canauth.json."),
                    step("验证成功后本次直接登录主界面；后续普通登录仍需密码。", "After verification, the client signs in for this session; later normal sign-ins still require the password."),
                ],
                "figure": fig("授权登录申请与导入", "Authorized-login Request and Import"),
            },
        ],
    },
    {
        "no": 11,
        "cn": "账号、授权与密钥安全管理",
        "en": "Account, Authorization, and Key Security",
        "sections": [
            {
                "title": p("11.1 安全机制概览", "11.1 Security-mechanism Overview"),
                "body": [
                    p("本机密码采用PBKDF2-HMAC-SHA256派生，使用随机16字节盐和310,000次迭代；客户端保存派生结果而不是密码明文。", "Local passwords use PBKDF2-HMAC-SHA256 with a random 16-byte salt and 310,000 iterations; the client stores the derived result rather than the plaintext password."),
                ],
                "table": table(
                    ["机制 / Mechanism", "作用 / Purpose", "操作要求 / Operator Requirement"],
                    [
                        ["Ed25519签名 / Ed25519 signature", "客户端确认授权来自受信任管理员 / Client verifies trusted administrator issuance", "保护私钥，仅发布公钥 / Protect private key; distribute only public key"],
                        ["机器绑定 / Machine binding", "授权只适用于申请电脑 / Authorization applies only to originating computer", "在原电脑生成和导入 / Create and import on the same computer"],
                        ["申请摘要绑定 / Request-digest binding", "防止用授权替换另一申请 / Prevent authorization substitution", "保持申请与授权一一对应 / Keep one-to-one request/authorization pairing"],
                        ["一次性消费 / One-time consumption", "防止授权文件重复使用 / Prevent authorization-file reuse", "成功导入后归档或按策略销毁 / Archive or dispose after successful import"],
                        ["密码派生 / Password derivation", "不保存密码明文 / Avoid plaintext password storage", "不得向管理员提供密码 / Never disclose password to administrator"],
                    ],
                    [2200, 3700, 3200],
                ),
            },
            {
                "title": p("11.2 私钥与固件密钥的区别", "11.2 Private Signing Key vs. Firmware Key"),
                "body": [
                    p("管理员Ed25519私钥用于账号授权文件签名；48字节固件密钥用于升级数据的AES加密和HMAC认证。两类密钥用途、保管人和轮换流程不同，不能互相替代。", "The administrator Ed25519 private key signs account-authorization files; the 48-byte firmware key performs AES encryption and HMAC authentication for upgrade data. These keys have different purposes, custodians, and rotation procedures and are not interchangeable."),
                ],
                "table": table(
                    ["项目 / Item", "授权签名私钥 / Signing Private Key", "固件密钥 / Firmware Key"],
                    [
                        ["使用位置 / Used by", "管理员签发工具 / Administrator signing tool", "客户端烧录与目标Boot / Client flashing and target Boot"],
                        ["主要目的 / Purpose", "签署账号授权 / Sign account authorization", "固件机密性与真实性 / Firmware confidentiality and authenticity"],
                        ["是否交给普通用户 / Give to ordinary user", "绝对禁止 / Never", "仅按生产密钥控制规则 / Only under production-key control"],
                        ["泄露后影响 / Exposure impact", "可伪造账号授权 / Forged account authorizations", "可构造被目标接受的升级包 / Upgrade images could be accepted by target"],
                    ],
                    [2500, 3300, 3300],
                ),
            },
            {
                "title": p("11.3 推荐管理制度", "11.3 Recommended Controls"),
                "bullets": [
                    p("每人使用独立账号，禁止共享管理员账号。", "Use individual accounts; never share administrator accounts."),
                    p("授权期限按岗位需要最小化，离岗或角色变化时及时停止后续签发。", "Minimize validity by job need; stop further issuance promptly when personnel or roles change."),
                    p("签发动作采用工单审批，至少核对账号、动作、机器ID、角色和天数。", "Use work-order approval and verify at least account, action, machine ID, role, and days."),
                    p("私钥与签发数据库分别备份，并定期验证备份可恢复。", "Back up the private key and issuance database separately and periodically test restoration."),
                    p("授权文件成功导入后按资料策略归档或安全删除，避免混入下一工单。", "After successful import, archive or securely dispose of authorization files to avoid mixing them with the next work order."),
                    p("日志、截图和文档中不得记录固件密钥、私钥密码或用户密码。", "Never record firmware keys, private-key passwords, or user passwords in logs, screenshots, or documents."),
                ],
            },
        ],
    },
    {
        "no": 12,
        "cn": "CAN硬件连接与状态读取",
        "en": "CAN Hardware Connection and Status Reading",
        "sections": [
            {
                "title": p("12.1 支持的硬件、通道和波特率", "12.1 Supported Hardware, Channels, and Bitrates"),
                "table": table(
                    ["界面硬件 / UI Hardware", "通道 / Channels", "备注 / Notes"],
                    [
                        ["PEAK PCAN", "USB1～USB16", "选择与实际适配器编号对应的USB通道。\nSelect the USB channel that matches the adapter."],
                        ["USBCAN-I", "CAN1", "单通道。\nSingle channel."],
                        ["USBCAN-II", "CAN1、CAN2", "双通道。\nDual channel."],
                        ["USBCAN-E-U", "CAN1", "单通道ZLG设备。\nSingle-channel ZLG device."],
                        ["USBCAN-2E-U", "CAN1、CAN2", "双通道ZLG设备。\nDual-channel ZLG device."],
                        ["USBCAN-4E-U", "CAN1～CAN4", "四通道ZLG设备。\nFour-channel ZLG device."],
                    ],
                    [2600, 2000, 4500],
                ),
                "body": [
                    p("界面可选100、125、250、500、800和1000 kbps。当前仓库Bootloader与App固件使用125 kbps，现场应选择125 kbps；只有在目标固件明确改为其他速率并完成一致性验证后才能更改。", "The UI offers 100, 125, 250, 500, 800, and 1000 kbps. The current Bootloader and App firmware use 125 kbps, so select 125 kbps in the field. Change it only after the target firmware is explicitly rebuilt and validated for another matching rate."),
                ],
            },
            {
                "title": p("12.2 物理连接", "12.2 Physical Connection"),
                "steps": [
                    step("目标断电时按现场图纸连接CAN_H、CAN_L和参考地。", "With target power off, connect CAN_H, CAN_L, and reference ground according to the site schematic."),
                    step("确认总线两端终端电阻配置正确，避免重复或缺失终端。", "Confirm correct termination at both bus ends; avoid duplicate or missing termination."),
                    step("连接CAN适配器到电脑，确认驱动识别。", "Connect the CAN adapter to the computer and confirm driver recognition."),
                    step("给目标设备稳定上电，观察是否存在异常发热、短路或供电告警。", "Apply stable target power and check for abnormal heating, short circuits, or supply alarms."),
                ],
                "figure": fig("CAN_H、CAN_L、GND与终端电阻连接示意", "CAN_H, CAN_L, GND, and Termination Wiring Example"),
            },
            {
                "title": p("12.3 连接并读取状态", "12.3 Connecting and Reading Status"),
                "steps": [
                    step("进入“CAN连接”页，在“连接参数”选择硬件、通道和125 kbps。", "Open CAN Connection and select hardware, channel, and 125 kbps under Connection Parameters."),
                    step("点击“连接并读取状态”。上位机会打开适配器并依次探测Boot和App。", "Click Connect and Read Status. The client opens the adapter and probes Boot then App."),
                    step("核对连接状态、当前模式/App、自动恢复倒计时和STM32硬件信息。", "Verify connection status, current mode/App, recovery countdown, and STM32 hardware information."),
                    step("操作结束后点击“断开CAN”，再拔除设备或关闭软件。", "When finished, click Disconnect CAN before removing hardware or closing the application."),
                ],
                "figure": fig("CAN连接参数与目标状态", "CAN Connection Parameters and Target Status"),
                "callout": p("“连接成功”只表示适配器和CAN通道已打开，不等于STM32已经应答。若模式显示“未识别”，仍需检查目标供电、通道、接线和波特率。", "Connection success only means the adapter and CAN channel opened; it does not prove that the STM32 responded. If mode is Unrecognized, check target power, channel, wiring, and bitrate."),
            },
            {
                "title": p("12.4 通信标识（维护参考）", "12.4 Communication Identifiers (Maintenance Reference)"),
                "table": table(
                    ["方向 / Direction", "CAN ID", "用途 / Purpose"],
                    [
                        ["PC → Boot", "0x600", "Boot命令 / Boot commands"],
                        ["PC → Boot", "0x601", "固件数据 / Firmware data"],
                        ["Boot → PC", "0x580", "Boot响应 / Boot response"],
                        ["PC → App", "0x602", "App命令 / App commands"],
                        ["App → PC", "0x581", "App响应 / App response"],
                    ],
                    [2800, 1800, 4500],
                ),
            },
        ],
    },
    {
        "no": 13,
        "cn": "固件与AES/HMAC密钥准备",
        "en": "Firmware and AES/HMAC Key Preparation",
        "sections": [
            {
                "title": p("13.1 固件格式与分区限制", "13.1 Firmware Formats and Slot Limits"),
                "table": table(
                    ["项目 / Item", "要求 / Requirement"],
                    [
                        ["支持格式 / Supported formats", ".bin、.hex、.ihx / .bin, .hex, .ihx"],
                        ["App A基址 / App A base", "0x08008000"],
                        ["App B基址 / App B base", "0x08013000"],
                        ["最大镜像 / Maximum image", "45,056字节 / 45,056 bytes"],
                        ["最小镜像 / Minimum image", "8字节 / 8 bytes"],
                        ["HEX要求 / HEX requirements", "记录校验和正确、包含EOF、地址仅落在一个分区、分区基址含前8字节向量表。\nValid record checksums, EOF present, addresses contained in one slot, first eight vector-table bytes at the slot base."],
                    ],
                    [3000, 6100],
                ),
                "body": [
                    p("BIN文件由向量表判断链接分区；HEX文件使用绝对地址判断分区，未覆盖的空洞按0xFF填充。文件过大、跨分区、向量表缺失或校验错误会在发送前被拒绝。", "A BIN file's linked slot is determined from its vector table. A HEX file uses absolute addresses, and uncovered gaps are filled with 0xFF. Oversized, cross-slot, missing-vector, or checksum-invalid files are rejected before transfer."),
                ],
            },
            {
                "title": p("13.2 选择正确的A/B固件", "13.2 Selecting the Correct A/B Image"),
                "steps": [
                    step("先连接目标并读取当前活动App和Boot返回的非活动目标分区。", "Connect the target and read the active App and inactive target slot reported by Boot."),
                    step("从受控发布目录选择与非活动分区一致的A版或B版固件。", "Choose the A- or B-linked image matching the inactive slot from the controlled release folder."),
                    step("核对文件名、版本、发布日期、硬件适用范围和发布校验值。", "Verify filename, version, release date, hardware applicability, and release checksum."),
                    step("不要通过重命名把A版伪装成B版；链接地址必须由构建产物本身正确提供。", "Never disguise an A-linked image as B by renaming; the build artifact itself must contain the correct linked address."),
                ],
                "figure": fig("固件文件选择与分区信息", "Firmware Selection and Slot Information"),
            },
            {
                "title": p("13.3 密钥文件要求", "13.3 Key-file Requirements"),
                "body": [
                    p("固件密钥总长度必须为48字节：前16字节是AES-128密钥，后32字节是HMAC-SHA256密钥。上位机接受48字节二进制文件，或只含96个十六进制字符的ASCII文本。", "The firmware key must be exactly 48 bytes: 16 bytes of AES-128 key followed by 32 bytes of HMAC-SHA256 key. The client accepts either a 48-byte binary file or ASCII text containing exactly 96 hexadecimal characters."),
                ],
                "steps": [
                    step("从批准的生产密钥目录选择与目标Boot配置一致的密钥文件。", "Select the key matching the target Boot configuration from the approved production-key location."),
                    step("不要在文本编辑器中改写二进制密钥，也不要把十六进制文本加入空格、前缀或注释。", "Do not edit a binary key in a text editor or add spaces, prefixes, or comments to hexadecimal text."),
                    step("密钥不匹配会在HMAC认证阶段失败；不要用反复试钥方式排查。", "A key mismatch fails HMAC authentication; do not troubleshoot by repeatedly trying keys."),
                ],
                "figure": fig("AES/HMAC密钥文件选择", "AES/HMAC Key-file Selection"),
            },
            {
                "title": p("13.4 烧录前核对表", "13.4 Pre-flash Checklist"),
                "table": table(
                    ["检查项 / Check", "合格标准 / Acceptance", "确认 / Sign-off"],
                    [
                        ["目标硬件 / Target hardware", "型号和工单一致 / Matches work order", "□"],
                        ["CAN状态 / CAN status", "通道打开且目标模式可识别 / Channel open and target mode recognized", "□"],
                        ["波特率 / Bitrate", "当前固件为125 kbps / 125 kbps for current firmware", "□"],
                        ["固件 / Firmware", "格式、版本、分区、大小和校验值正确 / Correct format, version, slot, size, checksum", "□"],
                        ["密钥 / Key", "来源受控且与目标配置一致 / Controlled source and target match", "□"],
                        ["供电与总线 / Power and bus", "预计全过程稳定 / Stable for the full operation", "□"],
                        ["操作账号 / Operator", "登录账号与实际操作者一致 / Signed-in account matches operator", "□"],
                    ],
                    [3100, 4900, 1100],
                ),
            },
        ],
    },
    {
        "no": 14,
        "cn": "标准固件烧录流程",
        "en": "Standard Firmware-flashing Procedure",
        "sections": [
            {
                "title": p("14.1 界面说明", "14.1 Page Overview"),
                "body": [
                    p("“固件烧录”页包含CAN与STM32状态、固件文件、AES/HMAC密钥、分包进度、进度条、操作按钮和日志区域。烧录进行中会禁止其他冲突操作。", "Firmware Flashing contains CAN/STM32 status, firmware and AES/HMAC key fields, packet progress, a progress bar, action buttons, and a log area. Conflicting operations are disabled while flashing."),
                ],
                "figure": fig("固件烧录页面完整布局", "Complete Firmware-flashing Page"),
            },
            {
                "title": p("14.2 执行烧录并运行App", "14.2 Flashing and Running App"),
                "steps": [
                    step("确认CAN已连接、目标模式已识别，并完成第13.4节核对表。", "Confirm CAN is connected, target mode is recognized, and complete the checklist in Section 13.4."),
                    step("点击“选择BIN/HEX”，选择批准的.bin、.hex或.ihx固件。", "Click Select BIN/HEX and choose the approved .bin, .hex, or .ihx image."),
                    step("点击“选择密钥”，选择对应的48字节AES/HMAC密钥文件。", "Click Select Key and choose the matching 48-byte AES/HMAC key file."),
                    step("点击“烧录并运行App”。如果目标在App，上位机会请求复位到Boot；如果无App响应，会继续按已在Boot处理。", "Click Flash and Run App. If the target is in App, the client requests a reset to Boot; if App does not respond, it continues on the assumption that the target is already in Boot."),
                    step("观察Boot返回的目标分区和安全元数据协商。若旧断点与本次镜像冲突，上位机会中止旧任务并重新协商。", "Observe the target slot returned by Boot and security-metadata negotiation. If an old breakpoint conflicts with the current image, the client aborts the old task and renegotiates."),
                    step("烧录期间保持供电、CAN和电脑工作状态，观察“分包进度”和日志。", "Keep power, CAN, and the computer active during flashing; monitor packet progress and logs."),
                    step("等待最终校验和跳转。成功时显示“烧录完成，已跳转App”。", "Wait for final validation and jump. On success, the client reports that flashing completed and App was started."),
                    step("重新读取状态，核对App、版本、硬件信息和历史记录。", "Read status again and verify App, version, hardware information, and history."),
                ],
                "figure": fig("烧录进度、日志与成功提示", "Flashing Progress, Log, and Success Message"),
            },
            {
                "title": p("14.3 上位机内部执行顺序", "14.3 Client Execution Sequence"),
                "table": table(
                    ["阶段 / Phase", "处理 / Processing", "操作者观察 / Operator Observation"],
                    [
                        ["准备 / Prepare", "进入Boot并请求升级 / Enter Boot and request upgrade", "模式切换、目标分区 / Mode change, target slot"],
                        ["安全协商 / Security", "发送长度、CRC、Nonce和HMAC元数据 / Send length, CRC, nonce, and HMAC metadata", "无安全错误 / No security error"],
                        ["断点协商 / Resume", "获取起始序号和已写字节 / Obtain start sequence and bytes written", "可能从非零进度继续 / May continue from nonzero progress"],
                        ["数据传输 / Transfer", "每帧最多4字节，逐包确认序号和写入量 / Up to 4 bytes per frame with sequence/write acknowledgement", "进度持续增长 / Progress increases"],
                        ["结束 / Finalize", "HMAC、CRC、向量与Flash验证，设置活动分区 / HMAC, CRC, vector, flash validation; set active slot", "最终校验 / Final validation"],
                        ["运行 / Run", "跳转新App / Jump to new App", "成功提示和App状态 / Success message and App state"],
                    ],
                    [1900, 4700, 2500],
                ),
            },
            {
                "title": p("14.4 完成判定", "14.4 Completion Criteria"),
                "bullets": [
                    p("上位机明确显示烧录成功并已跳转App。", "The client explicitly reports successful flashing and App startup."),
                    p("重新读取状态可识别App，而不是仅显示CAN通道已连接。", "A fresh status read recognizes App, rather than only showing an open CAN channel."),
                    p("目标版本、硬件ID和预期工单一致。", "Target version and hardware ID match the work order."),
                    p("升级历史结果为成功，固件文件、大小、校验值、操作员和耗时合理。", "Upgrade history shows success with reasonable firmware file, size, checksum, operator, and duration."),
                    p("目标设备完成必要的功能自检。", "The target passes required functional checks."),
                ],
            },
        ],
    },
    {
        "no": 15,
        "cn": "断点续传、超时与异常恢复",
        "en": "Resume, Timeout, and Recovery",
        "sections": [
            {
                "title": p("15.1 可续传条件", "15.1 Resume Conditions"),
                "body": [
                    p("断点信息与固件长度、CRC、安全Nonce、HMAC和目标分区关联。只有相同目标、相同固件内容和相同密钥才能继续。改变文件内容、换密钥或强制App切换，会使原断点不再适用。", "Breakpoint data is associated with firmware length, CRC, security nonce, HMAC, and target slot. Resume requires the same target, identical firmware content, and the same key. Changing the image, changing the key, or forcing an App switch makes the old breakpoint inapplicable."),
                ],
            },
            {
                "title": p("15.2 断电或通信中断后的处理", "15.2 After Power or Communication Interruption"),
                "steps": [
                    step("不要立即执行App切换或更换固件，先记录错误提示和日志时间。", "Do not immediately switch App or change the image. First record the error and log time."),
                    step("恢复稳定供电和CAN连接，重新读取目标状态。", "Restore stable power and CAN connection, then read target status."),
                    step("重新选择与中断前完全相同的固件和密钥。", "Select exactly the same firmware and key used before interruption."),
                    step("再次点击“烧录并运行App”。上位机会从Boot返回的断点继续，必要时重发最近一段数据。", "Click Flash and Run App again. The client resumes from the breakpoint reported by Boot and may retransmit the most recent block."),
                    step("完成后按标准流程核对App和历史；原失败记录应保留用于审计。", "After completion, verify App and history using the standard procedure. Retain the original failed record for audit."),
                ],
                "figure": fig("中断后断点续传的进度示例", "Example of Resuming after Interruption"),
            },
            {
                "title": p("15.3 35秒升级空闲超时", "15.3 35-second Upgrade Idle Timeout"),
                "body": [
                    p("目标收到升级请求后，如果35秒内没有实际升级帧且原活动App有效，Boot会自动清除请求并返回App。页面的状态轮询不算升级帧。若选择文件或等待审批耗时较长，目标可能已返回App，此时直接重新点击烧录即可重新进入Boot流程。", "After an upgrade request, if no actual upgrade frame arrives for 35 seconds and the active App is valid, Boot clears the request and returns to App. Status polling does not count as upgrade traffic. If file selection or approval takes too long, the target may have returned to App; click Flash again to repeat the Boot-entry flow."),
                ],
                "callout": p("先准备好固件和密钥，再发起烧录；不要把设备长时间停留在等待升级状态。", "Prepare firmware and key before starting; do not leave the device waiting in upgrade state."),
            },
            {
                "title": p("15.4 恢复决策", "15.4 Recovery Decision"),
                "table": table(
                    ["现象 / Symptom", "优先动作 / First Action", "禁止动作 / Avoid"],
                    [
                        ["上位机崩溃或关闭 / Client crashed or closed", "重启、恢复CAN、用相同文件重试 / Restart, restore CAN, retry same files", "清除历史或换密钥 / Clearing history or changing key"],
                        ["目标断电 / Target power lost", "排除供电原因后用相同文件重试 / Fix power and retry same files", "带电反复插拔CAN / Repeated hot-plugging"],
                        ["进度停滞 / Progress stalled", "保存日志，检查总线错误和应答超时 / Save log; check bus errors and timeout", "立即强制切换App / Immediate forced App switch"],
                        ["目标已回App / Target returned to App", "重新点击烧录进入Boot / Click Flash again", "认为固件已成功 / Assuming flash succeeded"],
                    ],
                    [2600, 4100, 2400],
                ),
            },
        ],
    },
    {
        "no": 16,
        "cn": "App运行、复位与管理员App切换",
        "en": "Run App, Reset to Boot, and Administrator App Switch",
        "sections": [
            {
                "title": p("16.1 运行App", "16.1 Run App"),
                "steps": [
                    step("连接并读取状态，确认目标处于Boot。若已在App，无需重复执行。", "Connect and read status, confirming the target is in Boot. If already in App, no repeated action is needed."),
                    step("进入“固件烧录”页，点击“运行App”。", "Open Firmware Flashing and click Run App."),
                    step("等待目标响应并重新读取状态，确认进入有效活动App。", "Wait for the target response and read status again to confirm a valid active App."),
                ],
            },
            {
                "title": p("16.2 App复位到Boot", "16.2 Reset App to Boot"),
                "steps": [
                    step("确认目标当前处于App。若已在Boot，上位机不会重复复位。", "Confirm the target is in App. If already in Boot, the client does not repeat the reset."),
                    step("点击“App复位到Boot”。", "Click Reset App to Boot."),
                    step("观察模式切换和自动恢复倒计时。需要烧录时立即选择已准备的文件并启动。", "Observe mode change and the recovery countdown. If flashing is required, promptly select prepared files and start."),
                ],
                "figure": fig("运行App与App复位到Boot操作", "Run App and Reset App to Boot Operations"),
            },
            {
                "title": p("16.3 管理员App切换", "16.3 Administrator App Switch"),
                "body": [
                    p("App切换只对ADMIN账号显示并开放。该操作请求设备切换到另一合法、已认证的App分区，常用于受控回退或验证，不等同于烧录新固件。", "App Switch is visible and available only to ADMIN accounts. It asks the device to switch to the other valid, authenticated App slot, typically for controlled rollback or validation; it does not flash new firmware."),
                ],
                "steps": [
                    step("使用管理员账号登录，确认工单明确批准切换目标和原因。", "Sign in with an administrator account and confirm that the work order approves the target and reason."),
                    step("连接并读取当前活动App，核对另一分区为合法可用版本。", "Connect and read the active App; verify the other slot contains an approved valid version."),
                    step("确认最近一次烧录没有失败。上位机会阻止失败后直接切换。", "Confirm the most recent flash did not fail. The client blocks direct switching after a failed flash."),
                    step("点击“App切换”，阅读确认对话框。若存在未完成断点，切换会放弃该断点。", "Click App Switch and read the confirmation. Any unfinished breakpoint is abandoned by the switch."),
                    step("确认后执行，重新读取状态并完成目标功能验证。", "Confirm, execute, read status again, and complete target functional validation."),
                ],
                "figure": fig("管理员App切换确认对话框", "Administrator App-switch Confirmation"),
                "callout": p("App切换是高权限恢复操作。没有明确批准、另一分区版本不明或存在可续传升级时，不应执行。", "App switching is a privileged recovery operation. Do not perform it without explicit approval, when the other slot is unknown, or while a resumable upgrade remains."),
            },
        ],
    },
    {
        "no": 17,
        "cn": "历史记录、日志与用户中心",
        "en": "History, Logs, and User Center",
        "sections": [
            {
                "title": p("17.1 升级历史查询", "17.1 Upgrade-history Search"),
                "body": [
                    p("历史查询支持开始/结束时间、今天、近7天、本周、近30天、本月、全部以及硬件ID模糊搜索。默认时间范围为当天00:00到当前时间；开始时间晚于结束时间时会报错。", "History search supports start/end time, Today, Last 7 Days, This Week, Last 30 Days, This Month, All, and partial hardware-ID search. The default range is today 00:00 to the current time; an error is shown if start exceeds end."),
                ],
                "steps": [
                    step("选择快速时间范围，或手动输入开始和结束时间。", "Select a quick range or enter start and end times manually."),
                    step("如需定位设备，输入完整或部分硬件ID。", "To locate a target, enter all or part of its hardware ID."),
                    step("点击“查询”；点击“重置”恢复默认条件。", "Click Search; click Reset to restore defaults."),
                    step("结果每页20条，使用上一页/下一页浏览，并打开明细核对。", "Results show 20 rows per page. Use Previous/Next and open details for verification."),
                ],
                "figure": fig("升级历史筛选、列表与分页", "Upgrade-history Filters, List, and Pagination"),
            },
            {
                "title": p("17.2 记录内容与结果解释", "17.2 Record Contents and Result Interpretation"),
                "table": table(
                    ["类别 / Category", "典型字段 / Typical Fields"],
                    [
                        ["连接 / Connection", "适配器、通道、波特率、连接与断开时间 / Adapter, channel, bitrate, connect/disconnect times"],
                        ["目标 / Target", "硬件ID、UID、Flash容量、硬件/Boot/App版本 / Hardware ID, UID, flash size, hardware/Boot/App versions"],
                        ["固件 / Firmware", "文件名、格式、大小、SHA-256、CRC32、版本 / Filename, format, size, SHA-256, CRC32, version"],
                        ["安全 / Security", "密钥指纹，不保存密钥内容 / Key fingerprint, never key contents"],
                        ["结果 / Result", "成功、失败、中断、失败命令/状态/原因、操作者、耗时 / Success, failure, interruption, command/status/reason, operator, duration"],
                    ],
                    [2500, 6600],
                ),
                "body": [
                    p("成功耗时以秒记录并保留毫秒精度；失败或中断记录的耗时值为-1。程序启动时会把遗留RUNNING状态恢复为INTERRUPTED，并关闭未结束连接记录，原因标记为上位机崩溃或断电。", "Successful duration is stored in seconds with millisecond precision; failed or interrupted records use -1. On startup, stale RUNNING records are recovered as INTERRUPTED and unfinished connection sessions are closed, with a crash/power-loss reason."),
                ],
            },
            {
                "title": p("17.3 日志收集", "17.3 Log Collection"),
                "steps": [
                    step("发生问题后记录准确时间、账号、硬件ID、适配器、通道和波特率。", "After an issue, record exact time, account, hardware ID, adapter, channel, and bitrate."),
                    step("退出上位机后复制app.log及其轮转备份，避免新日志覆盖。", "After exiting the client, copy app.log and its rotated backups before new logs overwrite them."),
                    step("导出或截图对应历史明细，但遮盖任何可能的敏感路径或内部标识。", "Export or capture the matching history detail while masking sensitive paths or internal identifiers."),
                    step("不要附带固件密钥、私钥、密码或完整个人信息。", "Do not attach firmware keys, private keys, passwords, or unnecessary personal data."),
                ],
            },
            {
                "title": p("17.4 用户中心", "17.4 User Center"),
                "body": [
                    p("用户中心显示当前账号、姓名、账号类型和授权到期时间，并提供“问题反馈”和“退出登录”。Local离线版当前不开放在线问题反馈，故障资料应按组织规定的离线支持渠道提交。", "User Center displays account, display name, account type, and authorization expiration, and provides Feedback and Sign Out. Online feedback is not enabled in the Local Offline Edition; submit troubleshooting material through the approved offline support channel."),
                ],
                "figure": fig("用户中心与授权到期信息", "User Center and Authorization Expiration"),
            },
        ],
    },
    {
        "no": 18,
        "cn": "故障排查与状态码",
        "en": "Troubleshooting and Status Codes",
        "sections": [
            {
                "title": p("18.1 账号与授权问题", "18.1 Account and Authorization Issues"),
                "table": table(
                    ["现象 / Symptom", "可能原因 / Likely Cause", "处理 / Resolution"],
                    [
                        ["账号不存在 / Account not found", "未在本机注册或账号输入错误 / Not registered locally or typo", "核对账号；在原电脑完成注册 / Verify account; complete registration on original computer"],
                        ["密码错误 / Wrong password", "密码输入错误或已重置 / Incorrect or previously reset password", "使用最新密码；必要时生成重置申请 / Use latest password; create reset request if needed"],
                        ["授权已过期 / Authorization expired", "账号期限结束 / Validity ended", "生成延长授权申请 / Create extension request"],
                        ["机器ID不匹配 / Machine ID mismatch", "在其他电脑导入 / Import on another computer", "回到生成申请的原电脑 / Return to originating computer"],
                        ["找不到待处理申请 / Pending request not found", "本机数据库被清理或申请来自其他电脑 / Local data cleared or another computer", "重新生成申请并重新签发 / Create and sign a new request"],
                        ["授权已使用 / Authorization already used", "文件曾成功导入 / File already consumed", "不要重复导入；需要时重新走申请 / Do not reuse; create a new request if required"],
                        ["签名验证失败 / Signature failed", "文件损坏、篡改或签发密钥不受信 / Damaged, modified, or untrusted signer", "停止使用并让管理员核对来源 / Stop and have administrator verify source"],
                    ],
                    [2300, 3400, 3400],
                ),
            },
            {
                "title": p("18.2 CAN连接问题", "18.2 CAN Connection Issues"),
                "table": table(
                    ["现象 / Symptom", "检查顺序 / Check Order"],
                    [
                        ["硬件无法打开 / Adapter cannot open", "驱动与型号 → 设备编号 → 通道是否被占用 → USB连接 → 权限 / Driver/model → device number → channel contention → USB → permission"],
                        ["通道已连接但目标未识别 / Channel open, target unrecognized", "目标供电 → CAN_H/L极性 → 共地 → 终端 → 通道 → 125 kbps → 目标固件状态 / Target power → CAN polarity → ground → termination → channel → 125 kbps → target state"],
                        ["应答超时 / Response timeout", "目标模式 → 总线错误/无ACK → 波特率 → 线束质量 → 其他节点负载 / Target mode → bus error/no ACK → bitrate → harness → other-node load"],
                        ["ZLG波特率设置失败 / ZLG bitrate setup failed", "确认设备型号未选错、驱动/API版本匹配、通道未被其他程序打开 / Verify model selection, driver/API compatibility, and no channel contention"],
                    ],
                    [3200, 5900],
                ),
                "figure": fig("连接失败和目标未识别提示", "Connection Failure and Unrecognized-target Messages"),
            },
            {
                "title": p("18.3 固件与烧录问题", "18.3 Firmware and Flashing Issues"),
                "table": table(
                    ["现象 / Symptom", "原因与处理 / Cause and Resolution"],
                    [
                        ["文件格式或地址错误 / File format or address error", "使用批准的.bin/.hex/.ihx；核对向量表、A/B链接地址、HEX校验和与EOF。\nUse approved .bin/.hex/.ihx; verify vector table, A/B link address, HEX checksum, and EOF."],
                        ["固件超长 / Image too large", "镜像必须不超过45,056字节且仅落在一个App分区。\nImage must be at most 45,056 bytes and stay within one App slot."],
                        ["目标分区不匹配 / Target slot mismatch", "选择与Boot返回非活动分区一致的A/B构建。\nSelect the A/B build matching the inactive slot reported by Boot."],
                        ["密钥文件错误 / Invalid key file", "确认二进制正好48字节或文本正好96个十六进制字符。\nConfirm exactly 48 binary bytes or 96 hexadecimal text characters."],
                        ["HMAC认证失败 / HMAC authentication failed", "通常为密钥不匹配或安全元数据不一致；停止试钥并核对发布配置。\nUsually a key or security-metadata mismatch; stop trying keys and verify release configuration."],
                        ["序号错误 / Sequence error", "检查丢包、重复包、总线负载；恢复通信后用相同文件续传。\nCheck loss, duplication, and bus load; restore communication and resume with the same files."],
                        ["Flash擦写失败 / Flash erase/write failed", "保留日志，确认供电和目标Flash状态；重复失败时转硬件/Boot分析。\nPreserve logs, verify power and target flash; escalate repeated failures to hardware/Boot analysis."],
                        ["最终CRC/向量失败 / Final CRC/vector failure", "固件内容、链接分区或传输不正确；不要切换App，核对构建与文件哈希。\nImage content, linked slot, or transfer is invalid; do not switch App, verify build and file hash."],
                    ],
                    [3200, 5900],
                ),
            },
            {
                "title": p("18.4 Boot状态码", "18.4 Boot Status Codes"),
                "table": table(
                    ["状态 / Status", "含义 / Meaning", "处理建议 / Recommended Action"],
                    [
                        ["0x00", "成功 / Success", "继续流程并核对最终状态 / Continue and verify final state"],
                        ["0x01", "未知命令 / Unknown command", "核对客户端与Boot版本兼容性 / Check client-Boot compatibility"],
                        ["0x02", "当前状态不允许 / State not allowed", "重新读取模式，按正确顺序操作 / Read mode and repeat in correct order"],
                        ["0x03", "固件或数据长度错误 / Firmware or data length", "核对镜像大小、格式和分包 / Verify image size, format, packets"],
                        ["0x04", "Flash擦除或写入错误 / Flash erase/write", "检查供电和目标Flash，保留日志 / Check power and target flash; preserve logs"],
                        ["0x05", "数据序号错误 / Sequence error", "检查CAN稳定性并使用相同文件恢复 / Check CAN and resume with same files"],
                        ["0x06", "CRC32错误 / CRC32 error", "核对固件哈希，重新传输 / Verify image hash and retransmit"],
                        ["0x07", "目标App或向量验证失败 / Target App or vector invalid", "核对A/B构建、向量表和硬件版本 / Verify A/B build, vector table, hardware"],
                        ["0x08", "HMAC认证失败 / HMAC authentication failed", "核对受控密钥与目标配置 / Verify controlled key and target configuration"],
                        ["0x09", "安全元数据错误 / Security metadata error", "核对客户端/Boot版本、镜像与密钥 / Verify client/Boot version, image, and key"],
                    ],
                    [1500, 3600, 4000],
                ),
            },
            {
                "title": p("18.5 升级问题上报清单", "18.5 Escalation Checklist"),
                "bullets": [
                    p("问题发生时间和时区、工单号、操作账号与账号角色。", "Issue time and timezone, work-order number, operator account and role."),
                    p("上位机版本、Windows版本、CAN适配器型号/通道/驱动版本/波特率。", "Client version, Windows version, CAN adapter/model/channel/driver/bitrate."),
                    p("目标硬件ID、UID、Boot/App版本和当时模式。", "Target hardware ID, UID, Boot/App versions, and mode."),
                    p("固件文件名、格式、大小、发布哈希和目标A/B分区；不要提交固件密钥。", "Firmware filename, format, size, release hash, and A/B slot; do not submit the firmware key."),
                    p("完整操作步骤、错误消息、状态码、历史明细和app.log轮转文件。", "Exact steps, error message, status code, history detail, and rotated app.log files."),
                    p("供电、线束、终端和其他总线节点的现场检查结果。", "Results of power, harness, termination, and other-node checks."),
                ],
            },
        ],
    },
    {
        "no": 19,
        "cn": "维护、备份与附录",
        "en": "Maintenance, Backup, and Appendices",
        "sections": [
            {
                "title": p("19.1 软件更新与回退", "19.1 Software Update and Rollback"),
                "steps": [
                    step("获取批准的发布包、版本说明和校验值，禁止直接覆盖未知来源文件。", "Obtain the approved release package, notes, and checksum; never overwrite with files from an unknown source."),
                    step("退出客户端和管理员工具，备份本机数据与签发台账。", "Exit the client and administrator tool and back up local data and the issuance ledger."),
                    step("在代表性CAN硬件和目标版本上验证登录、授权导入、连接、烧录、恢复与历史。", "Validate sign-in, authorization import, connection, flashing, recovery, and history with representative adapters and target versions."),
                    step("更新后记录软件版本和验证结果；回退时同样保留变更记录。", "Record software version and validation results after update; retain change records for rollback as well."),
                ],
            },
            {
                "title": p("19.2 备份建议", "19.2 Backup Recommendations"),
                "table": table(
                    ["对象 / Object", "频率 / Frequency", "恢复注意 / Restore Note"],
                    [
                        ["客户端升级历史 / Client upgrade history", "按生产审计周期 / Per production audit cycle", "退出软件后备份；恢复后验证查询 / Exit before backup; verify search after restore"],
                        ["客户端账号库 / Client account database", "按本机管理策略 / Per workstation policy", "机器绑定不因复制而迁移 / Machine binding does not migrate by copy"],
                        ["签发台账 / Issuance ledger", "每次批量签发后或每日 / After batches or daily", "单一受控主副本；禁止手工编辑 / One controlled master; no manual edits"],
                        ["授权签名私钥 / Signing private key", "生成/轮换时及定期校验 / At creation/rotation and periodic checks", "加密、离线、双人控制或等效制度 / Encrypted, offline, dual control or equivalent"],
                        ["发布固件与哈希 / Released firmware and hashes", "每次发布 / Every release", "与密钥标识和硬件适用范围关联 / Associate with key ID and hardware scope"],
                    ],
                    [2700, 2600, 3800],
                ),
            },
            {
                "title": p("19.3 文件命名建议", "19.3 Suggested File Naming"),
                "table": table(
                    ["类型 / Type", "建议示例 / Suggested Example"],
                    [
                        ["申请文件 / Request", "<工单>_<账号>_<动作>_<机器ID尾码>.canreq.json"],
                        ["授权文件 / Authorization", "<工单>_<账号>_<动作>_<机器ID尾码>.canauth.json"],
                        ["固件 / Firmware", "<产品>_<硬件>_<AppA或AppB>_<版本>.<格式>"],
                        ["问题包 / Support bundle", "<工单>_<硬件ID>_<日期时间>_logs.zip"],
                    ],
                    [3000, 6100],
                ),
                "body": [
                    p("文件名不得包含密码、私钥密码、固件密钥或其他秘密。名称只用于辅助识别，签发和导入仍以文件内的签名、请求摘要、机器ID和账号验证为准。", "Filenames must not contain passwords, private-key passwords, firmware keys, or other secrets. Names are only for identification; signing and import rely on in-file signature, request digest, machine ID, and account verification."),
                ],
            },
            {
                "title": p("19.4 现场操作记录模板", "19.4 Field Operation Record Template"),
                "table": table(
                    ["字段 / Field", "填写 / Entry"],
                    [
                        ["工单号 / Work order", ""],
                        ["日期、工位、操作者 / Date, station, operator", ""],
                        ["账号与角色 / Account and role", ""],
                        ["硬件ID/UID / Hardware ID/UID", ""],
                        ["适配器、通道、波特率 / Adapter, channel, bitrate", ""],
                        ["烧录前App/版本 / Pre-flash App/version", ""],
                        ["固件文件、版本、分区、哈希 / Firmware, version, slot, hash", ""],
                        ["烧录结果与耗时 / Result and duration", ""],
                        ["烧录后App/版本 / Post-flash App/version", ""],
                        ["异常与处置 / Exception and disposition", ""],
                        ["复核人 / Reviewer", ""],
                    ],
                    [3900, 5200],
                ),
            },
            {
                "title": p("19.5 最终发布截图清单", "19.5 Final-release Screenshot Checklist"),
                "body": [
                    p("本版文档已为关键界面设置截图占位。正式发布前可在不改变操作文字的前提下替换为经过脱敏的实机截图，并保持图号、标题和版式不变。", "This edition includes placeholders for key UI images. Before formal release, replace them with sanitized screenshots without changing the operating text, figure number, caption, or layout."),
                ],
                "bullets": [
                    p("登录、注册、延长授权、密码重置、授权登录。", "Sign-in, registration, extension, password reset, authorized login."),
                    p("管理员工具主界面、申请预览、注册签发、延长签发和确认对话框。", "Administrator main window, request preview, registration signing, extension signing, confirmation."),
                    p("主界面、CAN连接、目标状态、固件与密钥选择、烧录进度和成功结果。", "Main window, CAN connection, target status, firmware/key selection, progress, and success result."),
                    p("断点续传、App控制、管理员切换、历史查询、用户中心和典型错误。", "Resume, App control, administrator switch, history, User Center, and typical errors."),
                ],
            },
        ],
    },
]
