from __future__ import annotations

import re
import shutil
import csv
import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pdfplumber
from PIL import Image, ImageOps

from .runtime_paths import find_bundled_poppler_bin, find_bundled_tessdata, find_bundled_tesseract


class ExtractionError(RuntimeError):
    pass


class OcrUnavailableError(ExtractionError):
    pass


TABLE_SETTINGS = {
    "vertical_strategy": "lines",
    "horizontal_strategy": "lines",
    "snap_tolerance": 3,
    "join_tolerance": 3,
    "edge_min_length": 20,
    "intersection_tolerance": 5,
}

HEADER_CANDIDATES = (
    "연번",
    "순번",
    "번호",
    "동명",
    "분리수거함 종류",
    "개수",
    "그물망",
    "설치장소(주소)",
    "설치주소",
    "주소",
    "건물명",
    "관리인",
    "연락처",
    "인수확인",
)

LAST_RAW_TABLES: list[list[list[str]]] = []
LAST_OCR_LINES: list[str] = []


@dataclass
class OcrWord:
    text: str
    x: int
    y: int
    w: int
    h: int
    line_key: tuple[int, int, int]


def find_pdf(folder: Path) -> Path | None:
    pdfs = sorted(folder.glob("*.pdf"))
    if not pdfs:
        return None
    if len(pdfs) == 1:
        return pdfs[0]
    preferred = [pdf for pdf in pdfs if "인수" in pdf.name or "확인" in pdf.name]
    return preferred[0] if preferred else pdfs[0]


def find_photo_files(folder: Path) -> dict[str, Path]:
    photos: dict[str, Path] = {}
    for path in folder.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        if path.stem.isdigit():
            photos[str(int(path.stem))] = path
    return photos


def extract_pdf_to_dataframe(pdf_path: Path, debug_folder: Path | None = None) -> pd.DataFrame:
    try:
        df = extract_with_pdfplumber(pdf_path)
    except Exception as exc:
        raise ExtractionError(f"PDF 표 추출 중 오류가 발생했습니다: {exc}") from exc

    if is_low_quality_table(df):
        if debug_folder:
            write_debug_csv(debug_folder, LAST_RAW_TABLES, df)
        try:
            df = extract_with_ocr(pdf_path)
        except ExtractionError:
            if debug_folder:
                write_debug_csv(debug_folder, LAST_RAW_TABLES, df)
            raise

    if debug_folder:
        write_debug_csv(debug_folder, LAST_RAW_TABLES, df)
    return df


def extract_with_pdfplumber(pdf_path: Path) -> pd.DataFrame:
    global LAST_RAW_TABLES
    tables: list[pd.DataFrame] = []
    LAST_RAW_TABLES = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            page_tables = page.extract_tables(table_settings=TABLE_SETTINGS) or []
            for table in page_tables:
                normalized_table = normalize_table(table)
                LAST_RAW_TABLES.append(normalized_table)
                frame = table_to_dataframe(normalized_table)
                if not frame.empty:
                    tables.append(frame)

    if tables:
        return pd.concat(tables, ignore_index=True)
    return pd.DataFrame()


def table_to_dataframe(table: list[list[object]]) -> pd.DataFrame:
    rows = normalize_table(table)
    if len(rows) < 2:
        return pd.DataFrame()

    header_idx = find_header_row_index(rows)
    if header_idx is None:
        return pd.DataFrame()

    headers = make_unique_headers(rows[header_idx])
    data_rows = rows[header_idx + 1 :]
    data_rows = [row[: len(headers)] + [""] * max(0, len(headers) - len(row)) for row in data_rows]
    return pd.DataFrame(data_rows, columns=headers)


def normalize_table(table: list[list[object]]) -> list[list[str]]:
    return [[clean_text(cell) for cell in row] for row in table if any(clean_text(cell) for cell in row)]


def find_header_row_index(rows: list[list[str]]) -> int | None:
    normalized_candidates = [normalize_header_text(candidate) for candidate in HEADER_CANDIDATES]
    best_idx: int | None = None
    best_score = -1
    for idx, row in enumerate(rows[:8]):
        score = 0
        for cell in row:
            normalized_cell = normalize_header_text(cell)
            if not normalized_cell:
                continue
            if any(candidate in normalized_cell or normalized_cell in candidate for candidate in normalized_candidates):
                score += 1
        if score > best_score:
            best_idx = idx
            best_score = score
    return best_idx if best_score >= 2 else None


