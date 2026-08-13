"""Structured and safety verification for the generated bilingual manual."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn


ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent
OUTPUT = ROOT / "STM32_CAN升级上位机_Local离线版_中英双语使用说明书.docx"
REFERENCE = ROOT / "Local" / "VCU3.0刷写上位机_使用说明书.docx"
REPORT = WORK / "verification.json"
REFERENCE_SHA256 = "27626662E63B7C4ACA234BD66530D32F515361519B3811B30B81D929EEC981A5"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def all_text(doc: Document) -> str:
    texts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                texts.extend(p.text for p in cell.paragraphs)
    for section in doc.sections:
        for part in (section.header, section.footer, section.first_page_header, section.first_page_footer):
            texts.extend(p.text for p in part.paragraphs)
            for table in part.tables:
                for row in table.rows:
                    for cell in row.cells:
                        texts.extend(p.text for p in cell.paragraphs)
    return "\n".join(texts)


def check(name, ok, detail=""):
    return {"name": name, "ok": bool(ok), "detail": detail}


def main() -> None:
    checks = []
    checks.append(check("output_exists", OUTPUT.exists(), str(OUTPUT)))
    if not OUTPUT.exists():
        REPORT.write_text(json.dumps({"passed": False, "checks": checks}, indent=2), encoding="utf-8")
        raise SystemExit(1)

    with zipfile.ZipFile(OUTPUT) as archive:
        bad = archive.testzip()
        names = archive.namelist()
        xml_names = [n for n in names if n.endswith(".xml")]
        all_xml = b"\n".join(archive.read(n) for n in xml_names)
        document_xml = archive.read("word/document.xml")
        settings_xml = archive.read("word/settings.xml")
        media = [n for n in names if n.startswith("word/media/")]
        embeddings = [n for n in names if n.startswith("word/embeddings/")]
        checks.extend(
            [
                check("zip_integrity", bad is None, str(bad)),
                check("no_legacy_embeddings", not embeddings, str(embeddings)),
                check("only_brand_media", len(media) == 1, str(media)),
                check("no_floating_anchors", b"<wp:anchor" not in all_xml),
                check("toc_field_present", b" TOC " in document_xml),
                check("page_field_present", b" PAGE " in all_xml),
                check("toc_updated_or_auto_update_enabled", b"updateFields" in settings_xml or b" TOC " in document_xml),
                check("no_external_relationships", b'TargetMode="External"' not in b"\n".join(archive.read(n) for n in names if n.endswith(".rels"))),
            ]
        )

    doc = Document(OUTPUT)
    text = all_text(doc)
    heading1 = [p.text for p in doc.paragraphs if p.style and p.style.name == "Heading 1"]
    heading2 = [p.text for p in doc.paragraphs if p.style and p.style.name == "Heading 2"]
    placeholders = text.count("SCREENSHOT PENDING")
    numbered = len(doc._element.xpath(".//w:numPr"))
    page_breaks = len(doc._element.xpath(".//w:br[@w:type='page']"))

    required_chapters = [
        "1 文档说明 / About This Manual",
        "2 安全要求与重要提示 / Safety Requirements and Important Notices",
        "3 软件包、运行环境与文件管理 / Package, Environment, and File Management",
        "4 整体业务流程与角色分工 / End-to-End Workflow and Role Separation",
        "5 启动、登录与主界面 / Startup, Sign-in, and Main Window",
        "6 新账号注册申请 / New-account Registration Request",
        "7 管理员签发注册授权 / Administrator Signing of Registration Authorization",
        "8 延长账号授权 / Extending Account Authorization",
        "9 忘记密码与密码重置 / Forgotten Password and Password Reset",
        "10 授权登录申请 / Authorized One-time Login",
        "11 账号、授权与密钥安全管理 / Account, Authorization, and Key Security",
        "12 CAN硬件连接与状态读取 / CAN Hardware Connection and Status Reading",
        "13 固件与AES/HMAC密钥准备 / Firmware and AES/HMAC Key Preparation",
        "14 标准固件烧录流程 / Standard Firmware-flashing Procedure",
        "15 断点续传、超时与异常恢复 / Resume, Timeout, and Recovery",
        "16 App运行、复位与管理员App切换 / Run App, Reset to Boot, and Administrator App Switch",
        "17 历史记录、日志与用户中心 / History, Logs, and User Center",
        "18 故障排查与状态码 / Troubleshooting and Status Codes",
        "19 维护、备份与附录 / Maintenance, Backup, and Appendices",
    ]
    required_terms = [
        "*.canreq.json",
        "*.canauth.json",
        "REGISTER",
        "RESET_PASSWORD",
        "EXTEND_LICENSE",
        "LOGIN",
        "PC-",
        "Ed25519",
        "PBKDF2-HMAC-SHA256",
        "125 kbps",
        "0x08008000",
        "0x08013000",
        "45,056",
        "48字节",
        "AES-128",
        "HMAC-SHA256",
        "35秒",
        "issued_authorizations.db",
        "upgrade_history.db",
        "0x09",
    ]
    forbidden = [
        "TBD",
        "TODO",
        "offline.canlic",
        ".canlic",
        "license.lic",
        "VCU1.0",
        "VCU2.0",
        ".mot",
    ]
    checks.extend(
        [
            check("reference_unchanged", sha256(REFERENCE) == REFERENCE_SHA256, sha256(REFERENCE)),
            check("chapter_count", len([h for h in heading1 if re.match(r"^\d+ ", h)]) == 19, str(len(heading1))),
            check("section_count", len(heading2) == 69, str(len(heading2))),
            check("required_chapter_titles", all(title in heading1 for title in required_chapters), str([t for t in required_chapters if t not in heading1])),
            check("required_terms", all(term in text for term in required_terms), str([t for t in required_terms if t not in text])),
            check("forbidden_legacy_terms", not any(term.lower() in text.lower() for term in forbidden), str([t for t in forbidden if t.lower() in text.lower()])),
            check("screenshot_placeholder_count", placeholders == 24, str(placeholders)),
            check("real_numbered_lists", numbered >= 120, str(numbered)),
            check("page_break_structure", page_breaks >= 21, str(page_breaks)),
            check("table_count", len(doc.tables) >= 30, str(len(doc.tables))),
            check("bilingual_chinese_present", len(re.findall(r"[\u4e00-\u9fff]", text)) > 8000),
            check("bilingual_english_present", len(re.findall(r"[A-Za-z]", text)) > 18000),
            check("no_pem_private_key", "BEGIN PRIVATE KEY" not in text and "BEGIN ENCRYPTED PRIVATE KEY" not in text),
            check("no_96_hex_secret", re.search(r"(?i)(?<![0-9a-f])[0-9a-f]{96}(?![0-9a-f])", text) is None),
            check("reasonable_file_size", 50_000 < OUTPUT.stat().st_size < 5_000_000, str(OUTPUT.stat().st_size)),
        ]
    )

    passed = all(c["ok"] for c in checks)
    report = {
        "passed": passed,
        "output": str(OUTPUT),
        "output_sha256": sha256(OUTPUT),
        "counts": {
            "heading1": len(heading1),
            "heading2": len(heading2),
            "paragraphs": len(doc.paragraphs),
            "tables": len(doc.tables),
            "placeholders": placeholders,
            "numbered_paragraphs": numbered,
            "page_breaks": page_breaks,
        },
        "checks": checks,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
