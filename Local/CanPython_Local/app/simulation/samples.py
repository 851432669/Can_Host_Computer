"""Virtual CAN 示例固件资源：连接页通过主窗口调用，不建立额外测试窗口。"""
import shutil
import sys
from pathlib import Path

from .context import simulation_data_dir


def copy_samples() -> list[Path]:
    """将随包编译的 App 样例复制到持久目录，供普通文件选择控件使用。"""
    bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    target = simulation_data_dir() / "samples"
    target.mkdir(parents=True, exist_ok=True)
    found = []
    for name in ("CAN_App_Primary.hex", "CAN_App_Primary_Blink.hex"):
        source = bundle / "simulation_samples" / name
        if not source.is_file():
            source = Path(__file__).resolve().parents[4] / "Can_App" / "MDK-ARM" / "CAN" / (
                "Primary" if name == "CAN_App_Primary.hex" else "Primary_Blink") / name
        if source.is_file():
            destination = target / name
            if not destination.exists():
                shutil.copyfile(source, destination)
            found.append(destination)
    return found