def normalize_header_text(value: object) -> str:
    return re.sub(r"\s+", "", "" if value is None else str(value).strip())


def make_unique_headers(headers: list[str]) -> list[str]:
    result: list[str] = []
    counts: dict[str, int] = {}
    for idx, header in enumerate(headers):
        name = clean_text(header) or f"컬럼{idx + 1}"
        counts[name] = counts.get(name, 0) + 1
        if counts[name] > 1:
            name = f"{name}_{counts[name]}"
        result.append(name)
    return result


def clean_text(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()


def extract_text_rows(pdf_path: Path) -> list[dict[str, str]]:
    """Debug-only line parser. It is not used by the default PDF table path."""
    rows: list[dict[str, str]] = []
    pattern = re.compile(r"^\s*(\d+)\s+(.+?)\s*$")
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                match = pattern.match(line)
                if match:
                    rows.append({"순번": match.group(1), "주소": match.group(2), "수량": "1"})
    return rows


def is_low_quality_table(df: pd.DataFrame) -> bool:
    if df.empty:
        return True
    if len(df.columns) < 2 or len(df) < 1:
        return True
    non_empty_ratio = float((df.astype(str).apply(lambda column: column.str.strip() != "")).sum().sum()) / (
        max(1, len(df.index) * len(df.columns))
    )
    header_text = " ".join(str(column) for column in df.columns)
    has_required_hint = any(
        keyword in header_text
        for keyword in (
            "순번",
            "연번",
            "번호",
            "No",
            "NO",
            "no",
            "주소",
            "설치주소",
            "설치장소",
            "설치 장소",
            "설치위치",
            "위치",
            "배출장소",
            "설치 정보",
            "설치정보",
        )
    )
    return non_empty_ratio < 0.25 or not has_required_hint


def write_debug_csv(debug_folder: Path, raw_tables: list[list[list[str]]], extracted_df: pd.DataFrame) -> None:
    debug_folder.mkdir(parents=True, exist_ok=True)
    debug_path = debug_folder / "extracted_tables_debug.csv"
    with debug_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["SECTION", "table_index", "row_index", "col_index", "value"])
        for table_index, table in enumerate(raw_tables, start=1):
            for row_index, row in enumerate(table, start=1):
                for col_index, value in enumerate(row, start=1):
                    writer.writerow(["RAW_TABLE", table_index, row_index, col_index, value])

        writer.writerow([])
        writer.writerow(["SECTION", *[str(column) for column in extracted_df.columns]])
        for _, row in extracted_df.iterrows():
            writer.writerow(["EXTRACTED_DF", *[row.get(column, "") for column in extracted_df.columns]])

        if LAST_OCR_LINES:
            writer.writerow([])
            writer.writerow(["SECTION", "line_index", "text"])
            for idx, line in enumerate(LAST_OCR_LINES, start=1):
                writer.writerow(["OCR_TEXT_LINE", idx, line])


