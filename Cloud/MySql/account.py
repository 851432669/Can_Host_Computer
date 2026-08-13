"""用于初始化和维护本地测试服务器的管理命令行工具。

负责创建数据表和初始数据、管理首个管理员并登记 App 版本码。原始密码和生成的
服务器密钥不会以明文直接保存。
"""

from __future__ import annotations

import argparse
import base64
import getpass
import secrets

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import (
    FirmwareVersion, LoginSession, Organization, Product, Role, User, UserRole,
    utcnow,
)
from app.security import hash_password


DEFAULT_ROLES = {
    "SYSTEM_ADMIN": {"*": True},
    "FIRMWARE_ADMIN": {
        "firmware.upload": True,
        "firmware.approve": True,
        "firmware.revoke": True,
        "audit.read": True,
    },
    "OPERATOR": {
        "machine.register": True,
        "upgrade.authorize": True,
        "upgrade.execute": True,
    },
    "AUDITOR": {"audit.read": True},
}


def initialize(organization_name: str) -> None:
    # 导入上方模型后，所有数据表都会登记到 Base metadata 中。
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as db:
        organization = db.scalar(select(Organization).where(
            Organization.name == organization_name
        ))
        if organization is None:
            organization = Organization(name=organization_name)
            db.add(organization)
        for code, permissions in DEFAULT_ROLES.items():
            role = db.scalar(select(Role).where(Role.code == code))
            if role is None:
                db.add(Role(code=code, name=code.replace("_", " ").title(),
                            permissions=permissions))
        product = db.scalar(select(Product).where(
            Product.product_code == "STM32F103CB_CAN"
        ))
        if product is None:
            db.add(Product(
                product_code="STM32F103CB_CAN",
                product_name="STM32F103CB CAN A/B Device",
                hardware_family="STM32F103CBT6",
                flash_layout_version="AB_44K_V1",
            ))
    print("Database tables and default records initialized.")


def create_admin(organization_name: str, username: str, password: str,
                 display_name: str, email: str | None) -> None:
    with SessionLocal.begin() as db:
        if db.scalar(select(User).where(User.username == username)):
            raise SystemExit(f"User already exists: {username}")
        organization = db.scalar(select(Organization).where(
            Organization.name == organization_name
        ))
        role = db.scalar(select(Role).where(Role.code == "SYSTEM_ADMIN"))
        if organization is None or role is None:
            raise SystemExit("Run `python account.py init` first")
        user = User(
            organization_id=organization.id,
            username=username,
            email=email,
            password_hash=hash_password(password),
            display_name=display_name,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))
    print(f"Administrator created: {username}")


def show_secrets() -> None:
    print("JWT_SECRET=" + secrets.token_urlsafe(48))
    print("SERVER_KEK=" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii"))


def reset_password(username: str, password: str) -> None:
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            raise SystemExit(f"User does not exist: {username}")
        user.password_hash = hash_password(password)
        user.failed_login_count = 0
        user.locked_until = None
        for session in db.scalars(select(LoginSession).where(
            LoginSession.user_id == user.id,
            LoginSession.revoked_at.is_(None),
        )):
            session.revoked_at = utcnow()
    print(f"Password changed and existing sessions revoked: {username}")


def create_firmware_version(product_code: str, username: str,
                            version_name: str, version_code: int) -> None:
    with SessionLocal.begin() as db:
        product = db.scalar(select(Product).where(Product.product_code == product_code))
        user = db.scalar(select(User).where(User.username == username))
        if product is None:
            raise SystemExit(f"Product does not exist: {product_code}")
        if user is None:
            raise SystemExit(f"User does not exist: {username}")
        existing = db.scalar(select(FirmwareVersion).where(
            FirmwareVersion.product_id == product.id,
            FirmwareVersion.version_code == version_code,
        ))
        if existing is not None:
            print(f"Firmware version already exists: {existing.version_name} ({version_code})")
            return
        db.add(FirmwareVersion(
            product_id=product.id, version_name=version_name,
            version_code=version_code, release_channel="STABLE",
            release_notes="Registered from embedded App version descriptor",
            created_by=user.id,
        ))
    print(f"Firmware version created: {version_name} ({version_code})")


def set_user_email(username: str, email: str) -> None:
    normalized = email.strip().lower()
    if "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
        raise SystemExit("Email address is invalid")
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            raise SystemExit(f"User does not exist: {username}")
        owner = db.scalar(select(User).where(User.email == normalized, User.id != user.id))
        if owner is not None:
            raise SystemExit("Email is already used by another account")
        user.email = normalized
    print(f"Email updated for account: {username}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CAN upgrade server account/database tool")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create tables and seed roles/product")
    init.add_argument("--organization", default="Local Development")
    admin = commands.add_parser("create-admin", help="create the first administrator")
    admin.add_argument("username")
    admin.add_argument("--organization", default="Local Development")
    admin.add_argument("--display-name", default="Local Administrator")
    admin.add_argument("--email")
    admin.add_argument("--password", help="omit to enter it securely at the prompt")
    reset = commands.add_parser("reset-password", help="change a password and revoke sessions")
    reset.add_argument("username")
    reset.add_argument("--password", help="omit to enter it securely at the prompt")
    commands.add_parser("generate-secrets", help="print random .env secrets")
    firmware = commands.add_parser(
        "create-firmware", help="register an App software version"
    )
    firmware.add_argument("version_name")
    firmware.add_argument("version_code", type=int)
    firmware.add_argument("--product-code", default="STM32F103CB_CAN")
    firmware.add_argument("--username", default="admin")
    email = commands.add_parser(
        "set-email", help="set the verified recovery email for an existing account"
    )
    email.add_argument("username")
    email.add_argument("email")
    args = parser.parse_args()
    if args.command == "init":
        initialize(args.organization)
    elif args.command == "create-admin":
        password = args.password or getpass.getpass("Administrator password: ")
        create_admin(args.organization, args.username, password,
                     args.display_name, args.email)
    elif args.command == "reset-password":
        password = args.password or getpass.getpass("New password: ")
        reset_password(args.username, password)
    elif args.command == "create-firmware":
        create_firmware_version(args.product_code, args.username,
                                args.version_name, args.version_code)
    elif args.command == "set-email":
        set_user_email(args.username, args.email)
    else:
        show_secrets()


if __name__ == "__main__":
    main()
