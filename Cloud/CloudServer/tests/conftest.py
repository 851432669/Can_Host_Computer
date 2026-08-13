"""测试环境不连接真实 MySQL，也不读取生产密钥。"""

import os


os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef0123456789")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")

