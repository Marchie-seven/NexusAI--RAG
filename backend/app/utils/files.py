import re
import unicodedata
from pathlib import Path


def display_filename(value: str) -> str:
    basename = value.replace("\\", "/").rsplit("/", 1)[-1]
    basename = unicodedata.normalize("NFC", basename)
    return "".join(char for char in basename if not unicodedata.category(char).startswith("C")).strip()


def storage_path(directory: Path, storage_name: str) -> Path:
    if not re.fullmatch(r"[a-f0-9-]{36}\.(pdf|docx|txt|md)", storage_name):
        raise ValueError("Invalid storage identifier")
    path = directory / storage_name
    if path.is_symlink() or path.resolve().parent != directory:
        raise ValueError("Invalid storage path")
    return path
