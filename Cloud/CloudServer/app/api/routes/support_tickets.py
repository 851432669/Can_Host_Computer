"""上位机工单与网页管理员回复接口。"""

from fastapi import APIRouter, Query, status

from app.api.dependencies import AdminUser, CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.support_tickets import (
    TicketCreate, TicketReplyCreate, TicketView, UnreadCount,
)
from app.services.support_tickets import SupportTicketService


router = APIRouter(tags=["问题工单"])


@router.post("/tickets", response_model=TicketView, status_code=status.HTTP_201_CREATED)
def create_ticket(payload: TicketCreate, user: CurrentUser, db: DbSession):
    """创建一条用户问题反馈工单。"""
    return SupportTicketService(db).create(payload, user)


@router.get("/tickets", response_model=Page[TicketView])
def my_tickets(user: CurrentUser, db: DbSession, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """处理my tickets对应的业务流程。"""
    return SupportTicketService(db).list_for_user(user, page, page_size)


@router.get("/tickets/unread-count", response_model=UnreadCount)
def unread_count(user: CurrentUser, db: DbSession):
    """统计当前用户尚未阅读的工单回复数量。"""
    return UnreadCount(count=SupportTicketService(db).unread_count(user))


@router.get("/tickets/{public_id}", response_model=TicketView)
def ticket_detail(public_id: str, user: CurrentUser, db: DbSession):
    """处理ticket detail对应的业务流程。"""
    return SupportTicketService(db).detail_for_user(public_id, user)


@router.get("/admin/tickets", response_model=Page[TicketView])
def admin_tickets(admin: AdminUser, db: DbSession, username: str | None = Query(None, max_length=80), ticket_status: str | None = Query(None, alias="status", pattern=r"^(OPEN|ANSWERED|CLOSED)$"), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """处理admin tickets对应的业务流程。"""
    return SupportTicketService(db).list_for_admin(username, ticket_status, page, page_size)


@router.get("/admin/tickets/{public_id}", response_model=TicketView)
def admin_ticket_detail(public_id: str, admin: AdminUser, db: DbSession):
    """处理admin ticket detail对应的业务流程。"""
    return SupportTicketService(db).admin_detail(public_id)


@router.post("/admin/tickets/{public_id}/replies", response_model=TicketView)
def reply_ticket(public_id: str, payload: TicketReplyCreate, admin: AdminUser, db: DbSession):
    """保存管理员对工单的回复。"""
    return SupportTicketService(db).reply(public_id, payload, admin)
