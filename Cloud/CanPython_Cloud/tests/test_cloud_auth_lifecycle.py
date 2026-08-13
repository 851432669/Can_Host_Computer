"""Cloud认证门面的生命周期接口回归测试。"""

import tempfile
import unittest
from pathlib import Path

from app.cloud_auth.service import CloudAuthenticationService


class CloudAuthLifecycleTests(unittest.TestCase):
    def test_close_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            service.close()
            service.close()

    def test_password_reset_pending_data_is_persistent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            pending = service.licenses.store.save_pending_password_reset(
                "reset-1", "token-1", service.machine_id
            )
            restored = service.licenses.store.pending_password_reset()
            self.assertEqual(restored.application_id, pending.application_id)


if __name__ == "__main__":
    unittest.main()
