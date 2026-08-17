"""工单创建、管理员回复和用户未读状态测试。"""

import unittest

from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.models.organization import Organization
from app.db.models.user import User
from app.schemas.support_tickets import TicketCreate, TicketReplyCreate
from app.services.support_tickets import SupportTicketService


@compiles(BigInteger, "sqlite")
def _sqlite_big_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


class SupportTicketTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(Organization(id=1, name="Default"))
        self.user = User(
            id=1, organization_id=1, public_id="user", username="operator",
            username_normalized="operator", display_name="操作员",
            password_hash="hash", role="USER", status="ACTIVE",
        )
        self.admin = User(
            id=2, organization_id=1, public_id="admin", username="webadmin",
            username_normalized="webadmin", display_name="网页管理员",
            password_hash="hash", role="WEB_ADMIN", status="ACTIVE",
        )
        self.db.add_all([self.user, self.admin]); self.db.commit()

    def tearDown(self) -> None:
        self.db.close(); self.engine.dispose()

    def test_admin_reply_sets_red_dot_until_user_reads_detail(self) -> None:
        service = SupportTicketService(self.db)
        ticket = service.create(TicketCreate(
            subject="无法烧录固件", category="TECHNICAL", priority="HIGH",
            description="连接设备后烧录命令一直等待应答超时。",
        ), self.user)
        self.assertEqual(service.unread_count(self.user), 0)
        service.reply(ticket.public_id, TicketReplyCreate(message="请检查CAN波特率设置。"), self.admin)
        self.assertEqual(service.unread_count(self.user), 1)
        detail = service.detail_for_user(ticket.public_id, self.user)
        self.assertEqual(detail.replies[0].message, "请检查CAN波特率设置。")
        self.assertEqual(service.unread_count(self.user), 0)

    def test_description_length_is_limited_to_10_to_200(self) -> None:
        with self.assertRaises(ValueError):
            TicketCreate(subject="短问题", category="OTHER", priority="LOW", description="太短")

