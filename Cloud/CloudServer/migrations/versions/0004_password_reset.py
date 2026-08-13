"""增加网页审批的机器绑定密码重置申请。"""

from alembic import op
import sqlalchemy as sa

revision = "0004_password_reset"
down_revision = "0003_server_licenses"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "password_reset_applications",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("machine_id", sa.String(80), nullable=False),
        sa.Column("claim_token_digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.BigInteger(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("public_id"),
    )
    op.create_index("ix_password_reset_public_id", "password_reset_applications", ["public_id"])
    op.create_index("ix_password_reset_user_id", "password_reset_applications", ["user_id"])
    op.create_index("ix_password_reset_machine_id", "password_reset_applications", ["machine_id"])
    op.create_index("ix_password_reset_status", "password_reset_applications", ["status"])

def downgrade() -> None:
    op.drop_table("password_reset_applications")
