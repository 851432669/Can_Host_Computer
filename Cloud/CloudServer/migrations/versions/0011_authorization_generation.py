"""为离线许可证增加账号级全局授权代数。"""

from alembic import op
import sqlalchemy as sa


revision = "0011_auth_generation"
down_revision = "0010_support_tickets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """兼容重复执行，为已有账号初始化第0代授权。"""
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("users")}
    if "authorization_generation" not in columns:
        op.add_column(
            "users",
            sa.Column(
                "authorization_generation", sa.Integer(), nullable=False,
                server_default=sa.text("0"),
            ),
        )


def downgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("users")}
    if "authorization_generation" in columns:
        op.drop_column("users", "authorization_generation")
