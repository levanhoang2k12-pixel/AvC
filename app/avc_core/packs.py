"""Loading the offline vocabulary packs that ship with AvC."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .database import Database
from .model import is_usable_english_word, is_usable_vietnamese_gloss, level_from_code, normalize_word
from .store import KEY_SEEDED, StateStore, WordStore, now


@dataclass(frozen=True)
class ImportReport:
    level: str
    total: int
    inserted: int
    duplicate: int
    rejected_english: int
    rejected_gloss: int
    source: str
    updated: int = 0

    @property
    def rejected(self) -> int:
        return self.rejected_english + self.rejected_gloss

    def to_dict(self) -> dict:
        return {
            "level": self.level, "total": self.total, "inserted": self.inserted,
            "duplicate": self.duplicate, "updated": self.updated, "rejected": self.rejected,
            "source": self.source,
        }


def read_pack(path: str | Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        paths.error(f"Could not read pack {path}", exc)
        return None


class PackImporter:
    """Re-running is safe: words are keyed by their normalized form, so nothing duplicates or overwrites."""

    def __init__(self, db: Database, words: WordStore, state: StateStore):
        self.db = db
        self.words = words
        self.state = state

    def import_pack(self, pack: dict) -> ImportReport:
        level = level_from_code(pack.get("level")) or ""
        source = (pack.get("source") or "bundled")[:120]
        inserted = duplicate = updated = bad_english = bad_gloss = 0

        with self.db.transaction():
            for entry in pack.get("words") or []:
                english = (entry.get("en") or "").strip()
                vietnamese = (entry.get("vi") or "").strip()
                if not is_usable_english_word(english):
                    bad_english += 1
                    continue
                if not is_usable_vietnamese_gloss(vietnamese):
                    bad_gloss += 1
                    continue
                existing = self.words.find_by_norm(normalize_word(english))
                if existing is None:
                    self.words.insert(english, vietnamese, level, entry.get("pos"),
                                      entry.get("rank"), source)
                    inserted += 1
                    continue
                if existing.vietnamese != vietnamese:
                    # A corrected meaning must reach learners who already have the word, and the row
                    # keeps its id so their history survives the change.
                    self.words.set_text(existing.id, english, vietnamese, level,
                                        entry.get("pos"), source)
                    updated += 1
                else:
                    duplicate += 1

        self.state.add_event(self.state.turn, None, f"pack-import:{level}:{inserted}", now())
        return ImportReport(level, len(pack.get("words") or []), inserted, duplicate,
                            bad_english, bad_gloss, source, updated)

    def import_dir(self, directory: str | Path) -> list[ImportReport]:
        directory = Path(directory)
        if not directory.is_dir():
            return []
        reports = []
        for file in sorted(directory.glob("*.json")):
            pack = read_pack(file)
            if not pack or not pack.get("words"):
                continue
            reports.append(self.import_pack(pack))
        return reports

    def seed_if_needed(self, directory: str | Path, pack_version: str) -> bool:
        if self.db.get_meta(KEY_SEEDED) == pack_version and self.words.count():
            return False
        self.import_dir(directory)
        self.db.set_meta(KEY_SEEDED, pack_version)
        return True
