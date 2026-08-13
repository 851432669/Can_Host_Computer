# Local 使用日志账号隔离设计

## 目标

Local 离线版上位机的“使用日志”只能展示当前登录账号产生的历史烧录记录。该规则对 USER 和 ADMIN 角色完全一致。

## 已确认规则

- 查询范围由当前登录会话的账号强制决定，界面不提供切换或输入其他账号的入口。
- 列表、记录总数、分页、时间筛选和硬件 ID 筛选必须使用同一账号条件。
- 账号比较忽略大小写，与本地账号库的登录匹配规则一致。
- 旧数据中 `operator_username` 为空的记录不归属任何已登录账号，不予展示。
- 管理员账号不具备跨账号查看烧录历史的特权。

## 设计

`LocalAuditStore.query_usage_logs()` 将当前账号作为必填参数，并在 SQLite `WHERE` 子句中加入 `u.operator_username = ? COLLATE NOCASE`。`MainWindow._query_usage_history()` 只传入登录会话保存的 `_operator_username`，使界面无法绕过数据层的账号边界。兼容接口 `recent_usage_logs()` 同样要求明确传入账号。

## 验证

构造两个大小写不同、记录交错的账号数据，分别查询并核对列表内容、总数、分页和硬件 ID 筛选；同时确认空账号旧记录不可见，并运行现有审计历史测试集。
