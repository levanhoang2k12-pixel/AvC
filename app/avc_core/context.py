"""The composition root: one open database plus the stores and the engine that go with it.

Owned by the background process. The Control Center never opens this database; it asks over the pipe.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import paths
from .database import Database
from .engine import LearningEngine, LearningStats, SchedulingProfile, WordSnapshot
from .model import LEVELS
from .packs import PackImporter
from .store import SettingsStore, StateStore, WordStore
from .sync import VocabSyncService


def word_node(snapshot: WordSnapshot | None) -> dict | None:
    if snapshot is None:
        return None
    return {
        "wordId": snapshot.word_id,
        "en": snapshot.english,
        "vi": snapshot.vietnamese,
        "level": snapshot.level,
        "appearance": snapshot.appearance,
        "isReview": snapshot.is_review,
    }


def stats_node(stats: LearningStats) -> dict:
    return stats.to_dict()


def status_payload(running: bool, mini_visible: bool, snapshot: WordSnapshot | None,
                   stats: LearningStats, settings, sync_state: str, data_dir: str) -> dict:
    return {
        "running": running,
        "miniVisible": mini_visible,
        "version": paths.VERSION,
        "pid": os.getpid(),
        "dataDir": data_dir,
        "syncState": sync_state,
        "word": word_node(snapshot),
        "stats": stats_node(stats),
        "settings": settings.to_dict(),
    }


class AvcContext:
    def __init__(self, database_path: str | Path | None = None, profile: SchedulingProfile | None = None,
                 rng=None):
        self.db = Database(database_path)
        self.words = WordStore(self.db)
        self.state = StateStore(self.db)
        self.settings = SettingsStore(self.db)
        self.engine = LearningEngine(self.db, self.words, self.state, self.settings, profile, rng)
        self.sync = VocabSyncService(self.db, self.words, self.state, self.settings)
        self.seed_reports = self._seed_bundled_packs()

    @property
    def database_file_path(self) -> str:
        return self.db.path

    def _seed_bundled_packs(self):
        importer = PackImporter(self.db, self.words, self.state)
        directory = paths.bundled_pack_dir()
        if not directory.is_dir():
            paths.info(f"No bundled vocabulary directory at {directory}")
        else:
            importer.seed_if_needed(directory, paths.PACK_VERSION)
        return {level: self.words.count(level) for level in LEVELS}

    def checkpoint(self) -> None:
        self.db.checkpoint()

    def close(self) -> None:
        self.db.close()
