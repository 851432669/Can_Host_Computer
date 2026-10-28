"""生成服务器签名的账号授权状态凭证。"""

import base64

from app.core.license_keys import license_private_key
from app.core.time import utc_now
from app.services.signing_payload import canonical_payload


def signed_authorization_state(user, machine_id: str, license_record=None) -> dict:
    """签发绑定账号、机器和授权代数的状态；客户端只能验证，不能伪造。"""
    payload = {
        "format": "STM32_CAN_AUTH_STATE_V1",
        "user_id": user.public_id,
        "username": user.username,
        "machine_id": machine_id,
        "authorization_generation": int(user.authorization_generation),
        "status": "ACTIVE" if user.status == "ACTIVE" else "REVOKED",
        "license_id": (
            license_record.public_id
            if license_record is not None and user.status == "ACTIVE" else None
        ),
        "issued_at": utc_now().isoformat().replace("+00:00", "Z"),
    }
    # 新版账号许可证与撤销状态不受电脑限制；旧客户端/旧许可证保留原格式。
    if license_record is not None and license_record.machine_id == "":
        payload.update(authorization_scope="ACCOUNT", machine_id="")
    signature = license_private_key().sign(canonical_payload(payload))
    return {
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
    }
