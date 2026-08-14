"""修正历史烧录时间：旧客户端把北京时间墙上值直接写入了UTC字段。"""

from alembic import op


revision = "0009_flash_record_utc"
down_revision = "0008_account_revision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 只修正客户端上报的烧录开始/结束时间；received_at本来就是服务器UTC时间。
    op.execute("""
        UPDATE flash_records
        SET started_at = DATE_SUB(started_at, INTERVAL 8 HOUR),
            completed_at = CASE
                WHEN completed_at IS NULL THEN NULL
                ELSE DATE_SUB(completed_at, INTERVAL 8 HOUR)
            END
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE flash_records
        SET started_at = DATE_ADD(started_at, INTERVAL 8 HOUR),
            completed_at = CASE
                WHEN completed_at IS NULL THEN NULL
                ELSE DATE_ADD(completed_at, INTERVAL 8 HOUR)
            END
    """)
