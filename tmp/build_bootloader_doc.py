from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(r"D:\Work\July\7.22\Can")
TMP = ROOT / "tmp" / "bootloader_doc"
OUT = ROOT / "STM32F103CBT6_CAN_Bootloader系统说明文档.docx"
TMP.mkdir(parents=True, exist_ok=True)

FONT_CN = r"C:\Windows\Fonts\msyh.ttc"
FONT_CN_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

BLACK = "000000"
GRAY = "666666"
LIGHT_GRAY = "F2F2F2"
HEADER_GRAY = "D9D9D9"
BLUE_GRAY = "E8EEF5"
NOTE_FILL = "F5F7FA"
GREEN_FILL = "E2F0D9"
YELLOW_FILL = "FFF2CC"
RED_FILL = "FCE4D6"
TABLE_WIDTH_DXA = 9360
TABLE_INDENT_DXA = 120


def font(size: int, bold: bool = False):
    path = FONT_CN_BOLD if bold and Path(FONT_CN_BOLD).exists() else FONT_CN
    return ImageFont.truetype(path, size=size)


def draw_centered(draw: ImageDraw.ImageDraw, box, text, fnt, fill="black"):
    x0, y0, x1, y1 = box
    bbox = draw.multiline_textbbox((0, 0), text, font=fnt, spacing=6, align="center")
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.multiline_text(((x0 + x1 - w) / 2, (y0 + y1 - h) / 2), text,
                        font=fnt, fill=fill, spacing=6, align="center")


def arrow(draw, start, end, fill="#555555", width=4):
    draw.line([start, end], fill=fill, width=width)
    ex, ey = end
    sx, sy = start
    if abs(ex - sx) >= abs(ey - sy):
        direction = 1 if ex > sx else -1
        pts = [(ex, ey), (ex - direction * 16, ey - 9), (ex - direction * 16, ey + 9)]
    else:
        direction = 1 if ey > sy else -1
        pts = [(ex, ey), (ex - 9, ey - direction * 16), (ex + 9, ey - direction * 16)]
    draw.polygon(pts, fill=fill)


def rounded_box(draw, box, text, fill, outline="#4F4F4F", radius=12, fnt=None):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=2)
    draw_centered(draw, box, text, fnt or font(23), fill="#111111")


def make_architecture(path: Path):
    im = Image.new("RGB", (1500, 720), "white")
    d = ImageDraw.Draw(im)
    title = font(32, True)
    body = font(24)
    d.text((60, 28), "系统组成与数据通路", font=title, fill="#111111")
    rounded_box(d, (70, 125, 350, 255), "Python上位机\n登录/设备/升级", "#E8EEF5", fnt=body)
    rounded_box(d, (470, 125, 730, 255), "CAN适配器\nPCAN/Vector等", "#FFF2CC", fnt=body)
    rounded_box(d, (850, 125, 1130, 255), "CAN收发器\n物理总线", "#FFF2CC", fnt=body)
    rounded_box(d, (1240, 105, 1440, 275), "STM32F103CBT6\nBoot / App", "#E2F0D9", fnt=body)
    arrow(d, (350, 190), (470, 190)); arrow(d, (730, 190), (850, 190)); arrow(d, (1130, 190), (1240, 190))
    d.text((367, 150), "CAN帧", font=font(20), fill="#555555")
    rounded_box(d, (140, 445, 420, 575), "FastAPI服务\n账号与升级授权", "#FCE4D6", fnt=body)
    rounded_box(d, (540, 445, 820, 575), "MySQL数据库\n产品/设备/固件/日志", "#F2F2F2", fnt=body)
    arrow(d, (280, 445), (250, 270)); arrow(d, (420, 510), (540, 510))
    d.text((130, 345), "HTTP/JSON", font=font(20), fill="#555555")
    rounded_box(d, (1030, 425, 1265, 555), "Flash App A\n0x08008000", "#DDEBF7", fnt=body)
    rounded_box(d, (1275, 425, 1460, 555), "Flash App B\n0x08013000", "#E2F0D9", fnt=body)
    arrow(d, (1340, 275), (1180, 425)); arrow(d, (1360, 275), (1370, 425))
    d.text((1060, 620), "升级始终写入非活动槽，校验成功后切换", font=font(21), fill="#444444")
    im.save(path)


def make_flash_map(path: Path):
    im = Image.new("RGB", (1500, 980), "white")
    d = ImageDraw.Draw(im)
    d.text((60, 25), "STM32F103CBT6 128KB Flash分区", font=font(32, True), fill="#111111")
    x0, x1 = 420, 1080
    blocks = [
        ("Boot代码区", "0x08000000 - 0x08007BFF", "31KB", 150, "#D9EAF7"),
        ("Boot启动记录页", "0x08007C00 - 0x08007FFF", "1KB", 65, "#FFF2CC"),
        ("App A", "0x08008000 - 0x08012FFF", "44KB", 210, "#DDEBF7"),
        ("App B", "0x08013000 - 0x0801DFFF", "44KB", 210, "#E2F0D9"),
        ("参数与安全区", "0x0801E000 - 0x0801FFFF", "8KB", 190, "#FCE4D6"),
    ]
    y = 110
    for name, addr, size, h, fill in blocks:
        d.rectangle((x0, y, x1, y + h), fill=fill, outline="#444444", width=2)
        draw_centered(d, (x0, y, x1, y + h), f"{name}\n{addr}\n{size}", font(23, True if "App" in name else False))
        y += h
    d.text((90, 125), "低地址\n0x08000000", font=font(23), fill="#444444", align="center")
    d.text((1110, 830), "高地址\n0x08020000", font=font(23), fill="#444444", align="center")
    arrow(d, (300, 145), (300, 900), width=5)
    d.text((80, 520), "地址增长方向", font=font(23), fill="#444444")
    im.save(path)


