"""业务异常不依赖 FastAPI，便于单元测试和未来复用。"""


class BusinessError(Exception):
    """表示 BusinessError 对应的可识别业务异常。"""
    def __init__(self, message: str, *, code: str, status_code: int = 400,
                 details: dict | None = None):
        """初始化 BusinessError，保存依赖并建立默认状态。"""
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}
