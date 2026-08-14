"""上位机注册被拒绝后的重新申请状态机测试。"""

import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef0123456789")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.models.organization import Organization
from app.schemas.registration import RegistrationApply
from app.services.registration import RegistrationService


@compiles(BigInteger, "sqlite")
def _sqlite_big_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


class RegistrationReapplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(Organization(id=1, name="Default"))
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def payload(display_name: str, password: str) -> RegistrationApply:
        public_key = X25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        return RegistrationApply(
            username="retry_user", display_name=display_name, password=password,
            machine_id="machine-12345678", machine_name="Test PC",
            machine_public_key_pem=public_key,
        )

    def test_rejected_device_account_can_reapply_with_new_claim(self) -> None:
        service = RegistrationService(self.db)
        service.audit.add = lambda **_kwargs: None
        first = service.apply(self.payload("第一次", "old"))
        user = service.users.by_normalized_username("retry_user")
        application = service.registrations.by_public_id(first.application_id)
        user.status = "REJECTED"
        application.status = "REJECTED"
        application.rejection_reason = "资料不完整"
        self.db.commit()

        second = service.apply(self.payload("第二次", "new"))
        self.assertEqual(second.application_id, first.application_id)
        self.assertNotEqual(second.claim_token, first.claim_token)
        self.assertEqual(second.status, "PENDING_REVIEW")
        self.assertEqual(user.status, "PENDING_REVIEW")
        self.assertEqual(user.display_name, "第二次")
        self.assertIsNone(application.rejection_reason)


if __name__ == "__main__":
    unittest.main()