def make_startup_flow(path: Path):
    im = Image.new("RGB", (1500, 1320), "white")
    d = ImageDraw.Draw(im)
    d.text((60, 25), "Bootloader启动与模式判定流程", font=font(32, True), fill="#111111")
    f = font(22)
    cx = 750
    boxes = [
        ((560, 90, 940, 170), "上电 / NRST复位", "#D9EAF7"),
        ((500, 230, 1000, 330), "进入Boot，初始化HAL、HSI、GPIO、CAN和AES", "#F2F2F2"),
        ((500, 390, 1000, 500), "读取启动记录并检查活动App向量表", "#F2F2F2"),
        ((500, 570, 1000, 680), "是否存在升级标志或续传状态？", "#FFF2CC"),
    ]
    for box, text, fill in boxes:
        rounded_box(d, box, text, fill, fnt=f)
    arrow(d, (cx, 170), (cx, 230)); arrow(d, (cx, 330), (cx, 390)); arrow(d, (cx, 500), (cx, 570))
    rounded_box(d, (160, 770, 620, 900), "是：留在CAN升级模式\nLED7常亮，等待上位机续传/升级", "#FCE4D6", fnt=f)
    rounded_box(d, (880, 770, 1340, 900), "否：开启8秒恢复窗口\nLED7每500ms闪一次、亮100ms", "#E2F0D9", fnt=f)
    arrow(d, (500, 625), (390, 770)); arrow(d, (1000, 625), (1110, 770))
    d.text((395, 675), "是", font=font(21, True), fill="#333333")
    d.text((1060, 675), "否", font=font(21, True), fill="#333333")
    rounded_box(d, (880, 990, 1340, 1100), "窗口内收到升级命令？", "#FFF2CC", fnt=f)
    arrow(d, (1110, 900), (1110, 990))
    rounded_box(d, (200, 1170, 610, 1270), "是：设置升级标志\n选择非活动槽", "#FCE4D6", fnt=f)
    rounded_box(d, (890, 1170, 1300, 1270), "否：校验并跳转活动App", "#E2F0D9", fnt=f)
    arrow(d, (880, 1045), (405, 1170)); arrow(d, (1110, 1100), (1100, 1170))
    d.text((650, 1080), "是", font=font(21, True), fill="#333333")
    d.text((1125, 1120), "否", font=font(21, True), fill="#333333")
    im.save(path)


def make_upgrade_flow(path: Path):
    im = Image.new("RGB", (1500, 1510), "white")
    d = ImageDraw.Draw(im)
    d.text((60, 25), "CAN安全升级流程", font=font(32, True), fill="#111111")
    steps = [
        "1. 上位机登录服务器并连接CAN硬件",
        "2. 探测Boot/App模式；App先写升级标志并复位",
        "3. Boot选择非活动槽并返回目标地址",
        "4. 上位机检查BIN/HEX向量表与目标槽是否一致",
        "5. 生成随机Nonce，AES-128-CTR加密并计算HMAC-SHA256",
        "6. 分片发送Nonce和HMAC标签",
        "7. START发送长度与CRC32；Boot恢复或创建续传记录",
        "8. DATA按16位包号传输，每帧最多4字节密文",
        "9. Boot解密后写Flash，每128包保存一次续传进度",
        "10. FINISH依次执行HMAC、CRC32和App向量表校验",
        "11. 校验成功后追加启动记录、清除升级标志并跳转新App",
    ]
    y = 90
    for i, text in enumerate(steps):
        fill = "#E8EEF5" if i < 4 else ("#FFF2CC" if i < 9 else "#E2F0D9")
        rounded_box(d, (210, y, 1290, y + 92), text, fill, fnt=font(21))
        if i != len(steps) - 1:
            arrow(d, (750, y + 92), (750, y + 126), width=3)
        y += 126
    im.save(path)


def set_run_font(run, name="宋体", size=None, bold=None, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Calibri")
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Calibri")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa):
    total = sum(widths_dxa)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total)); tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd"); tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(TABLE_INDENT_DXA)); tbl_ind.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol"); col.set(qn("w:w"), str(width)); grid.append(col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW"); tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths_dxa[idx])); tc_w.set(qn("w:type"), "dxa")
            cell.width = Inches(widths_dxa[idx] / 1440)
            set_cell_margins(cell)


def keep_with_next(paragraph):
    paragraph.paragraph_format.keep_with_next = True


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def add_table(doc, headers, rows, widths, font_size=9.2, aligns=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_geometry(table, widths)
    set_repeat_table_header(table.rows[0])
    for i, value in enumerate(headers):
        cell = table.rows[0].cells[i]
        set_cell_shading(cell, HEADER_GRAY)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0); p.paragraph_format.space_before = Pt(0)
        run = p.add_run(str(value)); set_run_font(run, "微软雅黑", font_size, True)
    for row_data in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row_data):
            cell = cells[i]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.alignment = aligns[i] if aligns else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0); p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(str(value)); set_run_font(run, "宋体", font_size)
            set_cell_margins(cell)
    set_table_geometry(table, widths)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_para(doc, text="", bold=False, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT,
             after=4, indent=True, color=BLACK):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.25
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    run = p.add_run(text)
    set_run_font(run, "宋体", size, bold, color)
    return p


def add_bullets(doc, items, level=0):
    for item in items:
        p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
        p.paragraph_format.left_indent = Cm(0.95 + level * 0.55)
        p.paragraph_format.first_line_indent = Cm(-0.45)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.2
        run = p.add_run(item); set_run_font(run, "宋体", 10.5)


def add_numbers(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.2
        run = p.add_run(item); set_run_font(run, "宋体", 10.5)


def add_code(doc, lines):
    p = doc.add_paragraph()
    set_paragraph_box(p, LIGHT_GRAY)
    p.paragraph_format.left_indent = Cm(0.1)
    p.paragraph_format.right_indent = Cm(0.1)
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.05
    run = p.add_run(lines); set_run_font(run, "Consolas", 8.7)


def add_note(doc, title, text, fill=NOTE_FILL):
    p = doc.add_paragraph()
    set_paragraph_box(p, fill)
    p.paragraph_format.left_indent = Cm(0.1)
    p.paragraph_format.right_indent = Cm(0.1)
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(title + "："); set_run_font(r, "微软雅黑", 9.5, True)
    r = p.add_run(text); set_run_font(r, "宋体", 9.5)


def set_paragraph_box(paragraph, fill):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)
    borders = OxmlElement("w:pBdr")
    for side in ("top", "left", "bottom", "right"):
        edge = OxmlElement(f"w:{side}")
        edge.set(qn("w:val"), "single")
        edge.set(qn("w:sz"), "4")
        edge.set(qn("w:space"), "4")
        edge.set(qn("w:color"), "BFBFBF")
        borders.append(edge)
    p_pr.append(borders)


