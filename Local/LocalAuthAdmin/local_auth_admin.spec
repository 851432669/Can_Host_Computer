# -*- mode: python ; coding: utf-8 -*-
"""兼容入口统一使用管理员工具发行配置，不复制私钥或数据库。"""
from pathlib import Path
viewer_spec = Path(SPECPATH).resolve().parents[1] / "Tools/CanAuditViewer/CAN加密日志查看器.spec"
SPECPATH = str(viewer_spec.parent)
exec(compile(viewer_spec.read_text(encoding="utf-8"), str(viewer_spec), "exec"))
