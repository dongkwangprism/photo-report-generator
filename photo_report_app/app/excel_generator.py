from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image as PillowImage

from .models import PhotoRow


class ExcelReportError(RuntimeError):
    pass


ITEM_COLUMNS = [
    (2, 5),   # B:E
    (7, 10),  # G:J
    (13, 16), # M:P
    (18, 21), # R:U
]
ITEM_ROW_STARTS = [2, 8, 14]


def generate_report_xlsx(rows: list[PhotoRow], output_path: Path, client: str, item_name: str) -> None:
    workbook = Workbook()
    cover = workbook.active
    cover.title = "사진대지표지"
    draw_cover_sheet(cover, client, item_name)

    for page_start in range(0, len(rows), 12):
        page_rows = rows[page_start : page_start + 12]
        sheet_name = f"{page_start + 1}~{page_start + len(page_rows)}"
        sheet = workbook.create_sheet(sheet_name)
        draw_photo_sheet(sheet, page_rows)

    if len(rows) == 0:
        sheet = workbook.create_sheet("1~12")
        draw_photo_sheet(sheet, [])

    workbook.save(output_path)


def draw_cover_sheet(sheet, client: str, item_name: str) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.orientation = "portrait"
    sheet.page_margins.left = 0.25
    sheet.page_margins.right = 0.25
    sheet.page_margins.top = 0.3
    sheet.page_margins.bottom = 0.3

    for col in range(1, 8):
        sheet.column_dimensions[get_column_letter(col)].width = 13
    for row in range(1, 40):
        sheet.row_dimensions[row].height = 18

    sheet.merge_cells("A8:G11")
    title = sheet["A8"]
    title.value = "사  진  대  지"
    title.font = Font(name="AppleGothic", size=28, bold=True)
    title.alignment = Alignment(horizontal="center", vertical="center")

    fields = [("발주처", client), ("물품명", item_name)]
    thin = Side(style="thin", color="000000")
    for idx, (label, value) in enumerate(fields, start=22):
        sheet.merge_cells(start_row=idx, start_column=2, end_row=idx, end_column=3)
        sheet.merge_cells(start_row=idx, start_column=4, end_row=idx, end_column=7)
        sheet.cell(idx, 2).value = label
        sheet.cell(idx, 2).font = Font(name="AppleGothic", size=14, bold=True)
        sheet.cell(idx, 2).alignment = Alignment(horizontal="center", vertical="center")
        sheet.cell(idx, 4).value = value
        sheet.cell(idx, 4).font = Font(name="AppleGothic", size=14)
        sheet.cell(idx, 4).alignment = Alignment(horizontal="left", vertical="center")
        for col in range(2, 8):
            sheet.cell(idx, col).border = Border(bottom=thin)


def draw_photo_sheet(sheet, rows: list[PhotoRow]) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.orientation = "portrait"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_margins.left = 0.2
    sheet.page_margins.right = 0.0
    sheet.page_margins.top = 0.0
    sheet.page_margins.bottom = 0.0

    setup_photo_sheet_dimensions(sheet)
    for idx in range(12):
        row = rows[idx] if idx < len(rows) else None
        grid_row = idx // 4
        grid_col = idx % 4
        start_col, end_col = ITEM_COLUMNS[grid_col]
        start_row = ITEM_ROW_STARTS[grid_row]
        draw_item_block(sheet, start_row, start_col, end_col, row)


def setup_photo_sheet_dimensions(sheet) -> None:
    widths = {
        "A": 1.1,
        "B": 8.9, "C": 10.6, "D": 8.9, "E": 10.6, "F": 1.4,
        "G": 8.9, "H": 10.6, "I": 8.9, "J": 10.6, "K": 1.1, "L": 1.1,
        "M": 8.9, "N": 10.6, "O": 8.9, "P": 10.6, "Q": 1.4,
        "R": 8.9, "S": 10.6, "T": 8.9, "U": 10.6, "V": 1.1,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    for row in (1, 7, 13, 19):
        sheet.row_dimensions[row].height = 9.75
    for row in (2, 8, 14):
        sheet.row_dimensions[row].height = 163.5
    for row in (3, 4, 5, 9, 10, 11, 15, 16, 17):
        sheet.row_dimensions[row].height = 18
    for row in (6, 12, 18):
        sheet.row_dimensions[row].height = 0
        sheet.row_dimensions[row].hidden = True


def draw_item_block(sheet, start_row: int, start_col: int, end_col: int, row: PhotoRow | None) -> None:
    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    label_fill = PatternFill("solid", fgColor="F2F2F2")

    sheet.merge_cells(start_row=start_row, start_column=start_col, end_row=start_row, end_column=end_col)
    for row_offset in range(2, 4):
        value_start = start_col + 1
        sheet.merge_cells(
            start_row=start_row + row_offset,
            start_column=value_start,
            end_row=start_row + row_offset,
            end_column=end_col,
        )

    for r in range(start_row, start_row + 4):
        for c in range(start_col, end_col + 1):
            cell = sheet.cell(r, c)
            cell.border = border
            cell.font = Font(name="AppleGothic", size=9)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    if row:
        first_row_values = ["순번", row.serial, "수량", row.quantity or "1"]
        for offset, value in enumerate(first_row_values):
            cell = sheet.cell(start_row + 1, start_col + offset)
            cell.value = value
            cell.font = Font(name="AppleGothic", size=9, bold=offset in (0, 2))
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            if offset in (0, 2):
                cell.fill = label_fill

        labels = ["구분", "주소"]
        values = ["", row.address]
        for idx, (label, value) in enumerate(zip(labels, values), start=2):
            label_cell = sheet.cell(start_row + idx, start_col)
            value_cell = sheet.cell(start_row + idx, start_col + 1)
            label_cell.value = label
            label_cell.fill = label_fill
            label_cell.font = Font(name="AppleGothic", size=9, bold=True)
            value_cell.value = value
            value_cell.font = Font(name="AppleGothic", size=8 if label == "주소" else 9)
            value_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        if row.photo_path and row.photo_path.exists():
            add_fitted_image(sheet, row.photo_path, start_row, start_col)


def add_fitted_image(sheet, image_path: Path, start_row: int, start_col: int) -> None:
    try:
        with PillowImage.open(image_path) as image:
            source_w, source_h = image.size
    except Exception as exc:
        raise ExcelReportError(f"이미지 파일을 열 수 없습니다: {image_path}") from exc

    max_w = 245
    max_h = 150
    scale = min(max_w / source_w, max_h / source_h)
    excel_image = ExcelImage(str(image_path))
    excel_image.width = int(source_w * scale)
    excel_image.height = int(source_h * scale)
    excel_image.anchor = f"{get_column_letter(start_col)}{start_row}"
    sheet.add_image(excel_image)
