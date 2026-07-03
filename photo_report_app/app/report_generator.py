from __future__ import annotations

from pathlib import Path

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from .models import PhotoRow

FONT_NAME = "MalgunGothic"
FONT_CANDIDATES = [
    ("MalgunGothic", Path(r"C:\Windows\Fonts\malgun.ttf")),
    ("MalgunGothic", Path(r"C:\Windows\Fonts\malgunbd.ttf")),
    ("AppleGothic", Path("/System/Library/Fonts/Supplemental/AppleGothic.ttf")),
    ("AppleMyungjo", Path("/System/Library/Fonts/Supplemental/AppleMyungjo.ttf")),
    ("ArialUnicode", Path("/Library/Fonts/Arial Unicode.ttf")),
    ("ArialUnicode", Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")),
    ("NotoSansCJK", Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")),
    ("NanumGothic", Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf")),
]


class FontError(RuntimeError):
    pass


def ensure_korean_font() -> None:
    global FONT_NAME
    if FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return

    for font_name, font_path in FONT_CANDIDATES:
        if font_path.exists():
            pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
            FONT_NAME = font_name
            return

    candidates = "\n".join(str(path) for _, path in FONT_CANDIDATES)
    raise FontError(f"한글 폰트를 찾을 수 없습니다. 다음 중 하나의 폰트가 필요합니다.\n{candidates}")


def generate_report_pdf(rows: list[PhotoRow], output_path: Path, client: str, item_name: str) -> None:
    ensure_korean_font()
    canvas = Canvas(str(output_path), pagesize=A4)
    width, height = A4

    draw_title_page(canvas, width, height, client, item_name)
    canvas.showPage()

    for page_start in range(0, len(rows), 6):
        page_rows = rows[page_start : page_start + 6]
        draw_items_page(canvas, width, height, page_rows)
        canvas.showPage()

    canvas.save()


def draw_title_page(canvas: Canvas, width: float, height: float, client: str, item_name: str) -> None:
    canvas.setFont(FONT_NAME, 30)
    canvas.drawCentredString(width / 2, height - 90 * mm, "사 진 대 지")

    canvas.setFont(FONT_NAME, 15)
    label_x = 55 * mm
    value_x = 90 * mm
    y = height - 128 * mm
    for label, value in (("발주처", client), ("물품명", item_name)):
        canvas.drawString(label_x, y, label)
        canvas.line(value_x, y - 2 * mm, width - 55 * mm, y - 2 * mm)
        canvas.drawString(value_x + 3 * mm, y, value or "")
        y -= 16 * mm


def draw_items_page(canvas: Canvas, width: float, height: float, rows: list[PhotoRow]) -> None:
    margin_x = 14 * mm
    margin_y = 14 * mm
    gap_x = 8 * mm
    gap_y = 8 * mm
    cell_w = (width - margin_x * 2 - gap_x) / 2
    cell_h = (height - margin_y * 2 - gap_y * 2) / 3

    for idx, row in enumerate(rows):
        col = idx % 2
        grid_row = idx // 2
        x = margin_x + col * (cell_w + gap_x)
        y = height - margin_y - (grid_row + 1) * cell_h - grid_row * gap_y
        draw_item(canvas, x, y, cell_w, cell_h, row)


def draw_item(canvas: Canvas, x: float, y: float, w: float, h: float, row: PhotoRow) -> None:
    table_h = 31 * mm
    image_h = h - table_h - 3 * mm
    image_box = (x, y + table_h + 3 * mm, w, image_h)

    canvas.setStrokeColor(colors.black)
    canvas.rect(*image_box)
    if row.photo_path and row.photo_path.exists():
        draw_image_fit(canvas, row.photo_path, *image_box)
    else:
        canvas.setFont(FONT_NAME, 11)
        canvas.drawCentredString(x + w / 2, y + table_h + 3 * mm + image_h / 2, "사진 없음")

    draw_info_table(canvas, x, y, w, table_h, row)


def draw_image_fit(canvas: Canvas, image_path: Path, x: float, y: float, w: float, h: float) -> None:
    with Image.open(image_path) as image:
        image_w, image_h = image.size
    if image_w <= 0 or image_h <= 0:
        return

    scale = min(w / image_w, h / image_h)
    draw_w = image_w * scale
    draw_h = image_h * scale
    draw_x = x + (w - draw_w) / 2
    draw_y = y + (h - draw_h) / 2
    canvas.drawImage(str(image_path), draw_x, draw_y, draw_w, draw_h, preserveAspectRatio=True, anchor="c")


def draw_info_table(canvas: Canvas, x: float, y: float, w: float, h: float, row: PhotoRow) -> None:
    label_w = 18 * mm
    row_h = h / 3
    canvas.setStrokeColor(colors.black)
    canvas.rect(x, y, w, h)
    for i in range(1, 3):
        canvas.line(x, y + row_h * i, x + w, y + row_h * i)

    serial_label_w = label_w
    serial_value_w = (w - label_w * 2) / 2
    quantity_label_w = label_w
    first_row_y = y + h - row_h
    first_dividers = [
        x + serial_label_w,
        x + serial_label_w + serial_value_w,
        x + serial_label_w + serial_value_w + quantity_label_w,
    ]
    for divider_x in first_dividers:
        canvas.line(divider_x, first_row_y, divider_x, y + h)

    canvas.line(x + label_w, y, x + label_w, first_row_y)

    canvas.setFont(FONT_NAME, 8.8)
    first_cells = [
        (x, serial_label_w, "순번"),
        (x + serial_label_w, serial_value_w, row.serial),
        (x + serial_label_w + serial_value_w, quantity_label_w, "수량"),
        (x + serial_label_w + serial_value_w + quantity_label_w, w - serial_label_w - serial_value_w - quantity_label_w, row.quantity or "1"),
    ]
    for cell_x, cell_w, text in first_cells:
        canvas.drawCentredString(cell_x + cell_w / 2, first_row_y + row_h / 2 - 3, str(text))

    labels = ["구분", "주소"]
    values = ["", row.address]
    canvas.setFont(FONT_NAME, 8.5)
    style = ParagraphStyle(
        "table-cell",
        fontName=FONT_NAME,
        fontSize=7.5,
        leading=9,
        wordWrap="CJK",
    )
    for i, (label, value) in enumerate(zip(labels, values)):
        row_y = y + h - row_h * (i + 2)
        canvas.drawCentredString(x + label_w / 2, row_y + row_h / 2 - 3, label)
        paragraph = Paragraph(escape_paragraph(str(value)), style)
        max_w = w - label_w - 4 * mm
        max_h = row_h - 2 * mm
        used_w, used_h = paragraph.wrap(max_w, max_h)
        paragraph.drawOn(canvas, x + label_w + 2 * mm, row_y + (row_h - used_h) / 2)


def escape_paragraph(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )
