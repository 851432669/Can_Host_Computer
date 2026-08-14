"""生成仅用于本机 Docker 环境的随机配置文件。"""

from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".env"


def main() -> None:
    if TARGET.exists():
        raise SystemExit(f"{TARGET} 已存在，为避免覆盖密钥已停止")
    values = {
        "MYSQL_DATABASE": "can_cloud",
        "MYSQL_USER": "can_user",
        "MYSQL_PASSWORD": secrets.token_urlsafe(24),
        "MYSQL_ROOT_PASSWORD": secrets.token_urlsafe(32),
        "JWT_SECRET": secrets.token_urlsafe(48),
        "BOOTSTRAP_ADMIN_USERNAME": "admin",
        "BOOTSTRAP_ADMIN_PASSWORD": secrets.token_urlsafe(16),
        "BOOTSTRAP_ADMIN_DISPLAY_NAME": "系统管理员",
        "PUBLIC_HOST": "cantestwisdom.abrdns.com",
    }
    TARGET.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    print(f"已生成：{TARGET}")
    print("请立即安全记录 BOOTSTRAP_ADMIN_PASSWORD，且不要提交 .env。")


if __name__ == "__main__":
    main()
