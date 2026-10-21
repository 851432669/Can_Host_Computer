"""软件自身的发布版本；与板上 App 固件版本完全独立。"""
import json
from pathlib import Path

_release = json.loads(
    Path(__file__).with_name("software_release.json").read_text(encoding="utf-8")
)
SOFTWARE_VERSION = _release["version"]
SOFTWARE_AUTHOR = _release.get("author", "Zeng_weibo")


def software_title(name):
    """GUI 调用此接口统一显示版本，不修改任何烧录协议或固件版本。"""
    return f"{name} v{SOFTWARE_VERSION}"
