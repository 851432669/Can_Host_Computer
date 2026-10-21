"""模拟设备状态存储：版本与下载断点独立保存在模拟目录中。"""
import json
from pathlib import Path

from ..domain.protocol import BootloaderError


class SimulatorStore:
    """设备模型上层调用；只负责 JSON 读取与原子替换，不控制 GUI 或真实 Flash。"""

    def __init__(self, directory: Path) -> None:
        """建立独立状态文件，初始设备运行 1.0.0，尚无上一版本。"""
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "device_state.json"

    def load(self) -> dict:
        """重新启动模拟程序时恢复版本及最后已提交的下载块。"""
        if not self.path.exists():
            return {"mode": "App", "image_state": 3, "version": 1000000,
                    "backup": None, "nonce": "", "tag": "", "size": 0,
                    "crc": 0, "cipher": "", "active": False,
                    "faulted_images": [], "boot_deadline": 0.0,
                    "transition": "", "transition_at": 0.0}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise BootloaderError("模拟状态文件损坏，请关闭程序后重置模拟状态") from exc

    def save(self, state: dict) -> None:
        """先写临时文件再替换，避免正常软件退出打断 JSON 写入。"""
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)
