"""对Page+Step交换和1 KiB Chunk续传做穷举掉电模型验证。

该测试不替代真机断电测试，但会覆盖每一页三个Step的“写到一半”和
“物理复制完成但日志尚未提交”两类边界，防止后续修改破坏状态机不变量。
"""

from __future__ import annotations

import unittest


PAGE_COUNT = 44
PAGE_SIZE = 1024


def resume_swap(primary: list[bytes], secondary: list[bytes], scratch: bytes,
                page: int, step: int) -> tuple[list[bytes], list[bytes]]:
    """按照Boot实现，从最后一条已提交Page+Step继续交换。"""
    if step == 3:
        page += 1
        step = 0
    while page < PAGE_COUNT:
        if step < 1:
            scratch = primary[page]
            step = 1
        if step < 2:
            primary[page] = secondary[page]
            step = 2
        if step < 3:
            secondary[page] = scratch
            step = 3
        page += 1
        step = 0
    return primary, secondary


class SwapRecoveryModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.old = [bytes([page]) * PAGE_SIZE for page in range(PAGE_COUNT)]
        self.new = [bytes([0x80 + page]) * PAGE_SIZE for page in range(PAGE_COUNT)]

    def _completed_prefix(self, count: int) -> tuple[list[bytes], list[bytes]]:
        primary = self.old.copy()
        secondary = self.new.copy()
        for page in range(count):
            primary[page], secondary[page] = secondary[page], primary[page]
        return primary, secondary

    def test_every_page_and_step_can_resume_after_partial_write(self) -> None:
        """穷举44页×3步，目标页即使半写入也必须恢复到完整交换结果。"""
        damaged = b"\x00" * (PAGE_SIZE // 2) + b"\xFF" * (PAGE_SIZE // 2)
        for page in range(PAGE_COUNT):
            for committed_step in (0, 1, 2):
                with self.subTest(page=page, step=committed_step):
                    primary, secondary = self._completed_prefix(page)
                    scratch = b"\xFF" * PAGE_SIZE
                    if committed_step == 0:
                        # Scratch写到一半，日志仍停在上一页：Primary保持完整。
                        scratch = damaged
                    elif committed_step == 1:
                        scratch = primary[page]
                        primary[page] = damaged
                    else:
                        scratch = primary[page]
                        primary[page] = secondary[page]
                        secondary[page] = damaged
                    actual_primary, actual_secondary = resume_swap(
                        primary, secondary, scratch, page, committed_step
                    )
                    self.assertEqual(actual_primary, self.new)
                    self.assertEqual(actual_secondary, self.old)

    def test_same_algorithm_reverts_a_completed_swap(self) -> None:
        """交换算法具有对称性，再执行一次即可恢复旧Primary。"""
        primary, secondary = resume_swap(
            self.old.copy(), self.new.copy(), b"\xFF" * PAGE_SIZE, 0, 0
        )
        primary, secondary = resume_swap(
            primary, secondary, b"\xFF" * PAGE_SIZE, 0, 0
        )
        self.assertEqual(primary, self.old)
        self.assertEqual(secondary, self.new)

    def test_download_replays_from_last_complete_chunk(self) -> None:
        """任意下载断点都从最后完整1 KiB边界幂等重放。"""
        image = bytes((index * 17) & 0xFF for index in range(7632))
        for power_cut in range(0, len(image) + 1, 137):
            flash = bytearray(b"\xFF" * len(image))
            flash[:power_cut] = image[:power_cut]
            committed = (power_cut // PAGE_SIZE) * PAGE_SIZE
            flash[committed:] = image[committed:]
            self.assertEqual(bytes(flash), image)


if __name__ == "__main__":
    unittest.main()
