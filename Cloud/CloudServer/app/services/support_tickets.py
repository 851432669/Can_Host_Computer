"""问题工单业务规则：归属校验、回复和未读状态集中在此。"""

from sqlalchemy import func, select

from app.core.time import ensure_utc, utc_now
from app.db.models.support_ticket import SupportTicket, SupportTicketReply
from app.db.models.user import User
from app.schemas.common import Page
from app.schemas.support_tickets import TicketReplyView, TicketView
from app.services.errors import BusinessError
from app.services.roles import is_web_admin


class SupportTicketService:
    """集中实现 SupportTicket 相关业务规则与流程。"""
    def __init__(self, db):
        """初始化 SupportTicketService，保存依赖并建立默认状态。"""
        self.db = db

    def _ticket(self, public_id: str) -> SupportTicket:
        """执行ticket内部辅助逻辑。"""
        item = self.db.scalar(select(SupportTicket).where(SupportTicket.public_id == public_id))
        if not item:
            raise BusinessError("工单不存在", code="TICKET_NOT_FOUND", status_code=404)
        return item

    def _has_unread_admin_reply(self, ticket: SupportTicket) -> bool:
        """执行has unread admin reply内部辅助逻辑。"""
        statement = select(func.count(SupportTicketReply.id)).where(
            SupportTicketReply.ticket_id == ticket.id,
            SupportTicketReply.is_admin.is_(True),
        )
        if ticket.user_read_at:
            statement = statement.where(
                SupportTicketReply.created_at > ensure_utc(ticket.user_read_at)
            )
        return int(self.db.scalar(statement) or 0) > 0

    def _view(self, ticket: SupportTicket, include_replies: bool = False) -> TicketView:
        """执行view内部辅助逻辑。"""
        owner = self.db.get(User, ticket.user_id)
        replies = []
        if include_replies:
            rows = self.db.scalars(select(SupportTicketReply).where(
                SupportTicketReply.ticket_id == ticket.id
            ).order_by(SupportTicketReply.id.asc()))
            for row in rows:
                author = self.db.get(User, row.author_user_id)
                replies.append(TicketReplyView(
                    public_id=row.public_id,
                    author_username=author.username if author else "未知账号",
                    is_admin=row.is_admin, message=row.message,
                    created_at=row.created_at,
                ))
        return TicketView(
            public_id=ticket.public_id,
            username=owner.username if owner else "未知账号",
            subject=ticket.subject, category=ticket.category,
            priority=ticket.priority, description=ticket.description,
            status=ticket.status, unread=self._has_unread_admin_reply(ticket),
            created_at=ticket.created_at, updated_at=ticket.updated_at,
            replies=replies,
        )

    def create(self, payload, user: User) -> TicketView:
        """创建或保存create相关数据或处理结果。"""
        ticket = SupportTicket(
            user_id=user.id, subject=payload.subject.strip(),
            category=payload.category, priority=payload.priority,
            description=payload.description.strip(), status="OPEN",
            user_read_at=utc_now(),
        )
        self.db.add(ticket)
        self.db.commit()
        self.db.refresh(ticket)
        return self._view(ticket)

    def list_for_user(self, user: User, page: int, page_size: int):
        """查询并返回list for user相关数据或处理结果。"""
        base = select(SupportTicket).where(SupportTicket.user_id == user.id)
        total = int(self.db.scalar(select(func.count(SupportTicket.id)).where(
            SupportTicket.user_id == user.id
        )) or 0)
        items = self.db.scalars(base.order_by(SupportTicket.updated_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size))
        return Page[TicketView](
            items=[self._view(item) for item in items], total=total,
            page=page, page_size=page_size,
        )

    def detail_for_user(self, public_id: str, user: User) -> TicketView:
        """查询并返回detail for user相关数据或处理结果。"""
        ticket = self._ticket(public_id)
        if ticket.user_id != user.id:
            raise BusinessError("无权查看该工单", code="TICKET_FORBIDDEN", status_code=403)
        ticket.user_read_at = utc_now()
        self.db.commit()
        return self._view(ticket, include_replies=True)

    def unread_count(self, user: User) -> int:
        """统计当前用户尚未阅读的工单回复数量。"""
        tickets = self.db.scalars(select(SupportTicket).where(
            SupportTicket.user_id == user.id
        ))
        return sum(1 for ticket in tickets if self._has_unread_admin_reply(ticket))

    def list_for_admin(self, username: str | None, status: str | None, page: int, page_size: int):
        """查询并返回list for admin相关数据或处理结果。"""
        filters = []
        statement = select(SupportTicket).join(User, User.id == SupportTicket.user_id)
        count_statement = select(func.count(SupportTicket.id)).join(
            User, User.id == SupportTicket.user_id
        )
        if username:
            filters.append(User.username_normalized.contains(username.strip().casefold()))
        if status:
            filters.append(SupportTicket.status == status)
        statement = statement.where(*filters)
        count_statement = count_statement.where(*filters)
        items = self.db.scalars(statement.order_by(SupportTicket.updated_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size))
        return Page[TicketView](
            items=[self._view(item) for item in items],
            total=int(self.db.scalar(count_statement) or 0), page=page, page_size=page_size,
        )

    def admin_detail(self, public_id: str) -> TicketView:
        """处理admin detail对应的业务流程。"""
        return self._view(self._ticket(public_id), include_replies=True)

    def reply(self, public_id: str, payload, admin: User) -> TicketView:
        """处理reply对应的业务流程。"""
        if not is_web_admin(admin.role):
            raise BusinessError("需要网页管理员权限", code="ADMIN_REQUIRED", status_code=403)
        ticket = self._ticket(public_id)
        self.db.add(SupportTicketReply(
            ticket_id=ticket.id, author_user_id=admin.id,
            is_admin=True, message=payload.message.strip(),
        ))
        ticket.status = "ANSWERED"
        self.db.commit()
        return self._view(ticket, include_replies=True)
