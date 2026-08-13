"""Build the bilingual Local offline CAN upgrade manual from the verified content."""

from __future__ import annotations

import json
import shutil
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ALIGN_VERTICAL, WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Mm, Pt, RGBColor

import manual_content as content


ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent
REFERENCE = ROOT / "Local" / "VCU3.0刷写上位机_使用说明书.docx"
WORKING_COPY = WORK / "working_template_copy.docx"
OUTPUT = ROOT / "STM32_CAN升级上位机_Local离线版_中英双语使用说明书.docx"
CONTENT_SNAPSHOT = WORK / "manual_content.yaml"
LOGO = WORK / "reference_banner.jpeg"

BLUE = "006699"
DARK_BLUE = "17365D"
LIGHT_BLUE = "D9EAF2"
PALE_BLUE = "EDF5F8"
GRAY = "666666"
LIGHT_GRAY = "F2F2F2"
MID_GRAY = "B7B7B7"
BLACK = "222222"
RED = "C00000"
WHITE = "FFFFFF"
USABLE_DXA = 9180


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=110, bottom=90, end=110) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_border(cell, *, color=MID_GRAY, size="6", style="single") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = qn(f"w:{edge}")
        node = borders.find(tag)
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), style)
        node.set(qn("w:sz"), size)
        node.set(qn("w:color"), color)


def set_cell_width(cell, width_dxa: int) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(width_dxa))
    tc_w.set(qn("w:type"), "dxa")
    cell.width = Cm(width_dxa / 567)


def set_table_layout(table, widths=None, indent=0) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths) if widths else USABLE_DXA))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent))
    tbl_ind.set(qn("w:type"), "dxa")
    if widths:
        for row in table.rows:
            for index, cell in enumerate(row.cells):
                set_cell_width(cell, widths[min(index, len(widths) - 1)])


def repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_run_font(run, latin="Arial", east_asia="微软雅黑", size=10, bold=None, color=BLACK) -> None:
    run.font.name = latin
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.rFonts
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    r_fonts.set(qn("w:ascii"), latin)
    r_fonts.set(qn("w:hAnsi"), latin)
    r_fonts.set(qn("w:eastAsia"), east_asia)


def set_paragraph_keep(paragraph, keep_next=False, keep_lines=False, page_break_before=False) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    for tag, enabled in (("keepNext", keep_next), ("keepLines", keep_lines), ("pageBreakBefore", page_break_before)):
        node = p_pr.find(qn(f"w:{tag}"))
        if enabled and node is None:
            p_pr.append(OxmlElement(f"w:{tag}"))
        elif not enabled and node is not None:
            p_pr.remove(node)


def clear_paragraph(paragraph) -> None:
    for child in list(paragraph._p):
        if child.tag != qn("w:pPr"):
            paragraph._p.remove(child)


def clear_container(container) -> None:
    for child in list(container._element):
        container._element.remove(child)
    container._element.append(OxmlElement("w:p"))


def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend((begin, instr, separate, text, end))


def set_page_number_start(section, start=1) -> None:
    sect_pr = section._sectPr
    pg_num = sect_pr.find(qn("w:pgNumType"))
    if pg_num is None:
        pg_num = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num)
    pg_num.set(qn("w:start"), str(start))


def add_bottom_border(paragraph, color=BLUE, size="8") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)


def remove_legacy_body_and_rels(doc: Document) -> None:
    body = doc._element.body
    sect_pr = body.sectPr
    for child in list(body):
        if child is not sect_pr:
            body.remove(child)
    for node in list(sect_pr):
        if node.tag in (qn("w:headerReference"), qn("w:footerReference")):
            sect_pr.remove(node)
    removable_rel_suffixes = (
        "/image",
        "/header",
        "/footer",
        "/oleObject",
        "/comments",
        "/commentsExtended",
        "/customXml",
    )
    for rel_id, rel in list(doc.part.rels.items()):
        if rel.reltype.endswith(removable_rel_suffixes):
            doc.part.drop_rel(rel_id)


def configure_page(section, *, cover=False) -> None:
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = Mm(17.2)
    section.right_margin = Mm(16.0)
    section.top_margin = Mm(21 if not cover else 25)
    section.bottom_margin = Mm(18 if not cover else 15)
    section.header_distance = Mm(8)
    section.footer_distance = Mm(9)


def unlink_and_clear(section) -> None:
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    section.first_page_header.is_linked_to_previous = False
    section.first_page_footer.is_linked_to_previous = False
    clear_container(section.header)
    clear_container(section.footer)
    clear_container(section.first_page_header)
    clear_container(section.first_page_footer)


def configure_header_footer(section, *, start_number=None) -> None:
    configure_page(section)
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    clear_container(section.header)
    clear_container(section.footer)

    header_table = section.header.add_table(rows=1, cols=2, width=Mm(176.8))
    set_table_layout(header_table, [3000, 6180])
    header_table.rows[0].height = Mm(9)
    left, right = header_table.rows[0].cells
    for cell in (left, right):
        set_cell_border(cell, color=WHITE, size="0", style="nil")
        set_cell_margins(cell, top=0, bottom=0, start=0, end=0)
    lp = left.paragraphs[0]
    if LOGO.exists():
        lp.add_run().add_picture(str(LOGO), width=Mm(31))
    rp = right.paragraphs[0]
    rp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = rp.add_run("Local离线版使用说明书\nLocal Offline Edition User Manual")
    set_run_font(r, size=8, bold=True, color=DARK_BLUE)
    add_bottom_border(right.paragraphs[0], color=BLUE, size="8")

    footer_table = section.footer.add_table(rows=1, cols=3, width=Mm(176.8))
    set_table_layout(footer_table, [3100, 2980, 3100])
    vals = [
        ("内部使用 / Internal Use", WD_ALIGN_PARAGRAPH.LEFT),
        ("", WD_ALIGN_PARAGRAPH.CENTER),
        (content.VERSION, WD_ALIGN_PARAGRAPH.RIGHT),
    ]
    for cell, (value, align) in zip(footer_table.rows[0].cells, vals):
        set_cell_border(cell, color=WHITE, size="0", style="nil")
        set_cell_margins(cell, top=0, bottom=0, start=0, end=0)
        p = cell.paragraphs[0]
        p.alignment = align
        if value:
            run = p.add_run(value)
            set_run_font(run, size=8, color=GRAY)
    middle = footer_table.rows[0].cells[1].paragraphs[0]
    run = middle.add_run("第 ")
    set_run_font(run, size=8, color=GRAY)
    add_field(middle, " PAGE ", "1")
    run = middle.add_run(" 页 / Page ")
    set_run_font(run, size=8, color=GRAY)
    if start_number is not None:
        set_page_number_start(section, start_number)


def ensure_style(doc, name, style_type=WD_STYLE_TYPE.PARAGRAPH):
    if name in [s.name for s in doc.styles]:
        return doc.styles[name]
    return doc.styles.add_style(name, style_type)


