"""Geometry and text-presence checks for the Word-exported PDF."""

from __future__ import annotations

import json
from pathlib import Path

import pdfplumber


HERE = Path(__file__).resolve().parent
PDF = HERE / "rendered" / "manual.pdf"
REPORT = HERE / "render_verification.json"


def main() -> None:
    checks = []
    with pdfplumber.open(PDF) as pdf:
        page_count = len(pdf.pages)
        checks.append({"name": "page_count", "ok": page_count == 46, "detail": page_count})
        full_text = []
        outside = []
        missing_header = []
        missing_footer = []
        sparse_pages = []
        header_positions = []
        toc_overflow = []
        for page_index, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            full_text.append(text)
            words = page.extract_words(keep_blank_chars=False)
            for word in words:
                if word["x0"] < -0.5 or word["x1"] > page.width + 0.5 or word["top"] < -0.5 or word["bottom"] > page.height + 0.5:
                    outside.append({"page": page_index, "text": word["text"], "box": [word["x0"], word["top"], word["x1"], word["bottom"]]})
            if page_index >= 3:
                if "Local Offline Edition User Manual" not in text:
                    missing_header.append(page_index)
                if "Internal Use" not in text or "Page" not in text or "V1.0" not in text:
                    missing_footer.append(page_index)
                header_words = [w for w in words if "Local" in w["text"] and w["top"] < 75]
                if header_words:
                    header_positions.append((page_index, min(w["top"] for w in header_words)))
                if len(text.strip()) < 80:
                    sparse_pages.append(page_index)
            if 4 <= page_index <= 7:
                for word in words:
                    if word["x1"] > page.width - 20:
                        toc_overflow.append({"page": page_index, "text": word["text"], "x1": word["x1"]})

        joined = "\n".join(full_text)
        callout_page = next((idx for idx, text in enumerate(full_text, start=1) if "Prepare firmware and key before starting" in text), None)
        callout_complete = callout_page is not None and "NOTICE" in full_text[callout_page - 1]
        header_y_ok = bool(header_positions) and all(30 <= y <= 65 for _, y in header_positions)
        checks.extend(
            [
                {"name": "all_content_inside_page", "ok": not outside, "detail": outside[:10]},
                {"name": "headers_present", "ok": not missing_header, "detail": missing_header},
                {"name": "footers_present", "ok": not missing_footer, "detail": missing_footer},
                {"name": "header_vertical_alignment", "ok": header_y_ok, "detail": header_positions[:8]},
                {"name": "toc_right_edge", "ok": not toc_overflow, "detail": toc_overflow[:10]},
                {"name": "screenshot_placeholder_count", "ok": joined.count("SCREENSHOT PENDING") == 24, "detail": joined.count("SCREENSHOT PENDING")},
                {"name": "callout_not_split", "ok": callout_complete, "detail": callout_page},
                {"name": "no_empty_body_pages", "ok": not sparse_pages, "detail": sparse_pages},
                {"name": "end_marker_present", "ok": "End of Document" in full_text[-1], "detail": page_count},
            ]
        )

    passed = all(check["ok"] for check in checks)
    result = {"passed": passed, "pdf": str(PDF), "checks": checks}
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
