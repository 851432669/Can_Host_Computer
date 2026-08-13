"""登录会话增加最后心跳时间。"""

from alembic import op
import sqlalchemy as sa

revision = "0005_session_presence"
down_revision = "0004_password_reset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # MySQL 的DDL会立即提交。若容器在“加列”后中断，重启迁移时必须可恢复，
    # 否则会因重复字段而一直无法启动。
    columns = {
        item["name"] for item in sa.inspect(op.get_bind()).get_columns("login_sessions")
    }
    if "last_seen_at" not in columns:
        op.add_column(
            "login_sessions",
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        )
    op.execute("UPDATE login_sessions SET last_seen_at=created_at WHERE last_seen_at IS NULL")
    op.alter_column(
        "login_sessions", "last_seen_at",
        existing_type=sa.DateTime(timezone=True), nullable=False,
    )


def downgrade() -> None:
    op.drop_column("login_sessions", "last_seen_at")
