"""集中导出模型，供 Alembic 自动发现元数据。"""

from app.db.models.audit import AuditEvent
from app.db.models.authorization import Authorization, AuthorizationRequest, SigningKey
from app.db.models.flash_record import FlashRecord
from app.db.models.license import OfflineLicense, RegistrationApplication
from app.db.models.support_ticket import SupportTicket, SupportTicketReply
from app.db.models.organization import Organization
from app.db.models.password_reset import PasswordResetApplication
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.db.models.web_admin_application import (
    WebAdminPasswordResetApplication, WebAdminRegistrationApplication,
)

__all__ = [
    "AuditEvent", "Authorization", "AuthorizationRequest", "SigningKey",
    "FlashRecord", "LoginSession", "OfflineLicense", "RegistrationApplication",
    "Organization", "PasswordResetApplication", "User",
    "WebAdminPasswordResetApplication", "WebAdminRegistrationApplication",
]
