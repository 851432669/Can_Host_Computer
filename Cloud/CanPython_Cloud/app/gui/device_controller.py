"""设备选择与卡片控制；复用主窗口现有轮询，绝不额外占用CAN句柄。"""
from app.gui.popovers import PopoverMessageBox as QMessageBox
from ..devices.targets import AUTO_TARGET, assess_device, supported_target


class DeviceController:
    """MainWindow混入接口；只协调设备快照、选择记忆和写操作兼容提示。"""

    def _initialize_device_ui(self) -> None:
        """页面组装后调用；两个状态卡共享同一份查询结果，不混入账号授权逻辑。"""
        self.target_device = self.connection_page.target_device
        self._device_snapshot = {}
        self._device_blocked = False
        self.target_device.currentIndexChanged.connect(self._update_device_hint)
        self._update_device_hint()

    def _restore_device_target(self) -> None:
        """设置恢复调用；旧配置或未适配项一律回到自动识别，不能启用C542。"""
        key = str(self._settings.value("can/target", AUTO_TARGET))
        index = self.target_device.findData(key if supported_target(key) else AUTO_TARGET)
        self.target_device.setCurrentIndex(max(0, index))

    def _remember_device_target(self) -> None:
        """设置保存调用；只记配置键，不保存或猜测硬件实际型号。"""
        self._settings.setValue("can/target", self.target_device.currentData() or AUTO_TARGET)

    def _refresh_device_identity(self, mode: str, info: dict) -> None:
        """连接/轮询完成调用；未识别或查询失败时清旧快照，避免沿用上一次设备UID。"""
        recognized = str(mode).startswith(("App 模式", "Boot 模式"))
        self._device_snapshot = dict(info) if recognized else {}
        selected = self.target_device.currentData() or AUTO_TARGET
        simulated = self.interface.currentText() == "Virtual CAN"
        for page in (self.connection_page, self.flash_page):
            page.device_card.show_device_info(self._device_snapshot, selected, simulated)
        self._update_device_hint()
        self._apply_device_guard()

    def _clear_device_identity(self) -> None:
        """断开调用；清除卡片、旧UID及型号判断，不删除历史记录。"""
        self._device_snapshot = {}
        for page in (self.connection_page, self.flash_page):
            page.device_card.mode_status.setText("当前模式/App：未知")
            page.device_card.show_device_info({})
        self._update_device_hint()
        self._apply_device_guard()

    def _device_guard_reason(self) -> str:
        """写操作入口调用；手动选择不能覆盖设备实际返回的型号、容量或协议。"""
        return assess_device(
            self._device_snapshot, self.target_device.currentData() or AUTO_TARGET
        ).reason

    def _allow_device_operation(self, operation: str) -> bool:
        """用户命令入口调用；不匹配时禁止写操作，但仍允许读取与断开CAN。"""
        reason = self._device_guard_reason()
        if reason and operation in ("flash", "jump", "reset", "rollback", "diagnostics_test"):
            QMessageBox.warning(self, "设备不匹配", reason)
            return False
        return True

    def _apply_device_guard(self) -> None:
        """忙状态或查询更新后调用；不匹配时禁用，换回兼容设备后恢复且不打断烧录。"""
        reason = self._device_guard_reason()
        if reason or self._device_blocked:
            enabled = not reason and not (self._operation_running and self._operation_name == "flash")
            for button in (self.flash_button, self.jump_button,
                           self.reset_button, self.rollback_button):
                button.setEnabled(enabled)
        self._device_blocked = bool(reason)

    def _update_device_hint(self) -> None:
        """卡片刷新或断开时调用；正常配置放在详情中，仅在明确不匹配时展示警告。"""
        result = assess_device(
            self._device_snapshot, self.target_device.currentData() or AUTO_TARGET)
        self.flash_page.compatibility_status.setText(result.reason)
        self.flash_page.compatibility_status.setVisible(bool(result.reason))

