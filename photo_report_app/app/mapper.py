from __future__ import annotations

import re
from typing import Iterable

import pandas as pd
from rapidfuzz import fuzz

from .models import MappingResult, PhotoRow


SERIAL_CANDIDATES = ["순번", "연번", "번호", "No", "NO", "no"]
QUANTITY_CANDIDATES = ["개수", "수량", "설치수량"]
ADDRESS_CANDIDATES = [
    "설치장소(주소)",
    "설치주소",
    "설치장소",
    "주소",
]
BUILDING_CANDIDATES = ["건물명", "건물 명", "아파트명", "단지명", "시설명", "장소명", "상호명"]
ADDRESS_EXCLUDE_KEYWORDS = ["연락처", "전화", "관리인", "인수확인"]
SERIAL_EXCLUDE_KEYWORDS = ["연락처", "전화", "관리인", "인수확인", "주소", "설치장소", "설치주소"]
PHONE_PATTERN = re.compile(r"(?:010|011|016|017|018|019|02|0\d{2})[-.\s]?\d{3,4}[-.\s]?\d{4}")

REVIEW_THRESHOLD = 78.0
REQUIRED_THRESHOLD = 55.0


def normalize_header(value: object) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", "", text.strip())
    return text


def score_column(column_name: str, candidates: Iterable[str]) -> float:
    normalized = normalize_header(column_name)
    if not normalized:
        return 0.0
    return max(fuzz.WRatio(normalized, normalize_header(candidate)) for candidate in candidates)


def is_excluded_column(column_name: str, exclude_keywords: Iterable[str]) -> bool:
    normalized = normalize_header(column_name)
    return any(normalize_header(keyword) in normalized for keyword in exclude_keywords)


def find_best_column(
    columns: Iterable[str],
    candidates: Iterable[str],
    exclude_keywords: Iterable[str] = (),
) -> tuple[str | None, float]:
    best_col: str | None = None
    best_score = 0.0
    for column in columns:
        if is_excluded_column(column, exclude_keywords):
            continue
        score = score_column(column, candidates)
        if score > best_score:
            best_col = str(column)
            best_score = float(score)
    return best_col, best_score


def auto_map_columns(df: pd.DataFrame) -> MappingResult:
    columns = [str(column) for column in df.columns]
    serial_col, serial_score = find_best_column(columns, SERIAL_CANDIDATES, SERIAL_EXCLUDE_KEYWORDS)
    quantity_col, quantity_score = find_best_column(columns, QUANTITY_CANDIDATES)
    address_col, address_score = find_best_column(columns, ADDRESS_CANDIDATES, ADDRESS_EXCLUDE_KEYWORDS)
    building_col, building_score = find_best_column(columns, BUILDING_CANDIDATES)

    if serial_score < REQUIRED_THRESHOLD:
        serial_col = None
    if quantity_score < REQUIRED_THRESHOLD:
        quantity_col = None
    if address_score < REQUIRED_THRESHOLD:
        address_col = None
    if building_score < REQUIRED_THRESHOLD:
        building_col = None

    needs_review = (
        serial_col is None
        or address_col is None
        or serial_score < REVIEW_THRESHOLD
        or address_score < REVIEW_THRESHOLD
        or (quantity_col is not None and quantity_score < REVIEW_THRESHOLD)
        or (building_col is not None and building_score < REVIEW_THRESHOLD)
    )

    return MappingResult(
        serial_col=serial_col,
        quantity_col=quantity_col,
        address_col=address_col,
        building_col=building_col,
        scores={
            "순번": serial_score,
            "수량": quantity_score,
            "주소": address_score,
            "건물명": building_score,
        },
        needs_review=needs_review,
    )


def clean_cell(value: object) -> str:
    if value is None:
        return ""
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return re.sub(r"\s+", " ", text)


def clean_serial(value: object) -> str:
    text = clean_cell(value)
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    if not re.fullmatch(r"\d{1,3}", text):
        return ""
    if text.startswith("0"):
        return ""
    return str(int(text))


def clean_quantity(value: object) -> str:
    text = clean_cell(value)
    if not text:
        return "1"
    match = re.search(r"\d{1,3}", text)
    if not match:
        return "1"
    number = int(match.group(0))
    return str(number) if number > 0 else "1"


def clean_address(value: object) -> str:
    text = clean_cell(value)
    if not text:
        return ""
    text = PHONE_PATTERN.sub("", text)
    text = re.sub(r"\b(?:010|011|016|017|018|019|053|02)\b", "", text)
    text = re.sub(r"\s+", " ", text).strip(" -.,/").strip()
    if not text:
        return ""
    if re.fullmatch(r"[\d\s\-().]+", text):
        return ""
    return text


def combine_address_and_building(address: str, building: str) -> str:
    address = clean_address(address)
    building = clean_address(building)
    if address and building:
        if building in address:
            return address
        return f"{address}, {building}"
    return address or building


def dataframe_to_rows(df: pd.DataFrame, mapping: MappingResult) -> list[PhotoRow]:
    if not mapping.serial_col or not mapping.address_col:
        raise ValueError("순번과 주소 컬럼을 먼저 선택해야 합니다.")

    rows: list[PhotoRow] = []
    last_address = ""
    for _, record in df.iterrows():
        serial = clean_serial(record.get(mapping.serial_col))
        address = clean_address(record.get(mapping.address_col))
        building = clean_cell(record.get(mapping.building_col)) if mapping.building_col else ""
        if address:
            last_address = address
        elif last_address:
            address = last_address
        address = combine_address_and_building(address, building)
        quantity = clean_quantity(record.get(mapping.quantity_col)) if mapping.quantity_col else "1"
        rows.append(
            PhotoRow(
                serial=serial,
                quantity=quantity or "1",
                category="",
                address=address,
            )
        )
    return rows


def future_ai_mapping_hook(df: pd.DataFrame) -> MappingResult | None:
    """Reserved extension point for AI-assisted column mapping."""
    return None
