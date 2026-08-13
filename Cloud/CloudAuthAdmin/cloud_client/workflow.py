"""在线签发用例，负责协调 API 与本地签名器。"""

from cloud_client.api import CloudApiClient
from cloud_client.signer import LocalEd25519Signer


class OnlineSigningWorkflow:
    def __init__(self, api: CloudApiClient, signer: LocalEd25519Signer):
        self.api = api
        self.signer = signer

    def ensure_public_key_registered(self, name: str) -> dict:
        return self.api.register_signing_key(name, self.signer.public_key_pem)

    def pending(self) -> list[dict]:
        return self.api.pending_signatures()

    def sign_request(self, request_id: str) -> dict:
        payload = self.api.signing_payload(request_id)
        signature = self.signer.sign_base64(
            payload["payload_base64"], payload["payload_sha256"]
        )
        return self.api.submit_signature(request_id, self.signer.key_id, signature)