def append_cleaned_debug(debug_folder: Path, rows: list[object]) -> None:
    debug_folder.mkdir(parents=True, exist_ok=True)
    debug_path = debug_folder / "extracted_tables_debug.csv"
    with debug_path.open("a", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow([])
        writer.writerow(["SECTION", "순번", "수량", "주소", "사진파일"])
        for row in rows:
            photo_path = getattr(row, "photo_path", None)
            writer.writerow(
                [
                    "CLEANED_ROWS",
                    getattr(row, "serial", ""),
                    getattr(row, "quantity", ""),
                    getattr(row, "address", ""),
                    str(photo_path) if photo_path else "",
                ]
            )


def ocr_available() -> bool:
    if find_bundled_tesseract() or shutil.which("tesseract"):
        return True
    try:
        import pytesseract

        return bool(pytesseract.get_tesseract_version())
    except Exception:
        return False


def extract_with_ocr(pdf_path: Path) -> pd.DataFrame:
    global LAST_OCR_LINES
    LAST_OCR_LINES = []

    if not ocr_available():
        raise OcrUnavailableError("OCR 엔진이 설치되어 있지 않아 스캔 PDF는 처리할 수 없습니다.")

    try:
        from pdf2image import convert_from_path
        import pytesseract
        from pytesseract import Output
    except Exception as exc:
        raise OcrUnavailableError("OCR에 필요한 라이브러리를 불러올 수 없습니다.") from exc

    tesseract_path = find_bundled_tesseract()
    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = str(tesseract_path)

    tessdata_path = find_bundled_tessdata()
    if tessdata_path:
        os.environ["TESSDATA_PREFIX"] = str(tessdata_path)

    poppler_bin = find_bundled_poppler_bin()

    try:
        images = convert_from_path(str(pdf_path), dpi=300, poppler_path=str(poppler_bin) if poppler_bin else None)
    except Exception as exc:
        raise ExtractionError(f"PDF를 OCR 이미지로 변환하지 못했습니다: {exc}") from exc

    all_rows: list[dict[str, str]] = []
    for image in images:
        page_rows = extract_grid_ocr_rows(image, pytesseract)
        if page_rows:
            all_rows.extend(page_rows)
            continue

        data = pytesseract.image_to_data(image, lang="kor+eng", output_type=Output.DICT, config="--psm 6")
        words = ocr_data_to_words(data)
        lines = words_to_lines(words)
        LAST_OCR_LINES.extend(lines)
        page_rows = parse_ocr_table_words(words)
        if not page_rows:
            page_rows = parse_ocr_text_lines(lines)
        all_rows.extend(fill_nearby_merged_addresses(page_rows))

    if not all_rows:
        raise ExtractionError("OCR을 실행했지만 인식 가능한 행을 찾지 못했습니다.")
    return pd.DataFrame(all_rows)


def extract_grid_ocr_rows(image: Image.Image, pytesseract_module: object) -> list[dict[str, str]]:
    import numpy as np

    gray = image.convert("L")
    arr = np.array(gray)
    dark = arr < 140
    height, width = arr.shape

    vertical_lines = detect_line_centers(dark.sum(axis=0), height * 0.18, gap=6)
    vertical_lines = [x for x in vertical_lines if width * 0.02 < x < width * 0.98]
    if len(vertical_lines) < 7:
        return []

    serial_left, serial_right = vertical_lines[0], vertical_lines[1]
    serial_band = dark[:, serial_left:serial_right]
    horizontal_lines = detect_line_centers(serial_band.sum(axis=1), serial_band.shape[1] * 0.55, gap=6)
    horizontal_lines = [y for y in horizontal_lines if y > height * 0.12]
    if len(horizontal_lines) < 4:
        return []

    header_idx = find_grid_header_index(image, vertical_lines, horizontal_lines, pytesseract_module)
    data_start = header_idx + 1
    row_heights = [
        horizontal_lines[idx + 1] - horizontal_lines[idx]
        for idx in range(data_start, min(len(horizontal_lines) - 1, data_start + 5))
    ]
    normal_height = sorted(row_heights)[len(row_heights) // 2] if row_heights else 0

    rows: list[dict[str, str]] = []
    expected_serial = 1
    for row_idx in range(data_start, len(horizontal_lines) - 1):
        y1, y2 = horizontal_lines[row_idx], horizontal_lines[row_idx + 1]
        row_height = y2 - y1
        if normal_height and row_height < normal_height * 0.55 and rows:
            break

        serial_text = ocr_grid_cell(image, vertical_lines, horizontal_lines, row_idx, 0, pytesseract_module, digits_only=True)
        quantity_text = ocr_grid_cell(image, vertical_lines, horizontal_lines, row_idx, 3, pytesseract_module, digits_only=True)
        address_text = ocr_grid_cell(image, vertical_lines, horizontal_lines, row_idx, 5, pytesseract_module)

        serial = normalize_ocr_digits(serial_text)
        if not re.fullmatch(r"\d{1,3}", serial) or serial.startswith("0") or int(serial) != expected_serial:
            serial = str(expected_serial)
        quantity = normalize_ocr_digits(quantity_text)
        if not re.fullmatch(r"\d{1,3}", quantity) or quantity.startswith("0"):
            quantity = "1"

        address = clean_ocr_address(address_text)
        if not address and not quantity_text and row_height < normal_height * 0.75:
            break
        rows.append({"순번": serial, "수량": quantity, "주소": address})
        expected_serial += 1

    return fill_nearby_merged_addresses(trim_trailing_empty_ocr_rows(rows))


def detect_line_centers(projection: object, threshold: float, gap: int) -> list[int]:
    import numpy as np

    indexes = list(map(int, np.where(projection > threshold)[0]))
    if not indexes:
        return []
    groups: list[tuple[int, int]] = []
    start = prev = indexes[0]
    for value in indexes[1:]:
        if value - prev <= gap:
            prev = value
        else:
            groups.append((start, prev))
            start = prev = value
    groups.append((start, prev))
    return [(start + end) // 2 for start, end in groups]


def find_grid_header_index(
    image: Image.Image,
    vertical_lines: list[int],
    horizontal_lines: list[int],
    pytesseract_module: object,
) -> int:
    best_idx = 0
    best_score = -1
    for idx in range(0, min(3, len(horizontal_lines) - 1)):
        text = " ".join(
            ocr_grid_cell(image, vertical_lines, horizontal_lines, idx, col, pytesseract_module)
            for col in range(min(7, len(vertical_lines) - 1))
        )
        normalized = normalize_header_text(text)
        score = sum(1 for keyword in ("연번", "동명", "개수", "설치장소", "주소", "관리인", "연락처") if keyword in normalized)
        if score > best_score:
            best_idx = idx
            best_score = score
    return best_idx


def ocr_grid_cell(
    image: Image.Image,
    vertical_lines: list[int],
    horizontal_lines: list[int],
    row_idx: int,
    col_idx: int,
    pytesseract_module: object,
    digits_only: bool = False,
) -> str:
    if col_idx + 1 >= len(vertical_lines) or row_idx + 1 >= len(horizontal_lines):
        return ""
    x1, x2 = vertical_lines[col_idx], vertical_lines[col_idx + 1]
    y1, y2 = horizontal_lines[row_idx], horizontal_lines[row_idx + 1]
    margin = 10
    crop = image.crop((x1 + margin, y1 + margin, x2 - margin, y2 - margin)).convert("L")
    crop = ImageOps.autocontrast(crop)
    if digits_only:
        config = "--psm 7 -c tessedit_char_whitelist=0123456789"
        lang = "eng"
    else:
        config = "--psm 7"
        lang = "kor+eng"
    text = pytesseract_module.image_to_string(crop, lang=lang, config=config)
    return clean_text(text)


def clean_ocr_address(value: str) -> str:
    text = clean_text(value)
    text = re.sub(r"(?:010|011|016|017|018|019|02|0\d{2})[-.\s]?\d{3,4}[-.\s]?\d{4}", "", text)
    text = clean_text(text)
    replacements = {
        "범어전로": "범어천로",
        "만존동": "만촌동",
        "정호로": "청호로",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    if re.fullmatch(r"[\d\s\-().=|]+", text or ""):
        return ""
    if len(text) <= 1:
        return ""
    return text


def trim_trailing_empty_ocr_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    result = rows[:]
    while result and not clean_text(result[-1].get("주소", "")):
        result.pop()
    return result


def ocr_data_to_words(data: dict[str, list[object]]) -> list[OcrWord]:
    words: list[OcrWord] = []
    count = len(data.get("text", []))
    for idx in range(count):
        text = clean_text(data["text"][idx])
        if not text:
            continue
        try:
            confidence = float(data.get("conf", ["-1"])[idx])
        except (TypeError, ValueError):
            confidence = -1
        if confidence >= 0 and confidence < 25:
            continue
        line_key = (
            int(data.get("block_num", [0])[idx]),
            int(data.get("par_num", [0])[idx]),
            int(data.get("line_num", [0])[idx]),
        )
        words.append(
            OcrWord(
                text=text,
                x=int(data.get("left", [0])[idx]),
                y=int(data.get("top", [0])[idx]),
                w=int(data.get("width", [0])[idx]),
                h=int(data.get("height", [0])[idx]),
                line_key=line_key,
            )
        )
    return words


def words_to_lines(words: list[OcrWord]) -> list[str]:
    grouped: dict[tuple[int, int, int], list[OcrWord]] = {}
    for word in words:
        grouped.setdefault(word.line_key, []).append(word)
    lines: list[tuple[int, str]] = []
    for line_words in grouped.values():
        sorted_words = sorted(line_words, key=lambda word: word.x)
        lines.append((min(word.y for word in sorted_words), clean_text(" ".join(word.text for word in sorted_words))))
    return [line for _, line in sorted(lines, key=lambda item: item[0]) if line]


def parse_ocr_table_words(words: list[OcrWord]) -> list[dict[str, str]]:
    if not words:
        return []

    page_width = max(word.x + word.w for word in words)
    lines_by_key: dict[tuple[int, int, int], list[OcrWord]] = {}
    for word in words:
        lines_by_key.setdefault(word.line_key, []).append(word)

    header_words = find_ocr_header_words(lines_by_key)
    header_y = min((word.y for word in header_words), default=0)
    serial_x = find_header_x(header_words, ("연번", "순번", "번호", "No", "NO", "no")) if header_words else None
    quantity_x = find_header_x(header_words, ("개수", "수량", "설치수량")) if header_words else None
    address_x = find_header_x(header_words, ("설치장소", "설치주소", "주소")) if header_words else None
    stop_x = find_header_x(header_words, ("관리인", "연락처", "전화", "인수확인")) if header_words else None

    serial_x = serial_x if serial_x is not None else int(page_width * 0.045)
    quantity_x = quantity_x if quantity_x is not None else int(page_width * 0.31)
    address_x = address_x if address_x is not None else int(page_width * 0.44)
    stop_x = stop_x if stop_x is not None else int(page_width * 0.66)

    serial_words = find_serial_words(words, serial_x, header_y, page_width)
    if not serial_words:
        return []

    row_bands = make_row_bands(serial_words)
    rows: list[dict[str, str]] = []
    for serial_word, top, bottom in row_bands:
        row_words = [
            word
            for word in words
            if top <= word.y + word.h / 2 <= bottom and word.y > header_y + 8
        ]
        serial = normalize_ocr_digits(serial_word.text)
        quantity = pick_quantity_from_words(row_words, quantity_x)
        address = pick_address_from_words(row_words, address_x, stop_x)
        rows.append({"순번": serial, "수량": quantity or "1", "주소": address})
    return rows


def find_serial_words(words: list[OcrWord], serial_x: int, header_y: int, page_width: int) -> list[OcrWord]:
    candidates: list[OcrWord] = []
    for word in words:
        text = normalize_ocr_digits(word.text)
        if not re.fullmatch(r"\d{1,3}", text) or text.startswith("0"):
            continue
        if word.y <= header_y + 8:
            continue
        if word.x > page_width * 0.18:
            continue
        if abs(word.x - serial_x) > max(80, page_width * 0.08):
            continue
        candidates.append(word)

    unique: list[OcrWord] = []
    seen: set[str] = set()
    for word in sorted(candidates, key=lambda item: (item.y, item.x)):
        serial = str(int(normalize_ocr_digits(word.text)))
        if serial in seen:
            continue
        seen.add(serial)
        unique.append(word)
    return unique


def make_row_bands(serial_words: list[OcrWord]) -> list[tuple[OcrWord, float, float]]:
    sorted_words = sorted(serial_words, key=lambda word: word.y + word.h / 2)
    centers = [word.y + word.h / 2 for word in sorted_words]
    bands: list[tuple[OcrWord, float, float]] = []
    for idx, word in enumerate(sorted_words):
        if idx == 0:
            top = centers[idx] - max(35, (centers[idx + 1] - centers[idx]) / 2 if len(centers) > 1 else 45)
        else:
            top = (centers[idx - 1] + centers[idx]) / 2
        if idx == len(centers) - 1:
            bottom = centers[idx] + max(35, (centers[idx] - centers[idx - 1]) / 2 if len(centers) > 1 else 45)
        else:
            bottom = (centers[idx] + centers[idx + 1]) / 2
        bands.append((word, top, bottom))
    return bands


def find_ocr_header_words(lines_by_key: dict[tuple[int, int, int], list[OcrWord]]) -> list[OcrWord]:
    best_words: list[OcrWord] = []
    best_score = 0
    header_patterns = ("연번", "순번", "번호", "개수", "수량", "설치장소", "설치주소", "주소", "관리인", "연락처", "인수확인")
    for line_words in lines_by_key.values():
        line_text = normalize_header_text("".join(word.text for word in line_words))
        score = sum(1 for pattern in header_patterns if normalize_header_text(pattern) in line_text)
        if score > best_score:
            best_score = score
            best_words = line_words
    return best_words if best_score >= 2 else []


def find_header_x(words: list[OcrWord], patterns: tuple[str, ...]) -> int | None:
    normalized_patterns = tuple(normalize_header_text(pattern) for pattern in patterns)
    for word in sorted(words, key=lambda item: item.x):
        normalized = normalize_header_text(word.text)
        if any(pattern in normalized or normalized in pattern for pattern in normalized_patterns):
            return word.x
    return None


def pick_serial_from_words(words: list[OcrWord], serial_x: int) -> str:
    candidates = sorted(words, key=lambda word: abs(word.x - serial_x))
    for word in candidates[:3]:
        text = normalize_ocr_digits(word.text)
        if re.fullmatch(r"\d{1,3}", text) and not text.startswith("0"):
            return str(int(text))
    first_text = normalize_ocr_digits(words[0].text)
    if re.fullmatch(r"\d{1,3}", first_text) and not first_text.startswith("0"):
        return str(int(first_text))
    return ""


def pick_quantity_from_words(words: list[OcrWord], quantity_x: int | None) -> str:
    if quantity_x is None:
        return "1"
    for word in sorted(words, key=lambda item: abs(item.x - quantity_x))[:4]:
        text = normalize_ocr_digits(word.text)
        if re.fullmatch(r"\d{1,3}", text) and not text.startswith("0"):
            return str(int(text))
    return "1"


def pick_address_from_words(words: list[OcrWord], address_x: int, stop_x: int | None) -> str:
    address_words = [
        word.text
        for word in words
        if word.x >= address_x - 15 and (stop_x is None or word.x < stop_x - 10)
    ]
    text = clean_text(" ".join(address_words))
    text = re.sub(r"(?:010|011|016|017|018|019|02|0\d{2})[-.\s]?\d{3,4}[-.\s]?\d{4}", "", text)
    return clean_text(text)


def fill_nearby_merged_addresses(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    if not rows:
        return rows
    result = [row.copy() for row in rows]
    original_has_address = [bool(clean_text(row.get("주소", ""))) for row in result]
    anchor_indexes = [idx for idx, has_address in enumerate(original_has_address) if has_address]

    # Merged cells often OCR the address near the visual center of the merged block.
    # Claim the empty row above and below that centered address before generic filling.
    for idx in anchor_indexes:
        has_blank_above = idx > 0 and not original_has_address[idx - 1]
        has_blank_below = idx + 1 < len(result) and not original_has_address[idx + 1]
        if has_blank_above and has_blank_below:
            address = result[idx]["주소"]
            result[idx - 1]["주소"] = address
            result[idx + 1]["주소"] = address

    for idx in anchor_indexes:
        address = result[idx]["주소"]
        for pos in range(idx - 1, max(-1, idx - 3), -1):
            if clean_text(result[pos].get("주소", "")):
                break
            result[pos]["주소"] = address
    for idx in anchor_indexes:
        address = result[idx]["주소"]
        for pos in range(idx + 1, min(len(result), idx + 3)):
            if clean_text(result[pos].get("주소", "")):
                break
            result[pos]["주소"] = address
    return result


def parse_ocr_text_lines(lines: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in lines:
        if any(keyword in line for keyword in ("연번", "순번", "번호", "관리인", "연락처", "인수확인")):
            continue
        tokens = line.split()
        if not tokens:
            continue
        serial_idx = next(
            (
                idx
                for idx, token in enumerate(tokens[:4])
                if re.fullmatch(r"\d{1,3}", normalize_ocr_digits(token))
                and not normalize_ocr_digits(token).startswith("0")
            ),
            None,
        )
        if serial_idx is None:
            continue
        serial = str(int(normalize_ocr_digits(tokens[serial_idx])))
        rest = tokens[serial_idx + 1 :]
        quantity = "1"
        if rest and re.fullmatch(r"\d{1,3}", normalize_ocr_digits(rest[0])) and not normalize_ocr_digits(rest[0]).startswith("0"):
            quantity = str(int(normalize_ocr_digits(rest[0])))
            rest = rest[1:]
        address = clean_text(" ".join(rest))
        address = re.sub(r"(?:010|011|016|017|018|019|02|0\d{2})[-.\s]?\d{3,4}[-.\s]?\d{4}", "", address)
        rows.append({"순번": serial, "수량": quantity, "주소": clean_text(address)})
    return rows


def normalize_ocr_digits(value: str) -> str:
    text = value.strip()
    translate = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1"})
    return text.translate(translate).strip(".,:;()[]{}")