def add_image(doc, path, width=6.45, alt_text=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4); p.paragraph_format.space_after = Pt(5)
    shape = p.add_run().add_picture(str(path), width=Inches(width))
    description = alt_text or path.stem
    shape._inline.docPr.set("descr", description)
    shape._inline.docPr.set("title", description)


def configure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"; normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.25
    for name, size, before, after in (
        ("Heading 1", 14, 14, 7), ("Heading 2", 12, 10, 5), ("Heading 3", 11, 7, 4)
    ):
        style = doc.styles[name]
        style.font.name = "微软雅黑"; style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.font.size = Pt(size); style.font.bold = True; style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.space_before = Pt(before); style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.keep_together = True
    for name in ("List Bullet", "List Bullet 2", "List Number"):
        style = doc.styles[name]
        style.font.name = "宋体"; style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        style.font.size = Pt(10.5)


def add_heading(doc, text, level):
    p = doc.add_paragraph(text, style=f"Heading {level}")
    keep_with_next(p)
    return p


def add_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0); p.paragraph_format.space_after = Pt(0)
    run = p.add_run("STM32F103CBT6 CAN Bootloader 系统说明文档    第 ")
    set_run_font(run, "宋体", 8.5, color=GRAY)
    fld = OxmlElement("w:fldSimple"); fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)
    run = p.add_run(" 页")
    set_run_font(run, "宋体", 8.5, color=GRAY)


