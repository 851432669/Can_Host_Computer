"""业务异常不依赖 FastAPI，便于单元测试和未来复用。"""


class BusinessError(Exception):
    def __init__(self, message: str, *, code: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code

