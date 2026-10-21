"""虚拟模块诊断：仅供界面流程测试，绝不宣称实际硬件检测结果。"""
import struct
import time


class SimulatedDiagnostics:
    """虚拟设备持有模块快照；字段和真实App协议一致。"""

    def __init__(self):
        """初始无快照，收到0号查询时按当前时间生成。"""
        self.snapshot = {}

    def handle(self, device, response_id, command, payload):
        """处理只读快照或显式保留区测试，不访问真实硬件和参数文件。"""
        field = payload[1] if len(payload) > 1 else 255
        if command == 7:
            if field != 1 or len(payload) < 3 or payload[2] != 0xA5:
                return device.reply(response_id, command, 3, field)
            device.state["diagnostic_eeprom_test"] = 2
            device.store.save(device.state)
            return device.reply(response_id, command, 0, field, 1)
        if field >= 39:
            return device.reply(response_id, command, 3, field)
        if field == 0 or not self.snapshot:
            self.snapshot = {p: 0 for p in range(39)}
            self.snapshot.update({
                0: 1, 1: 120, 2: 1780, 3: 2, 4: 1, 5: 1, 6: 23, 7: 1, 8: 1,
                16: 1, 17: 1, 18: 312304000, 19: 1214737000, 20: 12,
                21: 0, 22: int(time.time()), 32: 2 if device.state.get(
                    "diagnostic_eeprom_test") == 2 else 1, 33: 65536,
                36: device.state.get("diagnostic_eeprom_test", 0), 38: 2209,
            })
            for p, word in enumerate(struct.unpack("<IIII", b"860000000000001\0"), 9):
                self.snapshot[p] = word
        return device.reply(response_id, command, 0, field, self.snapshot[field])

