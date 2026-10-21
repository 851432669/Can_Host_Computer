"""可复用的登录记忆控件控制器；只处理输入回填，不能替代认证服务。"""
import logging
import os
from PyQt6.QtWidgets import QCheckBox


class LoginMemory:
    """Local/Cloud共用：始终记住成功账号，只有主动勾选才保存密码密文。"""

    def __init__(self, username_edit, password_edit, store, fallback_username: str = ""):
        """页面完成输入框创建后调用；密码框保持Password回显模式。"""
        self.username_edit = username_edit
        self.password_edit = password_edit
        self.store = store
        self.checkbox = QCheckBox("记住密码")
        self.checkbox.setToolTip("使用Windows本机用户加密保存；公用电脑请勿勾选。不会自动登录。")
        self.checkbox.setStyleSheet("QCheckBox {color:#718095;font-size:12px;spacing:7px;}")
        self.checkbox.setEnabled(os.name == "nt")
        saved = store.load()
        self._username = saved.username or fallback_username
        self.username_edit.setText(self._username)
        self.password_edit.setText(saved.password)
        self.checkbox.setChecked(saved.remember_password)
        self._has_secret = saved.remember_password
        self.checkbox.toggled.connect(self._remember_toggled)
        self.username_edit.textChanged.connect(self._username_changed)

    def _remember_toggled(self, checked: bool) -> None:
        """取消勾选立即清除落盘密文，不必等到再次登录；勾选本身不保存未验证密码。"""
        if not checked:
            self.forget_password(clear_input=False)

    def _username_changed(self, username: str) -> None:
        """切换账号不携带另一账号密码；原账号密文同时清除，不改账号授权状态。"""
        if username.strip().casefold() != self._username.casefold():
            self.password_edit.clear()
            if self._has_secret:
                self.forget_password(clear_input=False)
            self.checkbox.blockSignals(True)
            self.checkbox.setChecked(False)
            self.checkbox.blockSignals(False)

    def forget_password(self, clear_input: bool = True) -> None:
        """密码修改或取消记忆调用；只清本偏好，不触碰许可证、数据库密码或其他版本。"""
        try:
            self.store.forget_password()
        except OSError:
            self.checkbox.setToolTip("无法更新登录记忆文件，请检查本机目录权限")
            logging.getLogger(__name__).warning("登录记忆清理失败，未输出认证凭据")
        self._has_secret = False
        if clear_input:
            self.password_edit.clear()
            self.checkbox.blockSignals(True)
            self.checkbox.setChecked(False)
            self.checkbox.blockSignals(False)

    def authenticated(self, username: str, password: str = "") -> None:
        """成功认证回调调用；失败尝试不得覆盖上次账号，不得保存未验证的密码。"""
        try:
            warning = self.store.save(username, password, self.checkbox.isChecked())
            if warning:
                self.checkbox.setToolTip(warning)
                self.checkbox.blockSignals(True)
                self.checkbox.setChecked(False)
                self.checkbox.blockSignals(False)
            self._username = username.strip()
            self._has_secret = bool(password and self.checkbox.isChecked() and not warning)
        except OSError:
            self.checkbox.setToolTip("本机登录记忆未保存，不影响本次登录")
            logging.getLogger(__name__).warning("登录记忆保存失败，未输出认证凭据")

