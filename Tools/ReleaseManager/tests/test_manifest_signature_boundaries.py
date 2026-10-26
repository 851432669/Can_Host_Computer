"""发行清单签名负向边界回归：签名字段、错误编码、自带公钥与资源上限，全部位于临时目录。

保护点是 manifest_signature.verify_signature：只信任调用方显式提供的 Ed25519 公钥，
签名文件内的任何附加字段都不能替代可信公钥；失败统一为“签名校验失败”并保留原因链。"""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from Tools.ReleaseManager.integrity import verify_manifest
from Tools.ReleaseManager.manifest_signature import sign_manifest
from manifest_fixture import SIGNATURE_FORMAT, build_release_tree, write_keypair


class ManifestSignatureBoundaryTests(unittest.TestCase):
    def setUp(self):
        """搭建合成发行目录并用临时私钥生成一份合法签名作为基线。"""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.document, self.manifest = build_release_tree(self.root)
        self.key, self.private, self.public = write_keypair(self.root)
        self.signature = sign_manifest(self.manifest, self.private,
                                       password=b"test-password", root=self.root)

    def envelope(self):
        """读取当前合法签名信封内容，供逐字段变异。"""
        return json.loads(self.signature.read_bytes())

    def rewrite(self, document):
        """把变异后的信封写回签名文件后执行验签。"""
        self.signature.write_text(json.dumps(document), encoding="utf-8")
        return verify_manifest(self.manifest, root=self.root,
                               signature=self.signature, public_key=self.public)

    def test_tampered_or_malformed_signature_envelopes_fail(self):
        """篡改签名字节、非法 Base64、字段类型错误、缺字段或错误格式均拒绝且保留原因链。"""
        tampered = self.envelope()
        tampered["signature"] = ("A" + tampered["signature"][1:]
                                 if not tampered["signature"].startswith("A")
                                 else "B" + tampered["signature"][1:])
        mutations = [tampered, {**self.envelope(), "signature": "!!!!非法编码!!!!"},
                     {**self.envelope(), "signature": 12345},
                     {k: v for k, v in self.envelope().items() if k != "signature"},
                     {**self.envelope(), "format": "CAN_DESKTOP_RELEASE_SIGNATURE_V2"}]
        for mutation in mutations:
            with self.subTest(mutation=json.dumps(mutation)[:60]):
                with self.assertRaisesRegex(ValueError, "签名校验失败"):
                    self.rewrite(mutation)

    def test_self_carried_public_key_cannot_substitute_trusted_key(self):
        """签名文件自带的攻击者公钥字段不参与验签；可信公钥仍以调用方显式提供为准。"""
        attacker = ed25519.Ed25519PrivateKey.generate()
        raw = self.manifest.read_bytes()
        document = {"format": SIGNATURE_FORMAT,
                    "signature": base64.b64encode(attacker.sign(raw)).decode("ascii"),
                    "public_key": attacker.public_key().public_bytes(
                        serialization.Encoding.PEM,
                        serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")}
        with self.assertRaisesRegex(ValueError, "签名校验失败"):
            self.rewrite(document)

    def test_signature_file_size_limit_boundaries(self):
        """签名恰好 4096 字节仍可验证通过（正向边界对照）；4097 字节在读取前按过大拒绝。"""
        compact = self.signature.read_bytes()
        self.signature.write_bytes(compact + b" " * (4096 - len(compact)))
        self.assertEqual(self.signature.stat().st_size, 4096)
        result = verify_manifest(self.manifest, root=self.root,
                                 signature=self.signature, public_key=self.public)
        self.assertEqual(result["verification"], "Ed25519 + SHA256")
        self.signature.write_bytes(compact + b" " * (4097 - len(compact)))
        with self.assertRaisesRegex(ValueError, "签名校验失败") as raised:
            verify_manifest(self.manifest, root=self.root,
                            signature=self.signature, public_key=self.public)
        self.assertIn("过大", str(raised.exception.__cause__))

    def test_non_ed25519_trusted_key_is_rejected(self):
        """可信公钥不是 Ed25519 时拒绝：算法边界在读取签名内容前检查并保留原因。"""
        self.public.write_bytes(ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        with self.assertRaisesRegex(ValueError, "签名校验失败") as raised:
            verify_manifest(self.manifest, root=self.root,
                            signature=self.signature, public_key=self.public)
        self.assertIn("Ed25519", str(raised.exception.__cause__))


if __name__ == "__main__":
    unittest.main()
