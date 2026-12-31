"""CEFR level helpers and the settings model, including the rules that keep bad data out."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")

LEVEL_LABELS = {
    "A1": "A1 · Mới bắt đầu",
    "A2": "A2 · Cơ bản",
    "B1": "B1 · Trung cấp",
    "B2": "B2 · Trên trung cấp",
    "C1": "C1 · Cao cấp",
    "C2": "C2 · Thành thạo",
}

PRESET_FOREGROUNDS = ("#23402B", "#3A5A40", "#2F3E46", "#1F2937", "#4A4A4A")
PRESET_BACKGROUNDS = ("#FCF7E8", "#FFFFFF", "#F6F3E7", "#EAF4E2", "#FFF8E1", "#E8EEF7")
PRESET_ACCENTS = ("#7FA65B", "#5B8C5A", "#A8C686", "#C58B3E")
_ALLOWED_COLORS = frozenset(PRESET_FOREGROUNDS + PRESET_BACKGROUNDS + PRESET_ACCENTS)

_WHITESPACE = re.compile(r"\s+")


def normalize_word(text: str) -> str:
    """Lower-case, punctuation-light, whitespace-collapsed key used for de-duplication."""
    normalized = unicodedata.normalize("NFC", (text or "").strip()).lower()
    normalized = normalized.replace("\u2019", "'")
    return _WHITESPACE.sub(" ", normalized).strip()


def is_usable_english_word(text: str) -> bool:
    # Must stay in step with is_word_like() in tools/lexicon/build_packs.py: the packs ship
    # compounds such as "ice cream" and "long-term", so refusing them here silently deletes data.
    word = (text or "").strip()
    if not 2 <= len(word) <= 30:
        return False
    tokens = word.split()
    if not 1 <= len(tokens) <= 3:
        return False
    return all(re.fullmatch(r"[A-Za-z]+(?:['\u2019-][A-Za-z]+)*", token) for token in tokens)


def is_usable_vietnamese_gloss(text: str) -> bool:
    gloss = (text or "").strip()
    if not 2 <= len(gloss) <= 64:
        return False
    if "\n" in gloss or "\r" in gloss or "=" in gloss or "://" in gloss:
        return False
    return sum(1 for ch in gloss if ch.isalpha()) >= 2


def level_from_code(code: str | None) -> str | None:
    if not code:
        return None
    candidate = code.strip().upper()
    return candidate if candidate in LEVELS else None


def sql_list(levels: tuple[str, ...]) -> str:
    return ",".join(f"'{level}'" for level in levels) if levels else "''"


@dataclass
class AppSettings:
    """Everything the user can configure. Stored as JSON inside the database, never in RAM alone."""

    levels: list[str] = field(default_factory=lambda: ["A1"])
    mini_enabled: bool = True
    always_on_top: bool = True
    opacity: float = 1.0
    font_scale: float = 1.0
    foreground: str = "#23402B"
    background_color: str = "#FCF7E8"
    accent_color: str = "#7FA65B"
    width: float = 150.0
    height: float = 46.0
    x: float | None = None
    y: float | None = None
    start_with_windows: bool = False
    run_in_background: bool = True
    show_mini_on_startup: bool = True
    auto_sync: bool = True
    language: str = "vi"

    def normalized(self) -> "AppSettings":
        self.levels = sorted({level for level in (level_from_code(item) for item in self.levels) if level},
                             key=LEVELS.index)
        if not self.levels:
            self.levels = ["A1"]
        self.opacity = min(1.0, max(0.40, float(self.opacity)))
        self.font_scale = min(1.40, max(0.80, float(self.font_scale)))
        self.width = min(155.0, max(105.0, float(self.width)))
        self.height = min(55.0, max(35.0, float(self.height)))
        for name, fallback in (("foreground", "#23402B"), ("background_color", "#FCF7E8"), ("accent_color", "#7FA65B")):
            value = (getattr(self, name) or "").upper()
            if value not in _ALLOWED_COLORS:
                setattr(self, name, fallback)
        if self.x is not None:
            self.x = round(float(self.x), 1)
        if self.y is not None:
            self.y = round(float(self.y), 1)
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict | None) -> "AppSettings":
        payload = payload or {}
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in payload.items() if key in known}).normalized()

    @classmethod
    def defaults(cls) -> "AppSettings":
        return cls().normalized()