def configure_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(3)

    for name, size, color, before, after in (
        ("Title", 28, DARK_BLUE, 0, 16),
        ("Subtitle", 16, BLUE, 0, 8),
        ("Heading 1", 21, DARK_BLUE, 12, 10),
        ("Heading 2", 14, BLUE, 10, 6),
        ("Heading 3", 11, DARK_BLUE, 8, 4),
    ):
        st = ensure_style(doc, name)
        st.font.name = "Arial"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
        st._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "微软雅黑")
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.keep_together = True
        if name.startswith("Heading "):
            level = int(name.split()[-1]) - 1
            p_pr = st._element.get_or_add_pPr()
            outline = p_pr.find(qn("w:outlineLvl"))
            if outline is None:
                outline = OxmlElement("w:outlineLvl")
                p_pr.append(outline)
            outline.set(qn("w:val"), str(level))

    body_cn = ensure_style(doc, "Body CN")
    body_cn.base_style = normal
    body_cn.font.name = "Arial"
    body_cn.font.size = Pt(10.5)
    body_cn._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    body_cn.paragraph_format.line_spacing = 1.22
    body_cn.paragraph_format.space_after = Pt(1.5)
    body_cn.paragraph_format.first_line_indent = Cm(0.74)

    body_en = ensure_style(doc, "Body EN")
    body_en.base_style = normal
    body_en.font.name = "Arial"
    body_en.font.size = Pt(9.2)
    body_en.font.color.rgb = RGBColor.from_string(GRAY)
    body_en._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    body_en.paragraph_format.line_spacing = 1.1
    body_en.paragraph_format.space_after = Pt(5)
    body_en.paragraph_format.first_line_indent = Cm(0.74)

    caption = ensure_style(doc, "Figure Caption")
    caption.base_style = normal
    caption.font.name = "Arial"
    caption.font.size = Pt(8.5)
    caption.font.color.rgb = RGBColor.from_string(GRAY)
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(2)
    caption.paragraph_format.space_after = Pt(7)
    caption.paragraph_format.keep_with_next = False
    caption.paragraph_format.keep_together = True

    small = ensure_style(doc, "Small Note")
    small.base_style = normal
    small.font.name = "Arial"
    small.font.size = Pt(8)
    small.font.color.rgb = RGBColor.from_string(GRAY)
    small._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    small.paragraph_format.space_after = Pt(3)

    for name, size, indent in (("TOC 1", 9.2, 0), ("TOC 2", 8.3, 7), ("TOC 3", 7.8, 12)):
        toc = ensure_style(doc, name)
        toc.base_style = normal
        toc.font.name = "Arial"
        toc.font.size = Pt(size)
        toc.font.color.rgb = RGBColor.from_string(BLACK)
        toc._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "微软雅黑")
        toc.paragraph_format.left_indent = Mm(indent)
        toc.paragraph_format.first_line_indent = Pt(0)
        toc.paragraph_format.space_before = Pt(0)
        toc.paragraph_format.space_after = Pt(2)
        toc.paragraph_format.line_spacing = 1.0
        toc.paragraph_format.tab_stops.clear_all()
        toc.paragraph_format.tab_stops.add_tab_stop(Mm(170), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)


def add_bilingual_paragraph(doc, item, *, no_indent=False) -> None:
    cn = doc.add_paragraph(style="Body CN")
    if no_indent:
        cn.paragraph_format.first_line_indent = Pt(0)
    run = cn.add_run(item["cn"])
    set_run_font(run, size=10.5, east_asia="宋体")
    en = doc.add_paragraph(style="Body EN")
    if no_indent:
        en.paragraph_format.first_line_indent = Pt(0)
    run = en.add_run(item["en"])
    set_run_font(run, size=9.2, color=GRAY)


def find_abstract_num_id(doc, kind: str) -> int:
    numbering = doc.part.numbering_part.element
    preferred = None
    for abstract in numbering.findall(qn("w:abstractNum")):
        abstract_id = int(abstract.get(qn("w:abstractNumId")))
        for level in abstract.findall(qn("w:lvl")):
            num_fmt = level.find(qn("w:numFmt"))
            if num_fmt is not None and num_fmt.get(qn("w:val")) == kind:
                preferred = abstract_id
                if level.get(qn("w:ilvl")) == "0":
                    return abstract_id
    if preferred is None:
        raise RuntimeError(f"No numbering definition for {kind}")
    return preferred


def new_num_id(doc, kind: str) -> int:
    numbering = doc.part.numbering_part.element
    abstract_id = find_abstract_num_id(doc, kind)
    used = [int(node.get(qn("w:numId"))) for node in numbering.findall(qn("w:num"))]
    num_id = max(used or [0]) + 1
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_id))
    num.append(abstract_ref)
    override = OxmlElement("w:lvlOverride")
    override.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    override.append(start)
    num.append(override)
    numbering.append(num)
    return num_id


