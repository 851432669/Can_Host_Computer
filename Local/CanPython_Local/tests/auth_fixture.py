"""安全回归专用签发器：每次生成临时私钥，不读取真实管理员密钥或用户数据。"""
import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import uuid
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.auth.crypto import AUTHORIZATION_FORMAT, canonical_json


class TestIssuer:
    """测试注入其公钥，使用实际验签流程覆盖授权生命周期。"""

    def __init__(self, directory, service):
        """所有申请与授权仅写入测试临时目录。"""
        self.directory, self.service = Path(directory), service
        self.key = Ed25519PrivateKey.generate()

    def issue(self, action="REGISTER", *, role="USER", days=7, password="temporary-password", import_deadline=None):
        """模拟管理员签发，不改变正式协议或真实授权文件。"""
        request_file = self.directory / (str(uuid.uuid4()) + ".json")
        self.service.create_request(action, "qa", request_file,
                                    portable=False, password=password if action in ("REGISTER", "RESET_PASSWORD") else "")
        request = json.loads(request_file.read_text(encoding="utf-8"))
        now = datetime.now(timezone.utc)
        stamp = lambda value: value.isoformat(timespec="seconds").replace("+00:00", "Z")
        start = now - timedelta(minutes=1)
        end = now + timedelta(days=days)
        payload = {"authorization_id": str(uuid.uuid4()), "request": request, "role": role,
                   "authorized_at_utc": stamp(now), "authorized_at_bjt": stamp(now),
                   "registered_at_bjt": stamp(now), "authorization_days": days,
                   "authorization_start_utc": stamp(start), "authorization_end_utc": stamp(end),
                   "authorization_start_bjt": stamp(start), "authorization_end_bjt": stamp(end)}
        if import_deadline is not None:
            payload["expires_at_utc"] = import_deadline
        document = {"format": AUTHORIZATION_FORMAT, "payload": payload,
                    "signature": base64.b64encode(self.key.sign(canonical_json(payload))).decode()}
        target = self.directory / (str(uuid.uuid4()) + ".canauth.json")
        target.write_text(json.dumps(document), encoding="utf-8")
        return target, document
