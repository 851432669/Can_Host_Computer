"""对比两版非服务器逻辑，防止后续修改再次遗漏 Local 同步。"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path


LOCAL_ROOT = Path(__file__).resolve().parents[1]
CLOUD_ROOT = LOCAL_ROOT.parents[1] / "Cloud" / "CanPython_Cloud"


class _WithoutDocstrings(ast.NodeTransformer):
    """忽略说明文字差异，只对比实际执行的 Python 代码。"""

    def generic_visit(self, node):
        node = super().generic_visit(node)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if (isinstance(first, ast.Expr) and
                    isinstance(first.value, ast.Constant) and
                    isinstance(first.value.value, str)):
                node.body = node.body[1:]
        return node


def _tree(path: Path) -> ast.Module:
    """解析源码而不导入 Cloud，因此检查不需要任何服务器或云端依赖。"""
    return _WithoutDocstrings().visit(ast.parse(path.read_text(encoding="utf-8-sig")))


class NonserverAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        """独立分发 Local 源码时允许缺少 Cloud 目录。"""
        if not CLOUD_ROOT.is_dir():
            raise unittest.SkipTest("当前源码包不包含 Cloud 对照目录")

    def test_upgrade_modules_have_identical_executable_code(self) -> None:
        """协议、安全封装、硬件收发和工作线程必须使用相同的执行逻辑。"""
        for relative in (
            "app/domain/protocol.py", "app/domain/version.py",
            "app/presentation/can_failures.py",
            "app/presentation/device_status.py", "app/gui/upgrade_progress.py",
            "app/simulation/context.py", "app/simulation/store.py",
            "app/simulation/image.py", "app/simulation/device.py",
            "app/simulation/bus.py", "app/simulation/samples.py",
            "app/canbus/hardware.py", "app/canbus/transport.py",
            "app/canbus/zlg_zcan.py", "app/canbus/zlg_controlcan.py",
            "app/firmware_tools/codec.py", "app/services/bootloader.py",
            "app/security/__init__.py", "app/security/firmware_keys.py",
            "app/security/operation_policy.py",
            "app/security/authorization_time.py",
            "app/security/component_selfcheck.py",
            "app/gui/workers.py", "app/gui/config.py",
            "app/gui/pages/flash_page.py", "app/gui/pages/connection_page.py",
            "app/gui/widgets/usage_history.py", "app/gui/widgets/date_range_selector.py",
            "app/devices/targets.py", "app/gui/device_controller.py",
            "app/presentation/device_info.py",
            "app/gui/widgets/device_status_card.py", "app/gui/widgets/status_text.py",
            "app/preferences/login_store.py", "app/preferences/paths.py",
            "app/preferences/windows_secret.py", "app/gui/login_memory.py",
            "app/storage/device_names.py", "app/storage/computer_audit.py",
            "app/security/computer_identity.py",
            "app/domain/flash_identity.py", "app/services/flash_preflight.py",
            "app/storage/flash_snapshot.py", "app/gui/flash_audit_controller.py",
            "app/storage/account_scope.py", "app/storage/account_lock.py",
            "app/storage/audit_recovery.py",
            "app/storage/secure_db.py", "app/storage/scoped_audit.py",
            "app/storage/trace_schema.py", "app/storage/trace_codec.py",
            "app/storage/trace_recorder.py", "app/storage/trace_reader.py",
            "app/storage/trace_export.py", "app/storage/trace_policy.py",
            "app/storage/connection_trace.py", "app/gui/trace_dialog.py",
            "app/gui/trace_frames_dialog.py",
            "app/software_version.py", "app/release_notes.py",
            "app/gui/window_shell.py", "app/gui/theme.py", "app/gui/theme_icons.py",
            "app/gui/release_notes_dialog.py", "app/gui/widgets/workspace_header.py",
            "app/gui/widgets/flat_combo_box.py",
            "app/gui/login_layout.py", "app/gui/login_style.py", "app/gui/widgets/login_logo.py",
            "app/gui/widgets/remember_password_checkbox.py",
            "app/gui/widgets/login_window_button.py",
            "app/gui/native_window_style.py", "app/gui/window_transition.py",
            "app/gui/authorization_exit.py",
            "app/gui/popover_card.py", "app/gui/popovers.py",
        ):
            with self.subTest(module=relative):
                self.assertEqual(ast.dump(_tree(LOCAL_ROOT / relative)),
                                 ast.dump(_tree(CLOUD_ROOT / relative)))

    def test_can_controller_methods_match_cloud(self) -> None:
        """主窗口只同步 CAN 控制行为，不同步云端会话、心跳或上传代码。"""
        def methods(root):
            tree = _tree(root / "app/gui/main_window.py")
            window = next(node for node in tree.body
                          if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
            return {node.name: ast.dump(node) for node in window.body
                    if isinstance(node, ast.FunctionDef)}

        local, cloud = methods(LOCAL_ROOT), methods(CLOUD_ROOT)
        for name in (
            "_start", "_operation_text", "_set_connection_selectors_enabled",
            "_set_mode_hint", "_clear_boot_countdown", "_update_boot_countdown",
            "_run_pending_operation", "connect_can", "_disconnect_can_state",
            "update_progress", "probe_status", "start_operation", "_set_busy",
            "operation_finished", "operation_failed", "logout", "_perform_logout",
            "_operation_thread_finished", "_restore_last_selections", "_save_last_selections",
        ):
            with self.subTest(method=name):
                self.assertEqual(local[name], cloud[name])

    def test_local_gui_does_not_import_cloud_features(self) -> None:
        """Local 的主入口不允许偷偷加载服务器授权、心跳或补传组件。"""
        tree = _tree(LOCAL_ROOT / "app/gui/main_window.py")
        imports = [node.module or "" for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom)]
        self.assertFalse(any(name.startswith(("cloud_auth", "sync", "network"))
                             for name in imports))


if __name__ == "__main__":
    unittest.main()
