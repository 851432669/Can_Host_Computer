"""正式发布不能绕过 PR；模拟Git状态，不切换真实分支或创建标签。"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import release_gate as gate


class ReleaseGateTests(unittest.TestCase):
    def check(self, branch=b"master\n", status=b"", changed=None, expected=None):
        """仅注入只读 Git 查询结果，覆盖正常主线及全部拒绝分支。"""
        with patch.object(gate, "git", side_effect=[branch, status]), patch.object(
                gate, "changed_sources", return_value=changed or []), patch.object(
                gate, "commit_id", return_value="sha"):
            return gate.require_release_source(expected)

    def test_clean_master_only(self):
        """dev、功能分支及 detached 均不能通过正式发布入口。"""
        self.assertEqual(self.check(expected="sha"), "sha")
        for branch in (b"dev\n", b"codex/feat/review/test\n", b""):
            with self.subTest(branch=branch), self.assertRaisesRegex(ValueError, "master"):
                self.check(branch=branch)

    def test_tracked_staged_untracked_sources_and_head_drift_are_rejected(self):
        """其他已暂存文件也不能被隐式提交；源码/HEAD变化不允许打标签。"""
        for status, changes in ((b" M file.py\n", []), (b"A  manual.docx\n", []),
                                (b"", ["Local/CanPython_Local/app/new.py"])):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "干净主线"):
                self.check(status=status, changed=changes)
        with self.assertRaisesRegex(ValueError, "源码提交发生变化"):
            self.check(expected="different-sha")
