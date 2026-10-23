"""两版共用设备操作策略：GUI 不能替代后台权限检查，也不能开放未知操作旁路。"""
WRITE_OPERATIONS = frozenset(("flash", "jump", "reset", "rollback", "diagnostics_test"))
READ_OPERATIONS = frozenset(("connect", "probe", "diagnostics_all", "diagnostics_ec200u",
                             "diagnostics_gnss", "diagnostics_eeprom"))


def check_role(role, operation):
    """授权服务使用最新可信角色调用；回滚始终要求管理员，不信任按钮的启用状态。"""
    if operation not in WRITE_OPERATIONS or role not in ("USER", "ADMIN"):
        raise ValueError("设备操作或账号权限无效，请重新登录")
    if operation == "rollback" and role != "ADMIN":
        raise ValueError("权限不足：只有管理员可以回滚固件")


def check_worker(operation, authorize):
    """工作线程打开 CAN 之前调用；缺少认证上下文时拒绝写操作，读取操作保持原行为。"""
    if operation in WRITE_OPERATIONS:
        if authorize is None:
            raise ValueError("设备操作缺少有效登录授权，请先登录")
        authorize(operation)
    elif operation not in READ_OPERATIONS:
        raise ValueError("不支持的设备操作")


def bind_operation_check(service, session):
    """GUI 创建任务时固定身份；真正执行时交给账号服务重新验证当前授权。"""
    identity = (getattr(session, "username", None), getattr(session, "machine_id", None))

    def authorize(operation):
        """任务排队之后身份不能被替换；不在 CAN 传输中途撤销已开始的安全写入。"""
        if (service is None or session is None
                or (session.username, session.machine_id) != identity):
            raise ValueError("登录会话无效，请重新登录")
        service.authorize_operation(session, operation)

    return authorize
