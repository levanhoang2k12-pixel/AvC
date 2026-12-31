"""Repositories: the words library, the learner's mutable state, and the settings blob."""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass

from . import paths
from .database import Database
from .model import AppSettings, LEVELS, is_usable_english_word, is_usable_vietnamese_gloss, level_from_code, normalize_word, sql_list

KEY_TURN = "turn"
KEY_PENDING = "pending_word_id"
KEY_LAST_WORD = "last_word_id"
KEY_SETTINGS = "settings"
KEY_SEEDED = "seeded_pack_version"


def now() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class Word:
    id: int
    english: str
    vietnamese: str
    level: str
    pos: str | None


@dataclass(frozen=True)
class WordState:
    word_id: int
    status: str
    cycle: int
    times_shown: int
    times_confirmed: int
    lifetime_shown: int
    lifetime_confirmed: int
    first_seen_turn: int
    last_shown_turn: int
    last_shown_at: str
    completed_at: str | None


def _row_to_word(row) -> Word:
    return Word(row["id"], row["en"], row["vi"], row["level"], row["pos"])


class WordStore:
    def __init__(self, db: Database):
        self.db = db

    def count(self, level: str | None = None) -> int:
        if level:
            return int(self.db.one("SELECT COUNT(*) FROM words WHERE level = ?;", (level,)) or 0)
        return int(self.db.one("SELECT COUNT(*) FROM words;") or 0)

    def count_for_levels(self, levels: tuple[str, ...]) -> int:
        if not levels:
            return 0
        return int(self.db.one(f"SELECT COUNT(*) FROM words WHERE level IN ({sql_list(levels)});") or 0)

    def exists(self, normalized: str) -> bool:
        return self.db.one("SELECT id FROM words WHERE norm_en = ?;", (normalized,)) is not None

    def find(self, word_id: int) -> Word | None:
        row = self.db.query("SELECT id,en,vi,level,pos FROM words WHERE id = ?;", (word_id,))
        return _row_to_word(row[0]) if row else None

    def pick_unseen(self, levels: tuple[str, ...], avoid_id: int | None) -> Word | None:
        """A random teachable word: never shown, or recycled into a new cycle. Never the previous word."""
        if not levels:
            return None
        rows = self.db.query(
            f"""SELECT w.id,w.en,w.vi,w.level,w.pos
                FROM words w LEFT JOIN word_state s ON s.word_id = w.id
                WHERE (s.word_id IS NULL OR s.times_shown = 0) AND w.level IN ({sql_list(levels)})
                  AND (? IS NULL OR w.id <> ?)
                ORDER BY RANDOM() LIMIT 1;""",
            (avoid_id, avoid_id),
        )
        return _row_to_word(rows[0]) if rows else None

    def count_unseen(self, levels: tuple[str, ...]) -> int:
        if not levels:
            return 0
        return int(self.db.one(
            f"""SELECT COUNT(*) FROM words w LEFT JOIN word_state s ON s.word_id = w.id
                WHERE (s.word_id IS NULL OR s.times_shown = 0) AND w.level IN ({sql_list(levels)});""") or 0)

    def oldest_completed(self, levels: tuple[str, ...], limit: int) -> list[Word]:
        if not levels:
            return []
        rows = self.db.query(
            f"""SELECT w.id,w.en,w.vi,w.level,w.pos
                FROM word_state s JOIN words w ON w.id = s.word_id
                WHERE s.status = 'completed' AND w.level IN ({sql_list(levels)})
                ORDER BY s.completed_at ASC LIMIT ?;""",
            (limit,),
        )
        return [_row_to_word(row) for row in rows]

    def insert(self, english: str, vietnamese: str, level: str, pos: str | None = None,
               freq_rank: int | None = None, source: str = "bundled") -> int:
        normalized = normalize_word(english)
        existing = self.db.one("SELECT id FROM words WHERE norm_en = ?;", (normalized,))
        if existing is not None:
            return int(existing)
        self.db.execute(
            "INSERT INTO words(en,vi,level,norm_en,pos,freq_rank,source) VALUES(?,?,?,?,?,?,?);",
            (english.strip(), vietnamese.strip(), level, normalized, (pos or "").strip() or None, freq_rank, source),
        )
        return int(self.db.one("SELECT last_insert_rowid();") or 0)

    def find_by_norm(self, normalized: str) -> Word | None:
        rows = self.db.query("SELECT id,en,vi,level,pos FROM words WHERE norm_en = ?;", (normalized,))
        return _row_to_word(rows[0]) if rows else None

    def set_text(self, word_id: int, english: str, vietnamese: str, level: str,
                 pos: str | None, source: str) -> None:
        """Corrects a meaning in place. The row keeps its id, so the learner's history is untouched."""
        self.db.execute(
            "UPDATE words SET en=?, vi=?, level=?, pos=?, source=? WHERE id=?;",
            (english.strip(), vietnamese.strip(), level, (pos or "").strip() or None, source, word_id),
        )

    def forget(self, word_id: int) -> None:
        self.db.execute("DELETE FROM word_state WHERE word_id = ?;", (word_id,))


