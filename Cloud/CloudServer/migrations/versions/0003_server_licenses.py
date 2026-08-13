"""服务器自动签发、机器绑定和一次性领取离线许可证。"""

from alembic import op
import sqlalchemy as sa


revision = "0003_server_licenses"
down_revision = "0002_signed_authorizations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("authorization_starts_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "registration_applications",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("machine_id", sa.String(80), nullable=False),
        sa.Column("machine_name", sa.String(120), nullable=False),
        sa.Column("machine_public_key_pem", sa.Text(), nullable=False),
        sa.Column("claim_token_digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.BigInteger(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(
        "ix_registration_applications_public_id",
        "registration_applications", ["public_id"],
    )
    op.create_index(
        "ix_registration_applications_machine_id",
        "registration_applications", ["machine_id"],
    )
    op.create_index(
        "ix_registration_applications_status",
        "registration_applications", ["status"],
    )

    op.create_table(
        "offline_licenses",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(36), nullable=False),
        sa.Column("application_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("machine_id", sa.String(80), nullable=False),
        sa.Column("license_version", sa.Integer(), nullable=False),
        sa.Column("encrypted_blob", sa.LargeBinary(length=8192), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("not_before", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["application_id"], ["registration_applications.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index("ix_offline_licenses_public_id", "offline_licenses", ["public_id"])
    op.create_index("ix_offline_licenses_application_id", "offline_licenses", ["application_id"])
    op.create_index("ix_offline_licenses_user_id", "offline_licenses", ["user_id"])
    op.create_index("ix_offline_licenses_machine_id", "offline_licenses", ["machine_id"])
    op.create_index("ix_offline_licenses_payload_sha256", "offline_licenses", ["payload_sha256"])
    op.create_index("ix_offline_licenses_expires_at", "offline_licenses", ["expires_at"])
    op.create_index("ix_offline_licenses_status", "offline_licenses", ["status"])


def downgrade() -> None:
    op.drop_table("offline_licenses")
    op.drop_table("registration_applications")
    op.drop_column("users", "authorization_starts_at")
