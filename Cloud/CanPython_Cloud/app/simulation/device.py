"""虚拟 STM32 协议设备：总线适配器调用，不直接访问窗口或实际硬件。"""
import struct
import time
from threading import RLock

from ..domain.protocol import (
    CAN_ID_COMMAND, CAN_ID_DATA, CAN_ID_APP_COMMAND, CAN_ID_RESPONSE, CAN_ID_APP_RESPONSE,
    APP_SECONDARY_ADDRESS, CMD_INFO, CMD_DEVICE_INFO, CMD_RESET_BOOT,
    CMD_ENTER_UPDATE, CMD_JUMP_APP, CMD_PROGRESS, CMD_SEC_NONCE, CMD_AUTH_TAG,
    CMD_START, CMD_DATA, CMD_FINISH, CMD_ABORT, CMD_ROLLBACK, INFO_SWAP_STATE_FLAG,
)
from .context import duration
from .store import SimulatorStore
from .image import ImageDownload
from .diagnostics import SimulatedDiagnostics


class SimulatedDevice:
    """在软件中处理真实命令帧；模拟版本、掉线续传与试运行，不执行真实 Flash 操作。"""

    def __init__(self, directory) -> None:
        """加载独立状态，跨后台工作线程共用同一台虚拟设备。"""
        self.lock = RLock()
        self.store = SimulatorStore(directory)
        self.state = self.store.load()
        self.download = ImageDownload(self.state, self.store)
        self.diagnostics = SimulatedDiagnostics()

    @staticmethod
    def reply(response_id: int, command: int, status=0, sequence=0, value=0):
        """生成现有上位机能够解析的标准八字节应答。"""
        return response_id, struct.pack("<BBHI", command, status, sequence, value)

    def tick(self) -> None:
        """查询时推进交换/确认与 Boot 自动恢复计时，状态变化后持久化。"""
        now, state = time.time(), self.state
        if state["transition"] and now >= state["transition_at"]:
            transition = state["transition"]
            state["transition"] = ""
            if transition == "rollback":
                self._begin_testing(state["backup"])
            elif transition == "confirm":
                state["image_state"] = 4 if state["backup"] is not None else 3
            elif transition == "reject":
                state.update(version=state["backup"], backup=None, image_state=3)
            self.store.save(state)
        if state["mode"] == "Boot" and now >= state["boot_deadline"]:
            state["mode"] = "App"
            self.store.save(state)

    def _begin_testing(self, version: int, reject=False) -> None:
        """模拟交换后的 App 试运行，三秒后确认或回退；下载断点此时清除。"""
        state = self.state
        state.update(backup=state["version"], version=version, mode="App", image_state=7,
                     active=False, cipher="", transition="reject" if reject else "confirm",
                     transition_at=time.time() + duration(3.0))
        self.download.cipher.clear()
        self.store.save(state)

    def handle(self, arbitration_id: int, data: bytes, scenario: str):
        """总线发送入口：串行分发帧；无应答或断线标记交由总线层处理。"""
        with self.lock:
            self.tick()
            if not data:
                return None
            command, state = data[0], self.state
            is_app = arbitration_id == CAN_ID_APP_COMMAND
            if is_app != (state["mode"] == "App"):
                return None
            response = CAN_ID_APP_RESPONSE if is_app else CAN_ID_RESPONSE
            if is_app and command in (6, 7):
                return self.diagnostics.handle(self, response, command, data)
            if command == CMD_INFO:
                if is_app:
                    return response, bytes((command, 0, state["image_state"], 2)) + struct.pack("<I", state["version"])
                return self.reply(response, command, 0, INFO_SWAP_STATE_FLAG | state["image_state"], APP_SECONDARY_ADDRESS)
            if command == CMD_DEVICE_INFO:
                part = data[1]
                uid = b"SIM-STM32-01"
                parts = [128 << 24 | 1 << 8 | 2] + list(struct.unpack("<III", uid))
                # 旧 Boot 版本片段返回零，与新版固件一致；上位机只查询 App 版本。
                parts += [state["version"], 0]
                return self.reply(response, command, 0, part, parts[part])
            if is_app and command == CMD_RESET_BOOT:
                state.update(mode="Boot", boot_deadline=time.time() + 35)
                self.store.save(state)
                return self.reply(response, command)
            if is_app:
                return self.reply(response, command, 1)
            if command == CMD_ENTER_UPDATE:
                state["boot_deadline"] = time.time() + 35
                self.store.save(state)
                return self.reply(response, command)
            if command == CMD_JUMP_APP:
                state["mode"] = "App"
                self.store.save(state)
                return self.reply(response, command)
            if command == CMD_PROGRESS:
                return self.reply(response, command, 0 if state["active"] else 2,
                                  (len(self.download.cipher) + 3) // 4, len(self.download.cipher))
            if command in (CMD_SEC_NONCE, CMD_AUTH_TAG):
                return self.reply(response, command, *self.download.metadata(command, data[1], data[2:]))
            if command == CMD_ABORT:
                self.download.abort()
                return self.reply(response, command)
            if command == CMD_START:
                size, crc = struct.unpack_from("<HI", data, 1)
                return self.reply(response, command, *self.download.start(size, crc))
            if arbitration_id == CAN_ID_DATA and command == CMD_DATA:
                state["boot_deadline"] = time.time() + 35
                token = state["nonce"] + state["tag"]
                if (scenario.startswith("传输中断") and len(self.download.cipher) >= 2048
                        and token not in state["faulted_images"]):
                    # 故障仅触发一次；保留最后提交块，下次重新连接可直接续传。
                    state["faulted_images"].append(token)
                    self.store.save(state)
                    return "disconnect"
                sequence = int.from_bytes(data[1:3], "little")
                time.sleep(duration(0.0025))
                return self.reply(response, command, *self.download.data(sequence, data[4:4 + data[3]]))
            if command == CMD_FINISH:
                status, version = self.download.validate(scenario)
                if status:
                    return self.reply(response, command, status)
                time.sleep(duration(1.5))
                self._begin_testing(version, reject=scenario == "App启动确认失败")
                return self.reply(response, command, value=state["crc"])
            if command == CMD_ROLLBACK:
                if state["backup"] is None or state["image_state"] != 4:
                    return self.reply(response, command, 7)
                if scenario == "回滚中模拟掉电":
                    state.update(image_state=8, transition="rollback",
                                 transition_at=time.time() + duration(2))
                    self.store.save(state)
                    return None  # 丢失完成应答，由真实上位机的恢复轮询确认结果。
                time.sleep(duration(1.5))
                self._begin_testing(state["backup"])
                return self.reply(response, command, sequence=INFO_SWAP_STATE_FLAG | 7)
            return self.reply(response, command, 1)