class StateStore:
    def __init__(self, db: Database):
        self.db = db

    @property
    def turn(self) -> int:
        return self.db.long_meta(KEY_TURN, 0)

    @turn.setter
    def turn(self, value: int) -> None:
        self.db.set_meta(KEY_TURN, str(int(value)))

    @property
    def pending_word_id(self) -> int | None:
        raw = self.db.get_meta(KEY_PENDING, "")
        return int(raw) if raw.isdigit() else None

    @pending_word_id.setter
    def pending_word_id(self, value: int | None) -> None:
        self.db.set_meta(KEY_PENDING, "" if value is None else str(int(value)))

    @property
    def last_word_id(self) -> int | None:
        raw = self.db.get_meta(KEY_LAST_WORD, "")
        return int(raw) if raw.isdigit() else None

    @last_word_id.setter
    def last_word_id(self, value: int | None) -> None:
        self.db.set_meta(KEY_LAST_WORD, "" if value is None else str(int(value)))

    def get_word_state(self, word_id: int) -> WordState | None:
        rows = self.db.query(
            """SELECT word_id,status,cycle,times_shown,times_confirmed,lifetime_shown,lifetime_confirmed,
                      first_seen_turn,last_shown_turn,last_shown_at,completed_at
               FROM word_state WHERE word_id = ?;""",
            (word_id,),
        )
        if not rows:
            return None
        row = rows[0]
        return WordState(*(row[key] for key in row.keys()))

    def record_shown(self, word_id: int, turn: int, at: str) -> None:
        self.db.execute(
            """INSERT INTO word_state(word_id,status,cycle,times_shown,times_confirmed,lifetime_shown,
                                       lifetime_confirmed,first_seen_turn,last_shown_turn,last_shown_at)
               VALUES(?,'learning',1,1,0,1,0,?,?,?)
               ON CONFLICT(word_id) DO UPDATE SET
                   status='learning', times_shown=times_shown+1, lifetime_shown=lifetime_shown+1,
                   last_shown_turn=excluded.last_shown_turn, last_shown_at=excluded.last_shown_at;""",
            (word_id, turn, turn, at),
        )

    def record_confirmed(self, word_id: int, completed_at: str | None) -> None:
        self.db.execute(
            """UPDATE word_state
               SET times_confirmed=times_confirmed+1, lifetime_confirmed=lifetime_confirmed+1,
                   status=CASE WHEN times_shown>=3 THEN 'completed' ELSE 'learning' END,
                   completed_at=CASE WHEN times_shown>=3 THEN ? ELSE completed_at END
               WHERE word_id = ?;""",
            (completed_at, word_id),
        )

    def begin_cycle(self, word_id: int, at: str) -> None:
        """Re-open a finished word for a second pass. Lifetime counters are never reset."""
        self.db.execute(
            """UPDATE word_state SET status='learning', cycle=cycle+1, times_shown=0,
                                          times_confirmed=0, completed_at=NULL
               WHERE word_id = ? AND status='completed';""",
            (word_id,),
        )

    def schedule_review(self, word_id: int, review_no: int, due_turn: int, at: str) -> None:
        self.db.execute(
            """INSERT INTO review_queue(word_id,review_no,due_turn,created_at) VALUES(?,?,?,?)
               ON CONFLICT(word_id,review_no) DO UPDATE SET due_turn=excluded.due_turn;""",
            (word_id, review_no, int(due_turn), at),
        )

    def clear_reviews(self, word_id: int) -> None:
        self.db.execute("DELETE FROM review_queue WHERE word_id = ?;", (word_id,))

    def delete_review(self, word_id: int, review_no: int) -> None:
        self.db.execute("DELETE FROM review_queue WHERE word_id = ? AND review_no = ?;", (word_id, review_no))

    def next_due_review(self, levels: tuple[str, ...], turn: int, avoid_word_id: int | None):
        """The longest-waiting review that is due, in a selected level, and not the word just shown."""
        if not levels:
            return None
        rows = self.db.query(
            f"""SELECT q.word_id, q.review_no, q.due_turn
                FROM review_queue q JOIN words w ON w.id = q.word_id
                WHERE q.due_turn <= ? AND w.level IN ({sql_list(levels)})
                  AND (? IS NULL OR q.word_id <> ?)
                  AND NOT EXISTS (SELECT 1 FROM word_state s WHERE s.word_id = q.word_id AND s.status='completed')
                ORDER BY q.due_turn ASC LIMIT 8;""",
            (turn, avoid_word_id, avoid_word_id),
        )
        if not rows:
            return None
        row = rows[0]
        return row["word_id"], row["review_no"], row["due_turn"]

    def earliest_queued_review(self, levels: tuple[str, ...], avoid_word_id: int | None):
        """The review that is next in line, whether or not its turn has arrived yet."""
        if not levels:
            return None
        rows = self.db.query(
            f"""SELECT q.word_id, q.review_no, q.due_turn
                FROM review_queue q JOIN words w ON w.id = q.word_id
                WHERE w.level IN ({sql_list(levels)})
                  AND (? IS NULL OR q.word_id <> ?)
                  AND NOT EXISTS (SELECT 1 FROM word_state s WHERE s.word_id = q.word_id AND s.status='completed')
                ORDER BY q.due_turn ASC LIMIT 1;""",
            (avoid_word_id, avoid_word_id),
        )
        if not rows:
            return None
        row = rows[0]
        return row["word_id"], row["review_no"], row["due_turn"]

    def count_pending_reviews(self) -> int:
        return int(self.db.one("SELECT COUNT(*) FROM review_queue;") or 0)

    def count_pending_reviews_for(self, levels: tuple[str, ...]) -> int:
        if not levels:
            return 0
        return int(self.db.one(
            f"SELECT COUNT(*) FROM review_queue q JOIN words w ON w.id=q.word_id WHERE w.level IN ({sql_list(levels)});") or 0)

    def count_completed(self) -> int:
        return int(self.db.one("SELECT COUNT(*) FROM word_state WHERE status='completed';") or 0)

    def count_learned(self) -> int:
        return int(self.db.one("SELECT COUNT(*) FROM word_state WHERE times_confirmed > 0;") or 0)

    def count_seen(self) -> int:
        return int(self.db.one("SELECT COUNT(*) FROM word_state;") or 0)

    def add_event(self, turn: int, word_id: int | None, kind: str, at: str) -> None:
        self.db.execute("INSERT INTO events(turn,word_id,kind,at) VALUES(?,?,?,?);", (turn, word_id, kind, at))

    def recent_events(self, limit: int) -> list[tuple[int, int, str]]:
        rows = self.db.query("SELECT turn,word_id,kind FROM events ORDER BY id DESC LIMIT ?;", (limit,))
        return [(row["turn"], row["word_id"] or 0, row["kind"]) for row in rows]

    def all_queued_reviews(self) -> list[tuple[int, int, int]]:
        rows = self.db.query("SELECT word_id,review_no,due_turn FROM review_queue ORDER BY due_turn;")
        return [(row["word_id"], row["review_no"], row["due_turn"]) for row in rows]


class SettingsStore:
    def __init__(self, db: Database):
        self.db = db
        self._cache: AppSettings | None = None

    def load(self) -> AppSettings:
        if self._cache is not None:
            return self._cache
        raw = self.db.get_meta(KEY_SETTINGS, "")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            paths.error("Settings blob unreadable, falling back to defaults", exc)
            payload = {}
        self._cache = AppSettings.from_dict(payload) if payload else AppSettings.defaults()
        return self._cache

    def save(self, mutate) -> AppSettings:
        settings = self.load()
        mutate(settings)
        settings.normalized()
        return self.replace(settings)

    def replace(self, settings: AppSettings) -> AppSettings:
        settings.normalized()
        self._cache = settings
        self.db.set_meta(KEY_SETTINGS, json.dumps(settings.to_dict(), ensure_ascii=False))
        return settings

    def reset_to_defaults(self) -> AppSettings:
        current = self.load()
        defaults = AppSettings.defaults()
        defaults.start_with_windows = current.start_with_windows
        defaults.language = current.language
        return self.replace(defaults)

    def invalidate(self) -> None:
        self._cache = None
