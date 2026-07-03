from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class MappingResult:
    serial_col: str | None
    quantity_col: str | None
    address_col: str | None
    building_col: str | None = None
    scores: dict[str, float] = field(default_factory=dict)
    needs_review: bool = False


@dataclass
class PhotoRow:
    serial: str
    quantity: str = "1"
    category: str = ""
    address: str = ""
    photo_path: Path | None = None


@dataclass
class ValidationMessage:
    level: str
    message: str


@dataclass
class ValidationResult:
    messages: list[ValidationMessage]

    @property
    def has_errors(self) -> bool:
        return any(message.level == "error" for message in self.messages)

    @property
    def has_warnings(self) -> bool:
        return any(message.level == "warning" for message in self.messages)
