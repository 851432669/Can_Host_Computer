"""拆分设备/网页管理员角色并增加账号逻辑注销字段。"""

from alembic import op
import sqlalchemy as sa


revision = "0006_roles_soft_delete"
down_revision = "0005_session_presence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # MySQL DDL非事务，迁移采用字段存在检查以支持容器中途重启后恢复。
    bind = op.get_bind()
    columns = {item["name"] for item in sa.inspect(bind).get_columns("users")}
    if "deleted_at" not in columns:
        op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    if "deleted_by_user_id" not in columns:
        op.add_column("users", sa.Column("deleted_by_user_id", sa.BigInteger()))
        op.create_index(
            "ix_users_deleted_by_user_id", "users", ["deleted_by_user_id"]
        )
        op.create_foreign_key(
            "fk_users_deleted_by_user_id_users", "users", "users",
            ["deleted_by_user_id"], ["id"],
        )

    # 初始admin是唯一超级管理员；其余旧ADMIN按是否具有机器注册记录迁移。
    op.execute("UPDATE users SET role='SUPER_ADMIN' WHERE username_normalized='admin'")
    op.execute("""
        UPDATE users u
        SET u.role='DEVICE_ADMIN'
        WHERE u.role='ADMIN'
          AND EXISTS (SELECT 1 FROM registration_applications r WHERE r.user_id=u.id)
    """)
    op.execute("UPDATE users SET role='WEB_ADMIN' WHERE role='ADMIN'")
    op.execute("UPDATE users SET role='USER' WHERE role='OPERATOR'")


def downgrade() -> None:
    op.execute("UPDATE users SET role='ADMIN' WHERE role IN ('DEVICE_ADMIN','WEB_ADMIN','SUPER_ADMIN')")
    op.execute("UPDATE users SET role='OPERATOR' WHERE role='USER'")
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("users")}
    if "deleted_by_user_id" in columns:
        op.drop_constraint("fk_users_deleted_by_user_id_users", "users", type_="foreignkey")
        op.drop_index("ix_users_deleted_by_user_id", table_name="users")
        op.drop_column("users", "deleted_by_user_id")
    if "deleted_at" in columns:
        op.drop_column("users", "deleted_at")