def apply_num(paragraph, num_id: int) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    num_pr = p_pr.find(qn("w:numPr"))
    if num_pr is None:
        num_pr = OxmlElement("w:numPr")
        p_pr.insert(0, num_pr)
    ilvl = OxmlElement("w:ilvl")
    ilvl.set(qn("w:val"), "0")
    num = OxmlElement("w:numId")
    num.set(qn("w:val"), str(num_id))
    num_pr.extend((ilvl, num))


def add_bilingual_list(doc, items, kind="decimal") -> None:
    num_id = new_num_id(doc, kind)
    for item in items:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(0.76)
        paragraph.paragraph_format.first_line_indent = Cm(-0.42)
        paragraph.paragraph_format.space_after = Pt(4)
        paragraph.paragraph_format.line_spacing = 1.1
        set_paragraph_keep(paragraph, keep_lines=True)
        apply_num(paragraph, num_id)
        cn = paragraph.add_run(item["cn"])
        set_run_font(cn, size=10.2, east_asia="宋体")
        cn.add_break()
        en = paragraph.add_run(item["en"])
        set_run_font(en, size=9, color=GRAY)


def add_data_table(doc, spec, *, header=True) -> None:
    rows = spec["rows"]
    headers = spec.get("headers", [])
    widths = spec.get("widths")
    cols = len(headers or rows[0])
    if not widths:
        widths = [USABLE_DXA // cols] * cols
        widths[-1] += USABLE_DXA - sum(widths)
    table = doc.add_table(rows=1 if header else 0, cols=cols)
    set_table_layout(table, widths)
    if header:
        row = table.rows[0]
        repeat_table_header(row)
        prevent_row_split(row)
        for idx, text in enumerate(headers):
            cell = row.cells[idx]
            set_cell_shading(cell, BLUE)
            set_cell_border(cell, color=WHITE, size="6")
            set_cell_margins(cell, 90, 100, 90, 100)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_after = Pt(0)
            run = paragraph.add_run(str(text))
            set_run_font(run, size=8.8, bold=True, color=WHITE)
    for row_idx, values in enumerate(rows):
        cells = table.add_row().cells
        prevent_row_split(table.rows[-1])
        for idx, value in enumerate(values):
            cell = cells[idx]
            set_cell_shading(cell, PALE_BLUE if row_idx % 2 == 0 else WHITE)
            set_cell_border(cell)
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.05
            lines = str(value).split("\n")
            for line_idx, line in enumerate(lines):
                if line_idx:
                    paragraph.add_run().add_break()
                run = paragraph.add_run(line)
                set_run_font(run, size=8.4 if line_idx else 8.8, color=GRAY if line_idx else BLACK)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_callout(doc, item, kind="注意 / NOTICE") -> None:
    table = doc.add_table(rows=1, cols=2)
    set_table_layout(table, [1450, 7730])
    prevent_row_split(table.rows[0])
    left, right = table.rows[0].cells
    for cell in (left, right):
        set_cell_border(cell, color=BLUE, size="8")
        set_cell_margins(cell, 120, 130, 120, 130)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_shading(left, BLUE)
    set_cell_shading(right, PALE_BLUE)
    lp = left.paragraphs[0]
    lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    lr = lp.add_run(kind)
    set_run_font(lr, size=9, bold=True, color=WHITE)
    rp = right.paragraphs[0]
    rp.paragraph_format.space_after = Pt(0)
    cr = rp.add_run(item["cn"])
    set_run_font(cr, size=9.3, bold=True, east_asia="微软雅黑", color=DARK_BLUE)
    cr.add_break()
    er = rp.add_run(item["en"])
    set_run_font(er, size=8.6, color=GRAY)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_placeholder_figure(doc, item, figure_no: int) -> None:
    table = doc.add_table(rows=1, cols=1)
    set_table_layout(table, [USABLE_DXA])
    row = table.rows[0]
    row.height = Mm(34)
    row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
    prevent_row_split(row)
    cell = row.cells[0]
    set_cell_shading(cell, LIGHT_GRAY)
    set_cell_border(cell, color=MID_GRAY, size="10", style="dashed")
    set_cell_margins(cell, 180, 180, 180, 180)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run("[ 截图待补 / SCREENSHOT PENDING ]")
    set_run_font(run, size=12, bold=True, color=GRAY)
    run.add_break()
    run = paragraph.add_run(f"图 {figure_no} / Figure {figure_no}")
    set_run_font(run, size=9, color=GRAY)
    run.add_break()
    run = paragraph.add_run(item["note_cn"])
    set_run_font(run, size=8.5, color=GRAY)
    run.add_break()
    run = paragraph.add_run(item["note_en"])
    set_run_font(run, size=8, color=GRAY)
    caption = doc.add_paragraph(style="Figure Caption")
    caption.add_run(f"图 {figure_no}  {item['cn']} / Figure {figure_no}  {item['en']}")


def add_heading(doc, text, level) -> None:
    p = doc.add_paragraph(style=f"Heading {level}")
    p.add_run(text)
    if level == 1:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        add_bottom_border(p, color=BLUE, size="14")


def add_cover(doc, language="cn") -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    if LOGO.exists():
        p.add_run().add_picture(str(LOGO), width=Mm(68))
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(80)
    title = doc.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_text = content.TITLE_CN if language == "cn" else content.TITLE_EN
    tr = title.add_run(title_text)
    set_run_font(tr, size=28 if language == "cn" else 25, bold=True, color=DARK_BLUE)
    subtitle = doc.add_paragraph(style="Subtitle")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    st = "使用说明书" if language == "cn" else "USER MANUAL"
    sr = subtitle.add_run(st)
    set_run_font(sr, size=17, bold=True, color=BLUE)
    line = doc.add_paragraph()
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER
    lr = line.add_run("━" * 24)
    set_run_font(lr, size=9, color=BLUE)
    version = doc.add_paragraph()
    version.alignment = WD_ALIGN_PARAGRAPH.CENTER
    version.paragraph_format.space_before = Pt(28)
    vr = version.add_run(f"{content.VERSION}    Local离线版 / Local Offline Edition")
    set_run_font(vr, size=12, bold=True, color=DARK_BLUE)
    info = doc.add_paragraph()
    info.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info.paragraph_format.space_before = Pt(64)
    if language == "cn":
        txt = f"发布日期：{content.RELEASE_DATE}\n保密级别：{content.CLASSIFICATION_CN}"
    else:
        txt = f"Release Date: {content.RELEASE_DATE}\nClassification: {content.CLASSIFICATION_EN}"
    ir = info.add_run(txt)
    set_run_font(ir, size=10, color=GRAY)


def add_front_matter(doc) -> None:
    add_heading(doc, "文档控制 / Document Control", 1)
    add_data_table(doc, {"headers": ["项目 / Item", "内容 / Content"], "rows": content.FRONT_MATTER["document_control"], "widths": [2600, 6580]})
    add_heading(doc, "修订记录 / Revision History", 2)
    add_data_table(doc, {"headers": ["版本 / Version", "日期 / Date", "变更说明 / Change", "批准 / Approval"], "rows": content.FRONT_MATTER["revision_history"], "widths": [1200, 1600, 4800, 1580]})
    add_heading(doc, "读者对象 / Intended Audience", 2)
    add_bilingual_paragraph(doc, content.FRONT_MATTER["audience"])

    doc.add_page_break()
    add_heading(doc, "目录 / Table of Contents", 1)
    toc = doc.add_paragraph()
    add_field(toc, ' TOC \\o "1-3" \\h \\z \\u ', "在Word中更新目录 / Update this field in Word")
    note = doc.add_paragraph(style="Small Note")
    note.add_run("提示：首次打开文档时如目录页码未刷新，请按Ctrl+A后按F9。 / If page numbers are not refreshed on first open, press Ctrl+A and then F9.")

    doc.add_page_break()
    add_heading(doc, "快速开始 / Quick Start", 1)
    add_bilingual_list(doc, content.FRONT_MATTER["quick_start"], "decimal")
    add_callout(doc, content.p("快速开始只适用于已经完成培训和版本核对的人员。首次注册、授权异常或烧录失败时必须阅读对应完整章节。", "Quick Start is only for trained personnel who have verified versions. Read the full relevant chapter for first registration, authorization problems, or flashing failures."))


def build_document() -> tuple[Path, dict]:
    if not REFERENCE.exists():
        raise FileNotFoundError(REFERENCE)
    if not LOGO.exists():
        raise FileNotFoundError(LOGO)
    shutil.copy2(REFERENCE, WORKING_COPY)
    doc = Document(WORKING_COPY)
    remove_legacy_body_and_rels(doc)
    configure_styles(doc)

    first = doc.sections[0]
    configure_page(first, cover=True)
    unlink_and_clear(first)
    add_cover(doc, "cn")

    english_cover = doc.add_section(WD_SECTION.NEW_PAGE)
    configure_page(english_cover, cover=True)
    unlink_and_clear(english_cover)
    add_cover(doc, "en")

    front = doc.add_section(WD_SECTION.NEW_PAGE)
    configure_header_footer(front, start_number=1)
    add_front_matter(doc)

    figure_no = 0
    section_count = 0
    for chapter in content.CHAPTERS:
        doc.add_page_break()
        add_heading(doc, f"{chapter['no']} {chapter['cn']} / {chapter['en']}", 1)
        for section in chapter["sections"]:
            section_count += 1
            add_heading(doc, f"{section['title']['cn']} / {section['title']['en']}", 2)
            for item in section.get("body", []):
                add_bilingual_paragraph(doc, item)
            if section.get("steps"):
                add_bilingual_list(doc, section["steps"], "decimal")
            if section.get("bullets"):
                add_bilingual_list(doc, section["bullets"], "bullet")
            if section.get("table"):
                add_data_table(doc, section["table"])
            if section.get("callout"):
                add_callout(doc, section["callout"])
            if section.get("figure"):
                figure_no += 1
                add_placeholder_figure(doc, section["figure"], figure_no)

    end = doc.add_paragraph()
    end.alignment = WD_ALIGN_PARAGRAPH.CENTER
    end.paragraph_format.space_before = Pt(24)
    er = end.add_run("— 文档结束 / End of Document —")
    set_run_font(er, size=9, bold=True, color=GRAY)

    settings = doc.settings._element
    doc.settings.odd_and_even_pages_header_footer = False
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true")

    core = doc.core_properties
    core.title = f"{content.TITLE_CN} / {content.TITLE_EN}"
    core.subject = "Local offline account authorization and STM32 CAN firmware upgrade"
    core.author = "Wisdom Motor"
    core.keywords = "STM32,CAN,Local,Offline,Authorization,A/B,Firmware,User Manual"
    core.comments = "Bilingual manual generated from the current product implementation and the approved reference layout."

    snapshot = {
        "title_cn": content.TITLE_CN,
        "title_en": content.TITLE_EN,
        "version": content.VERSION,
        "release_date": content.RELEASE_DATE,
        "front_matter": content.FRONT_MATTER,
        "chapters": content.CHAPTERS,
    }
    CONTENT_SNAPSHOT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    doc.save(OUTPUT)
    return OUTPUT, {"chapters": len(content.CHAPTERS), "sections": section_count, "figures": figure_no}


if __name__ == "__main__":
    output, counts = build_document()
    print(json.dumps({"output": str(output), **counts}, ensure_ascii=False))