def build_document():
    architecture = TMP / "architecture.png"
    flash_map = TMP / "flash_map.png"
    startup = TMP / "startup_flow.png"
    upgrade = TMP / "upgrade_flow.png"
    make_architecture(architecture)
    make_flash_map(flash_map)
    make_startup_flow(startup)
    make_upgrade_flow(upgrade)

    doc = Document()
    configure_styles(doc)
    section = doc.sections[0]
    section.page_width = Cm(21.0); section.page_height = Cm(29.7)
    section.top_margin = Cm(1.85); section.bottom_margin = Cm(1.75)
    section.left_margin = Cm(2.15); section.right_margin = Cm(2.0)
    section.header_distance = Cm(0.8); section.footer_distance = Cm(0.8)
    add_footer(section)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10); p.paragraph_format.space_after = Pt(6)
    r = p.add_run("STM32F103CBT6 CAN Bootloader 系统说明文档")
    set_run_font(r, "微软雅黑", 20, True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run("双APP分区 / 断点续传 / AES-128-CTR + HMAC-SHA256 / Python上位机")
    set_run_font(r, "微软雅黑", 10.5, color=GRAY)
    add_table(doc, ["项目", "内容", "项目", "内容"], [
        ["文档版本", "V1.0", "编制日期", "2026-08-03"],
        ["目标芯片", "STM32F103CBT6", "通信接口", "CAN 2.0A（标准帧）"],
        ["Boot版本码", "1000000（V1.0.0）", "App版本码", "1000000（V1.0.0）"],
    ], [1500, 3180, 1500, 3180], 9.2,
       [WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT])

    add_heading(doc, "1 系统架构概述", 1)
    add_heading(doc, "1.1 系统用途", 2)
    add_para(doc, "本系统是面向STM32F103CBT6的CAN在线升级方案。STM32上电后首先执行Bootloader，Bootloader根据升级标志、活动槽记录和APP合法性决定留在升级模式或跳转到应用程序。上位机通过CAN总线向Bootloader发送安全元数据和固件密文，Bootloader解密后写入非活动APP槽，只有HMAC-SHA256、CRC32和向量表校验全部通过后才切换活动槽。")
    add_bullets(doc, [
        "支持BIN、Intel HEX和IHX固件文件。",
        "支持App A/App B双分区，升级失败不影响原活动APP。",
        "支持断电、掉线后的断点续传。",
        "支持AES-128-CTR传输加密与HMAC-SHA256完整性认证。",
        "支持STM32 UID、Flash容量、硬件版本、Boot版本和App版本查询。",
        "配套Python GUI和本地FastAPI/MySQL账号、设备、固件与升级记录管理。",
    ])
    add_image(doc, architecture, alt_text="CAN Bootloader系统组成与数据通路图")
    add_note(doc, "实现边界", "当前Bootloader已实现AES/HMAC安全升级，但尚未接收和验证服务器生成的144字节授权票据；License强制校验、服务器随机Nonce与实际刷写任务绑定仍属于后续扩展。", YELLOW_FILL)

    add_heading(doc, "1.2 软件组成", 2)
    add_table(doc, ["组成", "目录", "主要职责"], [
        ["Bootloader", "Can_Boot", "启动判定、CAN协议、Flash擦写、解密验签、断点续传、A/B切换"],
        ["应用程序", "Can_App", "App A/B Target、运行状态指示、版本上报、请求进入Boot"],
        ["CAN上位机", "CanPython", "CAN适配器连接、BIN/HEX解析、加密、分包、续传和GUI"],
        ["升级服务器", "MySql", "账号、产品、设备、固件、升级任务、审计和授权票据原型"],
    ], [1600, 1900, 5860])

    add_heading(doc, "2 硬件平台", 1)
    add_heading(doc, "2.1 MCU资源", 2)
    add_table(doc, ["项目", "配置"], [
        ["MCU", "STMicroelectronics STM32F103CBT6，ARM Cortex-M3"],
        ["片上Flash", "128KB，地址0x08000000 - 0x0801FFFF，页大小1KB"],
        ["SRAM", "20KB，地址0x20000000 - 0x20004FFF"],
        ["系统时钟", "内部HSI 8MHz，PLL关闭，AHB/APB均不分频"],
        ["CAN控制器", "CAN1，普通模式，自动重发和AutoBusOff使能"],
        ["UID地址", "96位UID从0x1FFFF7E8开始读取"],
        ["Flash容量寄存器", "0x1FFFF7E0，单位KB"],
    ], [2200, 7160])
    add_heading(doc, "2.2 CAN与LED引脚", 2)
    add_table(doc, ["信号", "MCU引脚", "电平/功能"], [
        ["CAN_TXD2", "PA12", "CAN1发送，外接CAN收发器TXD"],
        ["CAN_RXD2", "PA11", "CAN1接收，外接CAN收发器RXD"],
        ["LED5", "PA8", "低电平点亮；CAN发送成功时短闪100ms，最小间隔500ms"],
        ["LED6", "PA5", "低电平点亮；收到CAN帧时短闪100ms，最小间隔500ms"],
        ["LED7", "PA9", "低电平点亮；Boot等待期闪烁，升级模式常亮"],
        ["LED14", "PA4", "高电平点亮；App模式常亮，Boot模式熄灭"],
    ], [1900, 1600, 5860])
    add_note(doc, "硬件要求", "PA11/PA12是MCU逻辑引脚，不能直接接CAN_H/CAN_L，必须经过CAN收发器，并在总线两端配置120Ω终端电阻。", RED_FILL)
    add_heading(doc, "2.3 CAN位时序", 2)
    add_para(doc, "Boot和App当前均使用HSI 8MHz作为CAN时钟，Prescaler=4、BS1=13TQ、BS2=2TQ、SJW=1TQ，一个位时间共16TQ，因此波特率为8MHz ÷ 4 ÷ 16 = 125kbit/s。GUI虽然可选择其他波特率，但必须与STM32固件配置完全一致。")

    add_heading(doc, "3 工程目录结构", 1)
    add_code(doc, """Can/
├─ Can_Boot/                  # Keil Bootloader工程
│  ├─ Core/Inc/
│  │  ├─ boot_config.h        # Flash布局、版本和设备信息配置
│  │  ├─ boot_crypto.h        # AES/SHA/HMAC接口
│  │  └─ boot_key.h           # Boot侧开发密钥（量产必须替换）
│  ├─ Core/Src/
│  │  ├─ main.c               # 启动、CAN协议、Flash、A/B和续传状态机
│  │  └─ boot_crypto.c        # AES-128-CTR、SHA256、HMAC-SHA256实现
│  └─ MDK-ARM/                # Keil工程与输出文件
├─ Can_App/                   # 应用程序工程
│  ├─ Core/Inc/app_config.h   # App A/B地址和编译槽选择
│  ├─ Core/Inc/app_version.h  # 软件版本与版本描述符
│  ├─ Core/Src/main.c         # App通信、LED、请求回Boot
│  └─ MDK-ARM/                # CAN_App_A / CAN_App_B两个Target
├─ CanPython/
│  ├─ main.py                 # GUI、CAN主机、固件解析与安全封装
│  ├─ firmware_key.hex        # 48字节开发密钥文件
│  └─ requirements.txt
└─ MySql/
   ├─ app/                    # FastAPI、SQLAlchemy、认证与票据
   ├─ account.py              # 初始化数据库和管理员维护
   ├─ run_server.py           # 本地服务入口
   └─ mysql_setup.sql         # MySQL数据库和账号初始化""")
    add_table(doc, ["关键文件", "功能说明"], [
        ["Can_Boot/Core/Src/main.c", "Boot主循环、命令处理、Flash擦写、续传、校验和跳转"],
        ["Can_Boot/Core/Src/boot_crypto.c", "AES-128、CTR模式、SHA256和HMAC-SHA256"],
        ["Can_App/Core/Inc/app_version.h", "主/次/补丁版本及Boot可扫描的版本描述符"],
        ["CanPython/main.py", "GUI、python-can后端、BIN/HEX加载、加密与CAN协议"],
        ["MySql/app/models.py", "用户、设备、固件、License、升级任务和审计模型"],
        ["MySql/app/api.py", "登录、注册、固件、设备、升级任务与审计API"],
    ], [3100, 6260])

    add_heading(doc, "4 Flash分区", 1)
    add_image(doc, flash_map, alt_text="STM32F103CBT6 128KB Flash分区图")
    add_table(doc, ["区域", "起始地址", "结束地址", "大小", "当前用途"], [
        ["Boot代码区", "0x08000000", "0x08007BFF", "0x7C00 / 31KB", "Bootloader可执行代码"],
        ["Boot记录页", "0x08007C00", "0x08007FFF", "1KB", "活动槽日志记录"],
        ["App A", "0x08008000", "0x08012FFF", "0xB000 / 44KB", "A槽应用程序"],
        ["App B", "0x08013000", "0x0801DFFF", "0xB000 / 44KB", "B槽应用程序"],
        ["安全主参数页", "0x0801E000", "0x0801E3FF", "1KB", "预留"],
        ["安全备份页", "0x0801E400", "0x0801E7FF", "1KB", "预留"],
        ["升级标志页", "0x0801E800", "0x0801EBFF", "1KB", "APP请求升级/Boot防死"],
        ["续传状态页", "0x0801EC00", "0x0801EFFF", "1KB", "镜像身份和断点进度"],
        ["记录备份页", "0x0801F000", "0x0801F3FF", "1KB", "启动记录换页掉电保护"],
        ["回滚状态页", "0x0801F400", "0x0801F7FF", "1KB", "预留"],
        ["系统参数页", "0x0801F800", "0x0801FBFF", "1KB", "预留"],
        ["保留页", "0x0801FC00", "0x0801FFFF", "1KB", "后续扩展"],
    ], [1700, 1720, 1720, 1500, 2720], 8.6)
    add_note(doc, "地址约束", "App A与App B固件必须分别按0x08008000和0x08013000链接。仅修改BIN文件名不会改变链接地址，上位机会读取复位向量并拒绝写入错误槽位。", YELLOW_FILL)

    add_heading(doc, "5 启动流程", 1)
    add_image(doc, startup, alt_text="Bootloader启动与模式判定流程图")
    add_heading(doc, "5.1 Boot入口判定", 2)
    add_numbers(doc, [
        "上电或NRST复位后从0x08000000进入Bootloader。",
        "初始化HAL、HSI时钟、GPIO、CAN1和AES上下文。",
        "从Boot记录页读取最后一条有效活动槽；若主记录无效，则读取备份页。",
        "检查活动槽向量表；若无效但另一槽有效，自动切换到另一槽并追加启动记录。",
        "检测升级标志。存在标志时恢复续传状态并留在Boot；不存在标志且活动App有效时启动8秒恢复窗口。",
        "恢复窗口内可以收到升级或立即运行App命令；超时后跳转活动App。",
    ])
    add_heading(doc, "5.2 LED状态", 2)
    add_table(doc, ["运行状态", "LED7（PA9）", "LED14（PA4）", "说明"], [
        ["Boot等待选择", "每500ms闪一次，每次亮100ms", "熄灭", "最长等待8秒"],
        ["Boot升级模式", "常亮", "熄灭", "升级标志存在或收到0x02"],
        ["App模式", "熄灭", "常亮", "App A和App B行为一致"],
    ], [2100, 2750, 1600, 2910])
    add_heading(doc, "5.3 跳转到App", 2)
    add_para(doc, "Boot跳转前再次检查向量表，然后关闭CAN通知、停止并复位CAN外设、执行HAL_DeInit、关闭SysTick、清除NVIC使能和挂起中断，设置SCB->VTOR到目标槽地址，装载App初始MSP并跳转Reset Handler。App入口重新使能全局中断并按自身槽地址设置VTOR。")

    add_heading(doc, "6 CAN通信协议", 1)
    add_heading(doc, "6.1 CAN ID分配", 2)
    add_table(doc, ["CAN ID", "方向", "用途"], [
        ["0x600", "上位机 → Boot", "Boot控制命令"],
        ["0x601", "上位机 → Boot", "固件数据帧"],
        ["0x580", "Boot → 上位机", "Boot固定8字节应答"],
        ["0x602", "上位机 → App", "App控制和信息查询"],
        ["0x581", "App → 上位机", "App应答及普通报文回传"],
    ], [1700, 2400, 5260])
    add_heading(doc, "6.2 Boot应答格式", 2)
    add_table(doc, ["字节", "字段", "说明"], [
        ["0", "Command", "原命令字"], ["1", "Status", "状态码"],
        ["2-3", "Sequence", "16位小端序号/分片编号"],
        ["4-7", "Value", "32位小端值，如地址、进度、CRC或位图"],
    ], [1300, 2100, 5960])
    add_heading(doc, "6.3 Boot命令", 2)
    add_table(doc, ["命令", "名称", "请求数据", "功能"], [
        ["0x01", "JUMP_APP", "01 A5", "不升级，运行当前有效App；如有升级标志则放弃续传"],
        ["0x02", "ENTER_UPDATE", "02 A5", "设置升级标志，选择非活动槽并进入升级模式"],
        ["0x04", "INFO", "04", "返回活动槽和本次目标地址"],
        ["0x05", "DEVICE_INFO", "05 Part", "分片读取UID、Flash、硬件/Boot/App版本"],
        ["0x10", "START", "10 SizeLE16 CRCLE32", "开始或恢复指定镜像"],
        ["0x11", "DATA", "11 SeqLE16 Len Data", "在0x601上传输1-4字节密文"],
        ["0x12", "FINISH", "12", "执行HMAC、CRC32、向量表校验并切槽"],
        ["0x13", "ABORT", "13", "取消当前传输并清除续传页"],
        ["0x14", "PROGRESS", "14", "查询下一包序号和已写字节数"],
        ["0x15", "SEC_NONCE", "15 Offset Data", "按偏移分片写入16字节Nonce"],
        ["0x16", "AUTH_TAG", "16 Offset Data", "按偏移分片写入32字节HMAC标签"],
    ], [1000, 1700, 2450, 4210], 8.4)
    add_heading(doc, "6.4 状态码", 2)
    add_table(doc, ["状态", "名称", "含义"], [
        ["0x00", "STATUS_OK", "成功"], ["0x01", "STATUS_BAD_CMD", "未知命令"],
        ["0x02", "STATUS_BAD_STATE", "当前状态不允许"], ["0x03", "STATUS_BAD_SIZE", "长度或参数范围错误"],
        ["0x04", "STATUS_FLASH", "Flash擦写失败"], ["0x05", "STATUS_SEQUENCE", "包序号错误"],
        ["0x06", "STATUS_CRC", "CRC32不一致"], ["0x07", "STATUS_NO_APP", "App向量表无效"],
        ["0x08", "STATUS_AUTH", "HMAC-SHA256认证失败"], ["0x09", "STATUS_CRYPTO", "Nonce/HMAC安全参数错误"],
    ], [1300, 2600, 5460])
    add_heading(doc, "6.5 设备信息分片", 2)
    add_table(doc, ["Part", "Value内容"], [
        ["0", "Byte0协议版本，Byte1硬件主版本，Byte2硬件次版本，Byte3 Flash容量KB"],
        ["1-3", "STM32 96位UID的三个32位字，按内存小端序组合"],
        ["4", "活动App的version_code；没有版本描述符时为0"],
        ["5", "Bootloader version_code（仅Boot响应）"],
    ], [1500, 7860])

    add_heading(doc, "7 安全升级流程", 1)
    add_image(doc, upgrade, alt_text="CAN安全升级流程图")
    add_heading(doc, "7.1 固件预检查", 2)
    add_para(doc, "上位机支持.bin、.hex和.ihx。BIN直接读取；Intel HEX会验证每条记录校验和和扩展地址，将地址空洞填充为0xFF，并要求所有数据位于单一App槽。固件长度必须为8-45056字节，起始8字节必须包含有效向量表。上位机会根据Reset Handler判断固件链接到A槽还是B槽，并与Boot返回的目标地址比较。")
    add_heading(doc, "7.2 AES-128-CTR与Nonce", 2)
    add_para(doc, "每次开始新的升级任务，上位机生成16字节随机Nonce，使用AES-128-CTR对固件进行加密。CTR模式不需要填充，密文长度与明文长度相同。Boot按固件字节偏移生成相同密钥流，在接收每个DATA帧后即时解密并将明文写入非活动槽。")
    add_heading(doc, "7.3 HMAC-SHA256认证域", 2)
    add_code(doc, "HMAC输入 = CANFW1 || TargetAddress_LE32 || ImageSize_LE32 ||\n            CRC32_LE32 || Nonce[16] || Ciphertext")
    add_para(doc, "HMAC覆盖目标地址、镜像长度、明文CRC、Nonce和全部密文，可检测密文篡改、错误槽位和元数据替换。FINISH时Boot从Flash读取明文，再用CTR重新生成密文并计算HMAC，与上位机发送的32字节标签进行常量时间比较。")
    add_heading(doc, "7.4 密钥文件", 2)
    add_table(doc, ["偏移", "长度", "用途"], [
        ["0-15", "16字节", "AES-128密钥"], ["16-47", "32字节", "HMAC-SHA256密钥"],
    ], [1800, 1800, 5760])
    add_note(doc, "安全警告", "当前工程使用开发密钥。量产时必须替换Boot中的密钥和上位机密钥文件，限制密钥文件访问，并建议开启STM32 RDP Level 1。AES/HMAC可防止未持有密钥者构造有效升级包，但固定产品密钥不能区分每台设备。", RED_FILL)

    add_heading(doc, "8 A/B双分区与升级防死", 1)
    add_heading(doc, "8.1 非活动槽写入", 2)
    add_table(doc, ["当前活动槽", "升级目标槽", "校验成功后的活动槽"], [
        ["App A", "App B", "App B"], ["App B", "App A", "App A"],
    ], [2600, 2600, 4160])
    add_para(doc, "Boot在升级开始时只擦除非活动槽，原活动槽保持不变。新镜像未通过全部校验前不追加新的活动槽记录，因此通信异常、断电、HMAC失败、CRC失败或向量表无效都不会让Boot启动半成品。")
    add_heading(doc, "8.2 启动记录日志", 2)
    add_para(doc, "Boot记录页以4字节为一条记录顺序追加。A槽使用A55A/5AA5标记组合，B槽使用相反组合。启动时扫描整页，以最后一条有效记录作为活动槽。页面写满后，先把旧活动槽写入备份页，再擦除主记录页并写入新记录，最后擦除备份页，从而降低换页过程掉电导致活动槽丢失的风险。")
    add_heading(doc, "8.3 升级标志", 2)
    add_para(doc, "App收到0x03 A5后，在0x0801E800页写入UPGRADE_MAGIC并返回应答，随后复位。Boot发现该页不是擦除态即强制留在升级模式。升级成功后Boot清除升级标志；若用户选择“不升级，运行App”，Boot同时清除续传记录和升级标志，再复位/跳转原活动App。")

    add_heading(doc, "9 断点续传机制", 1)
    add_heading(doc, "9.1 续传头", 2)
    add_table(doc, ["偏移", "字段", "长度"], [
        ["0", "RESUME_MAGIC", "4字节"], ["4", "ImageSize", "4字节"],
        ["8", "ImageCRC32", "4字节"], ["12", "TargetAddress", "4字节"],
        ["16", "Nonce", "16字节"], ["32", "Expected HMAC", "32字节"],
        ["64起", "进度记录：WrittenSize + Sequence + ~Sequence", "每条8字节"],
    ], [1400, 5800, 2160])
    add_heading(doc, "9.2 进度保存与恢复", 2)
    add_numbers(doc, [
        "首次START时擦除目标槽并写入镜像长度、CRC、目标地址、Nonce和HMAC。",
        "每成功接收128个数据包，或写到镜像末尾时，追加一条进度记录。",
        "掉电重启后，Boot验证Magic、目标地址、长度和序号反码，恢复最后一条完整记录。",
        "上位机重新发送相同Nonce、HMAC、长度和CRC，Boot返回下一包序号与已写字节数。",
        "上位机从断点继续发送，不重复擦除已经写入的Flash。",
    ])
    add_note(doc, "续传粒度", "每个DATA包最多4字节，当前每128包保存一次，因此常规掉电后最多需要重发约512字节；最后一包始终保存进度。", BLUE_GRAY)
    add_heading(doc, "9.3 ACK丢失处理", 2)
    add_para(doc, "若Boot已经写入某包但ACK丢失，上位机会重发同一包号。Boot检测到该序号等于expected_sequence-1时，仅重新返回成功应答，不重复编程Flash半字。")

    add_heading(doc, "10 固件完整性与App合法性", 1)
    add_heading(doc, "10.1 CRC32", 2)
    add_para(doc, "上位机对明文固件计算标准反射CRC32，多项式0xEDB88320，初值0xFFFFFFFF，最终异或0xFFFFFFFF。Boot在FINISH阶段对目标槽实际Flash内容重新计算，并与START中的CRC比较。")
    add_heading(doc, "10.2 向量表检查", 2)
    add_table(doc, ["检查项", "合法条件"], [
        ["初始MSP", "0x20000000 - 0x20005000，且4字节对齐"],
        ["Reset Handler Thumb位", "最低位必须为1"],
        ["Reset Handler地址", "清除Thumb位后必须位于对应44KB App槽内"],
        ["固件长度", "8 - 45056字节"],
    ], [2700, 6660])
    add_heading(doc, "10.3 App版本描述符", 2)
    add_para(doc, "App镜像包含16字节只读版本描述符：Magic APV1、version_code、version_code反码和Trailer。Boot以4字节步长扫描活动槽，只有Magic、反码和Trailer同时匹配才接受版本码。当前版本1.0.0编码为1×1000000 + 0×1000 + 0 = 1000000。")

    add_heading(doc, "11 App程序功能", 1)
    add_heading(doc, "11.1 A/B Keil Target", 2)
    add_table(doc, ["Target", "编译宏", "IROM1起始", "最大大小", "VTOR"], [
        ["CAN_App_A", "APP_SLOT_A", "0x08008000", "0xB000", "0x08008000"],
        ["CAN_App_B", "APP_SLOT_B", "0x08013000", "0xB000", "0x08013000"],
    ], [1850, 1750, 2100, 1650, 2010])
    add_para(doc, "两个Target共用同一套源代码。app_config.h根据APP_SLOT_A或APP_SLOT_B选择APP_COMPILED_SLOT和APP_VECTOR_ADDRESS，system_stm32f1xx.c及main入口按目标槽设置向量表。")
    add_heading(doc, "11.2 App CAN命令", 2)
    add_table(doc, ["命令", "功能", "应答"], [
        ["0x03 A5", "写升级标志并在应答后复位到Boot", "0x581：命令+状态"],
        ["0x04", "查询App槽位和软件版本", "8字节：槽位、协议版本、version_code"],
        ["0x05 Part", "查询UID、Flash、硬件版本和App版本", "与Boot设备信息分片格式一致"],
        ["其他标准帧", "用于通信验证，原数据回传", "0x581回传"],
    ], [1600, 4800, 2960])
    add_heading(doc, "11.3 App运行状态", 2)
    add_para(doc, "App启动后LED14常亮、LED7熄灭。CAN发送完成触发LED5事件，接收任意CAN帧触发LED6事件；主循环保证每次点亮100ms，并对同一LED设置500ms最小触发间隔，避免高频报文使LED持续常亮。")

    add_heading(doc, "12 Python上位机", 1)
    add_heading(doc, "12.1 支持的CAN硬件", 2)
    add_table(doc, ["界面名称", "python-can后端", "典型通道"], [
        ["PEAK PCAN", "pcan", "PCAN_USBBUS1...16"], ["Vector", "vector", "0...7"],
        ["Kvaser", "kvaser", "0...7"], ["CANalyst-II", "canalystii", "0...7"],
        ["SLCAN / CANable", "slcan", "COM口"], ["SocketCAN", "socketcan", "can0...can3"],
    ], [2500, 2800, 4060])
    add_heading(doc, "12.2 GUI功能", 2)
    add_bullets(doc, [
        "独立登录、注册、忘记密码界面；登录成功后才显示产品、设备、CAN和烧录主界面。",
        "读取服务器产品、设备和固件版本列表，并按STM32 UID匹配数据库设备。",
        "选择CAN硬件、通道和波特率，连接后周期查询Boot/App模式、活动槽和版本。",
        "选择BIN/HEX/IHX固件和48字节密钥文件。",
        "显示当前包/总包、已写字节、百分比和断点恢复位置。",
        "支持升级并运行App、不升级直接运行App、App复位到Boot。",
        "处理PCAN接收队列过晚/overrun提示，丢弃陈旧帧后重试。",
    ])
    add_heading(doc, "12.3 上位机升级时序", 2)
    add_numbers(doc, [
        "探测当前模式；若在App，发送0x03 A5，等待写标志应答和复位。",
        "发送0x02 A5进入升级模式，并通过0x04取得非活动槽地址。",
        "加载固件并验证其链接槽位。",
        "读取48字节密钥，生成Nonce、密文、HMAC和CRC。",
        "发送安全元数据，查询进度，发送START。",
        "从Boot返回的断点开始发送DATA，逐包验证ACK序号和已写字节数。",
        "发送FINISH，等待最长8秒完成全镜像校验和槽切换。",
        "重新查询模式，显示新App槽位和版本。",
    ])

    add_heading(doc, "13 账号、设备与固件服务器", 1)
    add_heading(doc, "13.1 技术组成", 2)
    add_table(doc, ["组件", "技术", "用途"], [
        ["HTTP服务", "FastAPI + Uvicorn", "GUI访问认证、目录和升级API"],
        ["数据访问", "SQLAlchemy + PyMySQL", "MySQL模型和事务"],
        ["密码", "Argon2id", "只保存密码哈希"],
        ["会话", "JWT Access + 随机Refresh Token", "短期访问和可撤销长期会话"],
        ["设备密钥", "AES-GCM", "使用SERVER_KEK加密后存入MySQL"],
    ], [1900, 3000, 4460])
    add_heading(doc, "13.2 数据对象", 2)
    add_bullets(doc, [
        "组织、用户、角色权限和登录会话。",
        "上位机电脑、产品、STM32设备、UID、硬件版本和独立设备密钥。",
        "固件版本、App A/B文件、SHA256、CRC32、向量值和审批状态。",
        "License、激活关系、升级任务、随机Nonce、升级计数器、升级事件和审计日志。",
    ])
    add_heading(doc, "13.3 登录、注册和密码重置", 2)
    add_table(doc, ["流程", "校验规则"], [
        ["登录", "在线校验账号与Argon2id密码；连续失败5次锁定15分钟"],
        ["注册", "用户名/邮箱唯一；密码10-128位且含大小写字母和数字；验证码10分钟有效"],
        ["忘记密码", "账号与邮箱必须匹配；验证码最多尝试5次；成功后撤销旧会话"],
        ["服务异常", "服务器或数据库不可用时GUI显示服务器断开连接"],
    ], [2100, 7260])
    add_note(doc, "开发环境验证码", "当前本地原型可通过AUTH_DEV_RETURN_CODES=true把验证码返回GUI。正式部署必须接入邮件/短信通道并设为false，同时启用HTTPS。", YELLOW_FILL)
    add_heading(doc, "13.4 服务器能力边界", 2)
    add_para(doc, "服务器已经具备固件A/B上传、审批、升级任务、Nonce、144字节HMAC授权票据和升级日志API原型；当前GUI尚未把所选设备/固件绑定到实际升级任务，Boot也尚未接收并验证该144字节票据及防重放counter。因此当前实际刷写仍使用本地48字节开发密钥流程。")

    add_heading(doc, "14 编译与配置", 1)
    add_heading(doc, "14.1 Bootloader Keil配置", 2)
    add_table(doc, ["项目", "值"], [
        ["IROM1 Start", "0x08000000"], ["IROM1 Size", "0x00007C00"],
        ["IRAM1 Start", "0x20000000"], ["IRAM1 Size", "0x00005000"],
        ["当前链接区域", "0x000041C8（16,840字节，含链接填充）"],
        ["剩余空间", "0x00003A38（14,904字节）"],
    ], [3000, 6360])
    add_heading(doc, "14.2 App版本发布", 2)
    add_numbers(doc, [
        "在app_version.h修改APP_VERSION_MAJOR、MINOR、PATCH和TEXT。",
        "分别选择CAN_App_A和CAN_App_B Target执行Rebuild。",
        "确认A的向量地址为0x08008000，B为0x08013000。",
        "将version_code登记到服务器firmware_versions，并保证version_name与发布说明一致。",
        "使用上位机选择与Boot目标槽一致的BIN或HEX进行升级。",
    ])
    add_heading(doc, "14.3 启动服务器与上位机", 2)
    add_code(doc, """cd D:\\Work\\July\\7.22\\Can\\MySql
python run_server.py

cd D:\\Work\\July\\7.22\\Can\\CanPython
python main.py""")

    add_heading(doc, "15 标准操作流程", 1)
    add_heading(doc, "15.1 首次部署", 2)
    add_numbers(doc, [
        "使用SWD烧录Can_Boot生成的Bootloader。",
        "确认CAN收发器、CAN_H/CAN_L和120Ω终端电阻连接正确。",
        "启动MySQL和FastAPI服务，确认/health返回ok。",
        "启动上位机并登录，选择与STM32一致的125kbit/s。",
        "连接后确认可读取Boot模式、UID和Flash 128KB。",
        "选择目标槽对应App固件和匹配密钥，执行升级。",
        "观察包进度、LED5/LED6收发指示以及升级完成后的LED14常亮。",
    ])
    add_heading(doc, "15.2 正常升级", 2)
    add_para(doc, "STM32处于App模式时直接点击“升级并运行App”即可。GUI会自动请求App写升级标志并复位到Boot，不需要先手动点击“App复位到Boot”。升级完成后Boot直接跳转新App，不执行额外系统复位。")
    add_heading(doc, "15.3 断电恢复", 2)
    add_para(doc, "升级过程中断电后重新上电，LED7应常亮，表示升级标志仍存在。上位机重新连接并选择同一固件和密钥后，会以相同镜像身份重新计算安全元数据并查询断点，从最近保存位置继续发送。若选择了不同固件，应先执行ABORT或由上位机自动取消旧安全参数后重新开始。")

    add_heading(doc, "16 故障排除", 1)
    add_table(doc, ["现象", "可能原因", "检查与处理"], [
        ["等待命令应答超时", "模式、CAN通道或波特率不一致", "确认STM32模式、PCAN通道、125kbit/s和CAN ID"],
        ["Bus heavy / warning", "终端、电气连接、波特率或地线异常", "检查两端120Ω、CAN_H/L、收发器供电和共地"],
        ["receive queue was read too late", "PC端队列积压", "关闭多余监听工具，减少总线负载；GUI会丢弃陈旧帧并重试"],
        ["App向量表无效", "固件链接地址错误或文件损坏", "确认使用A/B正确Target，检查前8字节向量表"],
        ["HMAC认证失败", "Boot与上位机密钥不一致或密文/元数据改变", "核对48字节密钥，重新开始升级"],
        ["CRC32失败", "写入数据不完整或固件不一致", "执行ABORT后重新升级，检查总线稳定性"],
        ["Flash擦写失败", "目标区域非擦除态、供电不稳或Flash异常", "保证稳定供电，重新擦除/升级并检查错误状态码"],
        ["版本未登记", "数据库无相同product_id与version_code", "在服务器登记版本并刷新目录，文件名不参与判断"],
        ["忘记密码无法验证", "已有账号未设置邮箱", "使用account.py set-email设置恢复邮箱"],
        ["NRST后GUI状态未更新", "状态探测正在等待或总线无响应", "等待下一次周期查询并检查CAN连接"],
    ], [2100, 3050, 4210], 8.5)

    add_heading(doc, "17 安全与可靠性注意事项", 1)
    add_bullets(doc, [
        "量产前替换开发AES/HMAC密钥，禁止把真实密钥提交到版本库。",
        "Boot与上位机密钥必须一致；更换电脑不影响算法，但电脑必须取得授权密钥。",
        "固定共享密钥无法提供真正的设备级隔离，后续应使用每设备独立密钥和服务器授权票据。",
        "AES-CTR只提供保密性，必须与HMAC-SHA256一起使用，不能跳过FINISH认证。",
        "当前方案不含ECDSA非对称签名；掌握产品HMAC密钥的一方能够生成有效升级包。",
        "Flash擦写期间必须保持供电稳定，启动记录和A/B机制只能降低而不能消除硬件故障风险。",
        "正式服务器应部署HTTPS、关闭开发验证码返回、使用独立数据库账号并保护JWT_SECRET和SERVER_KEK。",
        "每次扩展Boot功能前应检查MAP文件中的Load Region大小，并以0x7C00为上限计算剩余空间。",
    ])

    add_heading(doc, "18 当前版本与完成状态", 1)
    add_table(doc, ["模块", "版本/状态"], [
        ["目标MCU", "STM32F103CBT6，128KB Flash，20KB SRAM"],
        ["Bootloader", "version_code=1000000；0 Error / 0 Warning；剩余14,904字节"],
        ["App A / App B", "version 1.0.0；两个Keil Target均已建立并通过编译"],
        ["CAN协议", "自定义CAN 2.0A标准帧协议，125kbit/s"],
        ["安全传输", "AES-128-CTR + HMAC-SHA256 + CRC32 + 向量表检查"],
        ["可靠升级", "A/B双槽、升级标志、启动日志、备份页和断点续传"],
        ["上位机", "BIN/HEX、多个python-can后端、GUI账号/设备/版本/进度显示"],
        ["服务器", "FastAPI/MySQL本地原型；账号、设备、固件、任务和审计模型"],
        ["待扩展", "GUI任务绑定、Boot 144字节票据校验、counter防重放、License强制执行"],
    ], [2300, 7060])

    add_heading(doc, "19 总结", 1)
    add_para(doc, "本项目已经形成从STM32 Bootloader、双APP固件、CAN上位机到本地升级管理服务器的完整原型。Bootloader通过非活动槽写入、升级标志、启动记录备份和断点续传保证升级可恢复，通过AES-128-CTR、HMAC-SHA256、CRC32和向量表检查保证当前阶段的传输保密性与固件完整性。后续重点是把服务器中的设备、固件、账号和随机Nonce真正绑定到每次升级任务，并在Boot端完成授权票据与防重放计数器验证。")

    core = doc.core_properties
    core.title = "STM32F103CBT6 CAN Bootloader 系统说明文档"
    core.subject = "CAN双APP安全升级系统技术说明"
    core.author = "STM32 CAN Bootloader Project"
    core.keywords = "STM32F103CBT6,CAN,Bootloader,A/B,AES,HMAC,断点续传"
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build_document()
