"""容器内运维命令，敏感密码通过交互读取，不进入命令历史。"""

from __future__ import annotations

import argparse
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password, normalize_username
from app.db.models.user import User
from app.db.models.organization import Organization
from app.db.session import get_session_factory
from app.services.roles import WEB_ADMIN


def _find_user(db, username: str) -> User:
    """查询并返回find user相关数据或处理结果。"""
    user = db.scalar(
        select(User).where(User.username_normalized == normalize_username(username))
    )
    if not user:
        raise SystemExit(f"账号不存在：{username}")
    return user


def set_password(username: str) -> None:
    """两次交互输入一致后更新密码摘要，终端不显示密码。"""
    password = getpass("请输入新密码：")
    confirmation = getpass("请再次输入新密码：")
    if not password:
        raise SystemExit("密码不能为空")
    if password != confirmation:
        raise SystemExit("两次输入的密码不一致")
    with get_session_factory()() as db:
        user = _find_user(db, username)
        user.password_hash = hash_password(password)
        db.commit()
        print(f"账号 {user.username} 的密码已更新，已有刷新会话暂未撤销。")


def rename_user(old_username: str, new_username: str) -> None:
    """账号显示值和用于唯一索引的规范化值必须在同一事务更新。"""
    normalized = normalize_username(new_username)
    if not normalized:
        raise SystemExit("新账号不能为空")
    with get_session_factory()() as db:
        user = _find_user(db, old_username)
        user.username = new_username.strip()
        user.username_normalized = normalized
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise SystemExit("新账号已存在") from exc
        print(f"账号已从 {old_username} 修改为 {user.username}。")


def create_admin(username: str) -> None:
    """交互式创建额外管理员，适合双人审批或验收，不覆盖现有管理员。"""
    password = getpass("请输入新管理员密码：")
    confirmation = getpass("请再次输入新管理员密码：")
    if not password or password != confirmation:
        raise SystemExit("密码为空或两次输入不一致")
    with get_session_factory()() as db:
        if db.scalar(select(User).where(User.username_normalized == normalize_username(username))):
            raise SystemExit("账号已存在")
        organization = db.scalar(select(Organization).where(Organization.name == "Default"))
        db.add(User(
            organization_id=organization.id, username=username,
            username_normalized=normalize_username(username), display_name="系统管理员",
            password_hash=hash_password(password), role=WEB_ADMIN, status="ACTIVE",
        ))
        db.commit()
        print(f"管理员 {username} 已创建。")


def set_status(username: str, status: str) -> None:
    """启用或停用运维账号，供临时验收账号完成后立即关闭。"""
    normalized_status = status.strip().upper()
    if normalized_status not in {"ACTIVE", "DISABLED"}:
        raise SystemExit("状态只允许 ACTIVE 或 DISABLED")
    with get_session_factory()() as db:
        user = _find_user(db, username)
        user.status = normalized_status
        db.commit()
        print(f"账号 {user.username} 状态已改为 {normalized_status}。")


def build_parser() -> argparse.ArgumentParser:
    """构建服务器管理命令的参数解析器。"""
    parser = argparse.ArgumentParser(description="CAN Cloud 服务器运维命令")
    commands = parser.add_subparsers(dest="command", required=True)
    password_parser = commands.add_parser("set-password", help="交互式修改账号密码")
    password_parser.add_argument("username")
    rename_parser = commands.add_parser("rename-user", help="修改账号名称")
    rename_parser.add_argument("old_username")
    rename_parser.add_argument("new_username")
    create_parser = commands.add_parser("create-admin", help="交互式创建管理员")
    create_parser.add_argument("username")
    status_parser = commands.add_parser("set-status", help="启用或停用账号")
    status_parser.add_argument("username")
    status_parser.add_argument("status", choices=("ACTIVE", "DISABLED"))
    return parser


def main() -> None:
    """解析启动参数并执行程序主入口。"""
    args = build_parser().parse_args()
    if args.command == "set-password":
        set_password(args.username)
    elif args.command == "rename-user":
        rename_user(args.old_username, args.new_username)
    elif args.command == "create-admin":
        create_admin(args.username)
    elif args.command == "set-status":
        set_status(args.username, args.status)


if __name__ == "__main__":
    main()
