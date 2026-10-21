"""紧凑登录主题；保持原渐变背景和账号交互，只统一尺寸相关的控件样式。"""

LOGIN_STYLE = """
#background { border-radius: 12px; border: 1px solid #b9c9dc; }
QLabel { color: #40516a; font-size: 13px; }
QLabel#heading { font-size: 17px; font-weight: 600; margin-bottom: 4px; }
QFrame#card { background: transparent; border: none; }
QLineEdit {
    background: rgba(255,255,255,225); border: 1px solid rgba(255,255,255,180);
    border-radius: 9px; padding: 0 13px; min-height: 34px;
    color: #26364f; font-size: 14px;
}
QLineEdit:focus { border: 1px solid #70b9f4; }
QPushButton { min-height: 26px; border-radius: 7px; font-size: 13px; }
QPushButton#primary {
    min-height: 38px; border: none; border-radius: 9px;
    background: #80c5f5; color: white; font-size: 15px;
}
QPushButton#primary:hover { background: #62b7f1; }
QPushButton#primary:pressed { background: #4ca8e6; }
QPushButton#primary:disabled { background: #b8d8ed; color: #f8fcff; }
QPushButton#secondary {
    min-height: 32px; border: 1px solid #b8d3ec; border-radius: 8px;
    background: rgba(255,255,255,150); color: #2778ad;
}
QPushButton#link { border: none; background: transparent; color: #238fe5; font-size: 12px; }
QPushButton#link:hover { color: #0874c8; text-decoration: underline; }
QPushButton#action {
    min-height: 28px; padding: 0 3px; color: #238fe5;
    background: rgba(255,255,255,180); border: 1px solid #c7ddec;
    border-radius: 6px; font-size: 12px;
}
QPushButton#action:hover { background: #e1effc; }
QLabel#statusText { color: #78899d; font-size: 11px; }
QFrame#separator { color: #d4e0ec; margin: 2px 0; }
QPushButton#windowButton, QPushButton#closeButton {
    width: 28px; height: 24px; min-height: 24px;
    border: none; border-radius: 5px; background: transparent;
}
QPushButton#windowButton:hover { background: rgba(255,255,255,120); }
QPushButton#closeButton:hover { background: #e95b64; color: white; }
"""
