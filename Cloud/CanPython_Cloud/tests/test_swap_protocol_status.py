"""新Swap状态协议与旧A/B Boot应答兼容测试。"""

from __future__ import annotations

import struct
import unittest
from types import SimpleNamespace

from app.domain.protocol import (
    CAN_ID_APP_COMMAND, CAN_ID_APP_RESPONSE, CAN_ID_COMMAND, CAN_ID_RESPONSE,
    CMD_INFO, INFO_SWAP_STATE_FLAG,
)
from app.services.bootloader import CanBootHost


class _StatusTransport:
    def __init__(self, boot_sequence: int | None = None,
                 app_state: int | None = None) -> None:
        self.boot_sequence = boot_sequence
        self.app_state = app_state
        self.last_id = 0
        self.sent = False

    def discard_rx(self) -> None:
        self.sent = False

    def send(self, arbitration_id: int, payload: bytes) -> None:
        self.last_id = arbitration_id
        self.sent = True

    def recv(self, _timeout: float):
        if not self.sent:
            return None
        self.sent = False
        if self.last_id == CAN_ID_COMMAND and self.boot_sequence is not None:
            return SimpleNamespace(
                arbitration_id=CAN_ID_RESPONSE,
                data=struct.pack("<BBHI", CMD_INFO, 0, self.boot_sequence,
                                 0x08013000),
            )
        if self.last_id == CAN_ID_APP_COMMAND and self.app_state is not None:
            return SimpleNamespace(
                arbitration_id=CAN_ID_APP_RESPONSE,
                data=bytes((CMD_INFO, 0, self.app_state, 2)) +
                     (2_000_001).to_bytes(4, "little"),
            )
        return None


def _host(transport: _StatusTransport) -> CanBootHost:
    host = CanBootHost.__new__(CanBootHost)
    host.transport = transport
    host._device_info_part = lambda *_args, **_kwargs: 2_000_001
    return host


class SwapProtocolStatusTests(unittest.TestCase):
    def test_new_boot_reports_testing_state(self) -> None:
        mode = _host(_StatusTransport(
            boot_sequence=INFO_SWAP_STATE_FLAG | 7
        )).detect_current_slot(timeout=0.01)
        self.assertIn("Boot 模式", mode)
        self.assertIn("试运行", mode)

    def test_old_boot_slot_reply_still_works(self) -> None:
        mode = _host(_StatusTransport(boot_sequence=1)).detect_current_slot(
            timeout=0.01
        )
        self.assertIn("当前活动 App B", mode)

    def test_new_app_reports_primary_and_testing(self) -> None:
        mode = _host(_StatusTransport(app_state=7)).detect_current_slot(
            timeout=0.01
        )
        self.assertIn("Primary App", mode)
        self.assertIn("等待确认", mode)

    def test_flash_success_waits_for_confirmed_primary(self) -> None:
        host = CanBootHost.__new__(CanBootHost)
        modes = iter((
            "Boot 模式，正在交换",
            "App 模式，当前运行 Primary App（新版本试运行，等待确认），版本 2.0.1",
            "App 模式，当前运行 Primary App（正式版本（可回退）），版本 2.0.1",
        ))
        host.detect_current_slot = lambda timeout=0.5: next(modes)
        host._wait_app_confirmation(timeout=2.0)

    def test_legacy_app_after_swap_is_reported_as_revert(self) -> None:
        host = CanBootHost.__new__(CanBootHost)
        host.detect_current_slot = lambda timeout=0.5: (
            "App 模式，当前运行 App A，版本未知（旧版协议）"
        )
        with self.assertRaisesRegex(Exception, "已回退"):
            host._wait_app_confirmation(timeout=1.0)

    def test_confirmed_but_wrong_version_is_not_success(self) -> None:
        host = CanBootHost.__new__(CanBootHost)
        host.detect_current_slot = lambda timeout=0.5: (
            "App 模式，当前运行 Primary App（正式版本（可回退）），版本 1.0.0"
        )
        host.get_device_info = lambda _mode: {"app_version_code": 1_000_000}
        with self.assertRaisesRegex(Exception, "版本与所选固件不一致"):
            host._wait_app_confirmation(
                timeout=1.0, expected_version_code=2_000_001
            )


if __name__ == "__main__":
    unittest.main()
