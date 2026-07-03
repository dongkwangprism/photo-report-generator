from __future__ import annotations

import os
import sys
from pathlib import Path


def app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def bundled_resource_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", app_base_dir())).resolve()


def vendor_dirs(name: str) -> list[Path]:
    candidates = [
        app_base_dir() / "vendor" / name,
        bundled_resource_dir() / "vendor" / name,
    ]
    result: list[Path] = []
    for candidate in candidates:
        if candidate.exists() and candidate not in result:
            result.append(candidate)
    return result


def find_bundled_tesseract() -> Path | None:
    executable_names = ["tesseract.exe"] if os.name == "nt" else ["tesseract"]
    for vendor_dir in vendor_dirs("tesseract"):
        for executable_name in executable_names:
            direct_path = vendor_dir / executable_name
            if direct_path.exists():
                return direct_path
            for path in vendor_dir.rglob(executable_name):
                if path.is_file():
                    return path
    return None


def find_bundled_tessdata() -> Path | None:
    for vendor_dir in vendor_dirs("tesseract"):
        direct_path = vendor_dir / "tessdata"
        if direct_path.exists():
            return direct_path
        for path in vendor_dir.rglob("tessdata"):
            if path.is_dir():
                return path
    return None


def find_bundled_poppler_bin() -> Path | None:
    executable_names = ["pdftoppm.exe"] if os.name == "nt" else ["pdftoppm"]
    for vendor_dir in vendor_dirs("poppler"):
        for executable_name in executable_names:
            for path in vendor_dir.rglob(executable_name):
                if path.is_file():
                    return path.parent
    return None
