"""增加 Ed25519 签名公钥、冻结载荷和最终账号授权。"""

from alembic import op
import sqlalchemy as sa


revision = "0002_signed_authorizations"
down_revision = "0001_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "authorization_requests",
        sa.Column("requested_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "authorization_requests",
        sa.Column("signing_nonce", sa.String(32), nullable=True),
    )
    op.add_column(
        "authorization_requests",
        sa.Column("signing_payload", sa.JSON(), nullable=True),
    )
    op.add_column(
        "authorization_requests",
        sa.Column("payload_sha256", sa.String(64), nullable=True),
    )

    op.create_table(
        "signing_keys",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("key_id", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("algorithm", sa.String(20), nullable=False),
        sa.Column("public_key_pem", sa.Text(), nullable=False),
        sa.Column("fingerprint_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fingerprint_sha256"),
        sa.UniqueConstraint("key_id"),
    )
    op.create_index("ix_signing_keys_key_id", "signing_keys", ["key_id"])
    op.create_index("ix_signing_keys_status", "signing_keys", ["status"])

    op.create_table(
        "authorizations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(36), nullable=False),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("signing_key_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("machine_public_id", sa.String(80), nullable=True),
        sa.Column("nonce", sa.String(32), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("signature", sa.LargeBinary(64), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.ForeignKeyConstraint(["request_id"], ["authorization_requests.id"]),
        sa.ForeignKeyConstraint(["signing_key_id"], ["signing_keys.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nonce"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("request_id"),
    )
    op.create_index("ix_authorizations_public_id", "authorizations", ["public_id"])
    op.create_index("ix_authorizations_user_id", "authorizations", ["user_id"])
    op.create_index("ix_authorizations_payload_sha256", "authorizations", ["payload_sha256"])
    op.create_index("ix_authorizations_expires_at", "authorizations", ["expires_at"])
    op.create_index("ix_authorizations_status", "authorizations", ["status"])


def downgrade() -> None:
    op.drop_table("authorizations")
    op.drop_table("signing_keys")
    op.drop_column("authorization_requests", "payload_sha256")
    op.drop_column("authorization_requests", "signing_payload")
    op.drop_column("authorization_requests", "signing_nonce")
    op.drop_column("authorization_requests", "requested_expires_at")
