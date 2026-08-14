"""账号授权增加乐观锁修订号。"""

from alembic import op
import sqlalchemy as sa


revision = "0008_account_revision"
down_revision = "0007_web_admin_workflows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # MySQL DDL非事务化，字段存在检查确保容器中途重启后可以继续迁移。
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("users")}
    if "authorization_revision" not in columns:
        op.add_column(
            "users",
            sa.Column(
                "authorization_revision", sa.Integer(), nullable=False,
                server_default=sa.text("0"),
            ),
        )


def downgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("users")}
    if "authorization_revision" in columns:
        op.drop_column("users", "authorization_revision")
