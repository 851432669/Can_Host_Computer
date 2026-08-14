"""网页管理员注册与密码重置审批表。"""

from alembic import op
import sqlalchemy as sa


revision = "0007_web_admin_workflows"
down_revision = "0006_roles_soft_delete"
branch_labels = None
depends_on = None


def _common_columns():
    return (
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("claim_token_digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.BigInteger()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("rejection_reason", sa.Text()),
    )


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "web_admin_registration_applications" not in tables:
        op.create_table(
            "web_admin_registration_applications", *_common_columns(),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
            sa.UniqueConstraint("public_id"), sa.UniqueConstraint("user_id"),
        )
        op.create_index("ix_web_admin_registration_public_id", "web_admin_registration_applications", ["public_id"], unique=True)
        op.create_index("ix_web_admin_registration_status", "web_admin_registration_applications", ["status"])
    if "web_admin_password_reset_applications" not in tables:
        op.create_table(
            "web_admin_password_reset_applications", *_common_columns(),
            sa.Column("completed_at", sa.DateTime(timezone=True)),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
            sa.UniqueConstraint("public_id"),
        )
        op.create_index("ix_web_admin_reset_public_id", "web_admin_password_reset_applications", ["public_id"], unique=True)
        op.create_index("ix_web_admin_reset_user_id", "web_admin_password_reset_applications", ["user_id"])
        op.create_index("ix_web_admin_reset_status", "web_admin_password_reset_applications", ["status"])


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "web_admin_password_reset_applications" in tables:
        op.drop_table("web_admin_password_reset_applications")
    if "web_admin_registration_applications" in tables:
        op.drop_table("web_admin_registration_applications")
