"""登录窗口尺寸与页面切换策略；Local/Cloud 共用，不介入认证或账号存储。"""
from PyQt6.QtWidgets import QSizePolicy

LOGIN_WIDTH, LOGIN_HEIGHT = 320, 460


def configure_login_layout(window, pages, logo) -> None:
    """窗口组装完成后调用；登录页显示高清标识，子表单隐藏标识以保留完整操作空间。"""
    window.setFixedSize(LOGIN_WIDTH, LOGIN_HEIGHT)
    pages.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)

    def show_page(index):
        """仅调整顶部标识的可见性，注册、找回密码、延期操作及窗口尺寸保持不变。"""
        logo.setVisible(index == 0)

    pages.currentChanged.connect(show_page)
    show_page(pages.currentIndex())
