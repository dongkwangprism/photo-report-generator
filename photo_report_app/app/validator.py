from __future__ import annotations

from collections import Counter
from pathlib import Path

from .models import PhotoRow, ValidationMessage, ValidationResult


def normalize_serial(value: str) -> str:
    text = str(value).strip()
    if text.isdigit():
        return str(int(text))
    return text


def attach_photo_paths(rows: list[PhotoRow], photo_files: dict[str, Path]) -> None:
    for row in rows:
        row.photo_path = photo_files.get(normalize_serial(row.serial))


def validate_rows(rows: list[PhotoRow], photo_files: dict[str, Path]) -> ValidationResult:
    messages: list[ValidationMessage] = []
    normalized_serials = [normalize_serial(row.serial) for row in rows]

    for idx, row in enumerate(rows, start=1):
        serial = normalize_serial(row.serial)
        if not serial:
            messages.append(ValidationMessage("error", f"{idx}행: 순번이 비어 있습니다."))
        if not str(row.address).strip():
            serial_hint = f", 순번 {serial}" if serial else ""
            messages.append(ValidationMessage("warning", f"{idx}행{serial_hint}: 주소가 비어 있습니다."))
        if serial and serial not in photo_files:
            messages.append(ValidationMessage("warning", f"순번 {serial}: 사진 파일이 없습니다."))

    counts = Counter(serial for serial in normalized_serials if serial)
    for serial, count in counts.items():
        if count > 1:
            messages.append(ValidationMessage("error", f"순번 {serial}: {count}개 행이 중복되었습니다."))

    row_serial_set = set(serial for serial in normalized_serials if serial)
    for serial in sorted(photo_files.keys(), key=lambda value: int(value) if value.isdigit() else value):
        if serial not in row_serial_set:
            messages.append(ValidationMessage("warning", f"사진 {photo_files[serial].name}: 인수확인증에 없는 순번입니다."))

    return ValidationResult(messages)
