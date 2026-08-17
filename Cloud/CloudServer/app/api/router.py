"""统一装配各业务路由。新增模块只需在这里注册一次。"""

from fastapi import APIRouter

from app.api.routes import (
    auth, flash_records, password_reset, password_reset_admin,
    registration, registration_admin, support_tickets, system, users,
    web_admin_accounts, web_admin_workflows,
)


api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(registration.router)
api_router.include_router(registration_admin.router)
api_router.include_router(password_reset.router)
api_router.include_router(password_reset_admin.router)
api_router.include_router(users.router)
api_router.include_router(flash_records.router)
api_router.include_router(web_admin_workflows.router)
api_router.include_router(support_tickets.router)
api_router.include_router(web_admin_accounts.router)
