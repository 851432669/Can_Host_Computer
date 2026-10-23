"""发布完整性与签名测试；仅用临时 EXE 替身和临时签名密钥。"""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager.config import PROJECTS
from Tools.ReleaseManager.integrity import verify_manifest, validate_manifest
from Tools.ReleaseManager.manifest_signature import sign_manifest


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        """搭建最小完整发行目录，绝不修改已有发布文件。"""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        files = []
        for directory, name, _ in PROJECTS.values():
            path = self.root / directory / "dist" / (name + "_v1.2.0.exe")
            path.parent.mkdir(parents=True)
            path.write_bytes(b"synthetic-not-an-executable")
            files.append({"path": path.relative_to(self.root).as_posix(),
                          "size": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        self.document = {"author": "Zeng_weibo", "version": "1.2.0", "git_tag": "v1.2.0",
                         "git_commit": "a" * 40, "files": files}
        self.manifest = self.root / "manifest.json"
        self.save()
        key = Ed25519PrivateKey.generate()
        self.private = self.root / "test-only-private.pem"
        self.public = self.root / "public.pem"
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(b"test-password")))
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                             serialization.PublicFormat.SubjectPublicKeyInfo))

    def save(self):
        """模拟清单写入；签名覆盖原始字节，重新排版也要重新签名。"""
        self.manifest.write_text(json.dumps(self.document), encoding="utf-8")

    def test_hash_only_explicitly_does_not_claim_publisher_identity(self):
        result = verify_manifest(self.manifest, root=self.root)
        self.assertEqual(result["verified_files"], 3)
        self.assertIn("不证明发布者", result["verification"])

    def test_changed_executable_is_rejected(self):
        path = self.root / self.document["files"][0]["path"]
        path.write_bytes(b"x" * path.stat().st_size)
        with self.assertRaisesRegex(ValueError, "损坏或被修改"):
            verify_manifest(self.manifest, root=self.root)

    def test_exact_whitelist_prevents_traversal_duplicates_and_missing_files(self):
        original = json.dumps(self.document)
        for name in ("../../outside.exe", "C:/outside.exe", self.document["files"][1]["path"]):
            with self.subTest(name=name):
                self.document = json.loads(original)
                self.document["files"][0]["path"] = name
                with self.assertRaises(ValueError):
                    validate_manifest(json.dumps(self.document).encode())
        self.document = json.loads(original)
        self.document["files"].pop()
        with self.assertRaises(ValueError):
            validate_manifest(json.dumps(self.document).encode())

    def test_signed_manifest_and_changed_manifest(self):
        signature = sign_manifest(self.manifest, self.private, password=b"test-password", root=self.root)
        result = verify_manifest(self.manifest, root=self.root, signature=signature, public_key=self.public)
        self.assertEqual(result["verification"], "Ed25519 + SHA256")
        self.manifest.write_bytes(self.manifest.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "签名校验失败"):
            verify_manifest(self.manifest, root=self.root, signature=signature, public_key=self.public)

    def test_untrusted_key_missing_signature_and_no_overwrite(self):
        signature = sign_manifest(self.manifest, self.private, password=b"test-password", root=self.root)
        with self.assertRaises(FileExistsError):
            sign_manifest(self.manifest, self.private, password=b"test-password", root=self.root)
        with self.assertRaisesRegex(ValueError, "同时指定"):
            verify_manifest(self.manifest, root=self.root, public_key=self.public)
        other = Ed25519PrivateKey.generate().public_key()
        self.public.write_bytes(other.public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo))
        with self.assertRaisesRegex(ValueError, "签名校验失败"):
            verify_manifest(self.manifest, root=self.root, signature=signature, public_key=self.public)

    def test_plaintext_signing_key_and_wrong_password_are_rejected(self):
        with self.assertRaises(ValueError):
            sign_manifest(self.manifest, self.private, password=b"wrong", root=self.root)
        key = Ed25519PrivateKey.generate()
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        with self.assertRaises((TypeError, ValueError)):
            sign_manifest(self.manifest, self.private, password=b"test-password", root=self.root)
        self.assertFalse(Path(str(self.manifest) + ".sig").exists())

    def test_bad_executable_and_authorization_key_reuse_are_not_signed(self):
        """签名前验证文件，并防止误用授权体系私钥为发行文件签名。"""
        account_public = self.root / "Local/CanPython_Local/app/auth/admin_public_key.pem"
        account_public.parent.mkdir(parents=True)
        account_public.write_bytes(self.public.read_bytes())
        with self.assertRaisesRegex(ValueError, "不能复用"):
            sign_manifest(self.manifest, self.private, password=b"test-password", root=self.root)
        account_public.unlink()
        (self.root / self.document["files"][0]["path"]).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "损坏或被修改"):
            sign_manifest(self.manifest, self.private, password=b"test-password", root=self.root)


if __name__ == "__main__":
    unittest.main()
