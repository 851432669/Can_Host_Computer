"""消息气泡真实Qt交互：不阻塞通知，危险确认始终默认取消。"""
import unittest
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget
from app.gui.popover_card import PopoverCard
from app.gui.popovers import PopoverMessageBox as Message


class PopoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """复用应用，不读取真实账号或设备。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.parent = QWidget()
        self.parent.resize(440, 320)
        self.parent.show()

    def tearDown(self):
        self.parent.close()
        self.parent.deleteLater()
        self.app.processEvents()

    def test_login_failure_is_nonblocking_plain_text_bubble(self):
        """HTML样式的异常内容按字面显示，后续通知替换同一个窗口的旧气泡。"""
        self.assertEqual(Message.warning(self.parent, "登录失败", "<b>账号或密码错误</b>"), Message.StandardButton.Ok)
        first = self.parent._notice_popover
        self.assertTrue(first.isVisible())
        self.assertEqual(first.windowType(), Qt.WindowType.Popup)
        self.assertTrue(first.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertFalse(first.isModal())
        self.assertEqual(first.message.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(first.message.text(), "<b>账号或密码错误</b>")
        Message.information(self.parent, "完成", "已生成申请")
        self.assertFalse(first.isVisible())
        self.assertTrue(self.parent._notice_popover.isVisible())

    def test_confirmation_escape_close_and_enter_cancel(self):
        """确认执行CAN操作/导出明文前，关闭和默认键均不得成为Yes。"""
        for action in (lambda c: c.reject(), lambda c: QTest.keyClick(c, Qt.Key.Key_Escape),
                       lambda c: QTest.keyClick(c, Qt.Key.Key_Return)):
            with self.subTest(action=action):
                QTimer.singleShot(0, lambda callback=action: callback(self.parent.findChildren(PopoverCard)[-1]))
                self.assertEqual(Message.question(self.parent, "确认", "是否执行？"), Message.StandardButton.No)

    def test_confirmation_explicit_click_is_required(self):
        """只有点击确认按钮才允许业务继续。"""
        def confirm():
            card = self.parent.findChildren(PopoverCard)[-1]
            next(b for b in card.findChildren(QPushButton) if b.text() == "确认").click()
        QTimer.singleShot(0, confirm)
        self.assertEqual(Message.question(self.parent, "确认", "是否执行？"), Message.StandardButton.Yes)

    def test_notices_center_on_owner_regardless_of_focus_or_trigger(self):
        """回归登录失败/导入完成的位置：焦点放上下两端也保持主窗口中心。"""
        field = QLineEdit(self.parent)
        field.show()
        for position in ((10, 10), (310, 270)):
            field.move(*position)
            field.setFocus()
            Message.information(field, "账号授权已安装", "请使用账号密码登录。")
            self.app.processEvents()
            card = self.parent._notice_popover
            delta = card.frameGeometry().center() - self.parent.frameGeometry().center()
            self.assertLessEqual(abs(delta.x()), 1)
            self.assertLessEqual(abs(delta.y()), 1)
            self.assertLessEqual(card.width(), self.parent.width() * 0.8)

    def test_confirmation_is_centered_before_explicit_choice(self):
        """确认框也采用相同中心，关闭仍保持默认取消。"""
        offsets = []
        def inspect():
            card = self.parent.findChildren(PopoverCard)[-1]
            offsets.append(card.frameGeometry().center() - self.parent.frameGeometry().center())
            card.reject()
        QTimer.singleShot(0, inspect)
        self.assertEqual(Message.question(self.parent, "确认", "是否执行？"), Message.StandardButton.No)
        self.assertLessEqual(abs(offsets[0].x()), 1)
        self.assertLessEqual(abs(offsets[0].y()), 1)
