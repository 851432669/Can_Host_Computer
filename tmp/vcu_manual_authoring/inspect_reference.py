from __future__ import annotations

import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn


REFERENCE = Path(r"D:\Work\July\7.22\Can\Local\VCU3.0刷写上位机_使用说明书.docx")
OUT_DIR = Path(r"D:\Work\July\7.22\Can\tmp\vcu_manual_authoring")


def color_value(color) -> str | None:
    if color is None:
        return None
    value = getattr(color, "rgb", None)
    return str(value) if value is not None else None


def paragraph_record(paragraph, part: str, index: int) -> dict:
    style = paragraph.style.name if paragraph.style is not None else None
    fmt = paragraph.paragraph_format
    runs = []
    for run in paragraph.runs:
        if not run.text and not run._element.xpath(".//w:drawing | .//w:pict"):
            continue
        rpr = run._element.rPr
        east_asia = None
        ascii_font = None
        if rpr is not None and rpr.rFonts is not None:
            east_asia = rpr.rFonts.get(qn("w:eastAsia"))
            ascii_font = rpr.rFonts.get(qn("w:ascii"))
        runs.append(
            {
                "text": run.text,
                "bold": run.bold,
                "italic": run.italic,
                "size_pt": run.font.size.pt if run.font.size else None,
                "font": run.font.name,
                "font_ascii": ascii_font,
                "font_east_asia": east_asia,
                "color": color_value(run.font.color),
                "has_drawing": bool(run._element.xpath(".//w:drawing | .//w:pict")),
            }
        )
    return {
        "part": part,
        "index": index,
        "style": style,
        "text": paragraph.text,
        "alignment": str(paragraph.alignment),
        "left_indent_in": fmt.left_indent.inches if fmt.left_indent else None,
        "right_indent_in": fmt.right_indent.inches if fmt.right_indent else None,
        "first_line_indent_in": fmt.first_line_indent.inches if fmt.first_line_indent else None,
        "space_before_pt": fmt.space_before.pt if fmt.space_before else None,
        "space_after_pt": fmt.space_after.pt if fmt.space_after else None,
        "line_spacing": str(fmt.line_spacing),
        "page_break_before": fmt.page_break_before,
        "keep_with_next": fmt.keep_with_next,
        "keep_together": fmt.keep_together,
        "runs": runs,
    }


def iter_container(container, part: str):
    for i, paragraph in enumerate(container.paragraphs):
        yield paragraph_record(paragraph, part, i)
    for ti, table in enumerate(container.tables):
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row.cells):
                cell_part = f"{part}/table[{ti}]/row[{ri}]/cell[{ci}]"
                for pi, paragraph in enumerate(cell.paragraphs):
                    yield paragraph_record(paragraph, cell_part, pi)


def style_record(style) -> dict:
    font = style.font
    paragraph_format = getattr(style, "paragraph_format", None)
    return {
        "name": style.name,
        "type": str(style.type),
        "base_style": style.base_style.name if style.base_style else None,
        "font": font.name,
        "size_pt": font.size.pt if font.size else None,
        "bold": font.bold,
        "italic": font.italic,
        "color": color_value(font.color),
        "space_before_pt": (
            paragraph_format.space_before.pt
            if paragraph_format is not None and paragraph_format.space_before
            else None
        ),
        "space_after_pt": (
            paragraph_format.space_after.pt
            if paragraph_format is not None and paragraph_format.space_after
            else None
        ),
        "line_spacing": str(paragraph_format.line_spacing) if paragraph_format is not None else None,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document(REFERENCE)
    records = list(iter_container(doc, "word/document.xml"))
    for section_index, section in enumerate(doc.sections, 1):
        for name, container in (
            ("header", section.header),
            ("first_page_header", section.first_page_header),
            ("even_page_header", section.even_page_header),
            ("footer", section.footer),
            ("first_page_footer", section.first_page_footer),
            ("even_page_footer", section.even_page_footer),
        ):
            records.extend(iter_container(container, f"section[{section_index}]/{name}"))

    text_lines = []
    for record in records:
        if record["text"].strip():
            text_lines.append(
                f"[{record['part']} p#{record['index']} style={record['style']}] {record['text']}"
            )
    (OUT_DIR / "reference_text.txt").write_text("\n".join(text_lines), encoding="utf-8")
    (OUT_DIR / "reference_paragraphs.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    styles = [style_record(style) for style in doc.styles]
    (OUT_DIR / "reference_styles.json").write_text(
        json.dumps(styles, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    table_summary = []
    for ti, table in enumerate(doc.tables):
        table_summary.append(
            {
                "index": ti,
                "style": table.style.name if table.style else None,
                "rows": len(table.rows),
                "columns": len(table.columns),
                "cells": [[cell.text for cell in row.cells] for row in table.rows],
            }
        )
    (OUT_DIR / "reference_tables.json").write_text(
        json.dumps(table_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    with zipfile.ZipFile(REFERENCE) as archive:
        package = []
        media = []
        for info in archive.infolist():
            digest = hashlib.sha256(archive.read(info.filename)).hexdigest()
            item = {"path": info.filename, "size": info.file_size, "sha256": digest}
            package.append(item)
            if info.filename.startswith("word/media/"):
                media.append(item)
    (OUT_DIR / "reference_package.json").write_text(
        json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "reference_media.json").write_text(
        json.dumps(media, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = {
        "paragraph_records": len(records),
        "non_empty_text_records": len(text_lines),
        "tables": len(doc.tables),
        "sections": len(doc.sections),
        "styles": len(styles),
        "media_files": len(media),
        "style_counts": Counter(record["style"] for record in records),
    }
    (OUT_DIR / "reference_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=dict), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=dict))


if __name__ == "__main__":
    main()
