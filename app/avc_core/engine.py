"""The learning engine: what to show now, and when a word is allowed to come back.

Distances are measured in word turns (arrow presses), not wall-clock time, exactly as the AvC
specification asks. Each confirmed word returns twice more - first around turn +150, then around
turn +306 - with jitter so a whole batch never lands on the same screen.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .database import Database
from .model import level_from_code
from .store import StateStore, Word, WordStore, SettingsStore, now

APPEARANCES_PER_CYCLE = 3


@dataclass(frozen=True)
class SchedulingProfile:
    review1_gap: int = 150
    review1_jitter: int = 25
    review2_gap: int = 306
    review2_jitter: int = 40
    min_gap_after_review1: int = 120
    min_gap_jitter: int = 30

    def _jitter(self, rng: random.Random, spread: int) -> int:
        return rng.randint(-spread, spread) if spread > 0 else 0

    def due_turn_review1(self, anchor: int, current: int, rng: random.Random) -> int:
        return max(current + 8, anchor + self.review1_gap + self._jitter(rng, self.review1_jitter))

    def due_turn_review2(self, anchor: int, current: int, rng: random.Random) -> int:
        return max(anchor + self.review2_gap + self._jitter(rng, self.review2_jitter),
                   current + self.min_gap_after_review1 + self._jitter(rng, self.min_gap_jitter))


@dataclass(frozen=True)
class WordSnapshot:
    word_id: int
    english: str
    vietnamese: str
    level: str
    appearance: int
    times_confirmed: int
    is_review: bool
    review_no: int
    cycle: int

    @property
    def display_key(self) -> str:
        return f"{self.word_id}:{self.cycle}:{self.appearance}"


@dataclass(frozen=True)
class LearningStats:
    turn: int
    learned: int
    pending_reviews: int
    completed: int
    available: int
    library: int
    selected_levels: int
    pool_is_empty: bool

    def to_dict(self) -> dict:
        return {
            "turn": self.turn, "learned": self.learned, "pendingReviews": self.pending_reviews,
            "completed": self.completed, "available": self.available, "library": self.library,
            "levels": self.selected_levels, "poolEmpty": self.pool_is_empty,
        }


class LearningEngine:
    def __init__(self, db: Database, words: WordStore, state: StateStore, settings: SettingsStore,
                 profile: SchedulingProfile | None = None, rng: random.Random | None = None):
        self.db = db
        self.words = words
        self.state = state
        self.settings = settings
        self.profile = profile or SchedulingProfile()
        self.rng = rng or random.Random()

    @property
    def active_levels(self) -> tuple[str, ...]:
        return tuple(self.settings.load().levels)

    def current(self) -> WordSnapshot | None:
        """The word that belongs on screen right now. Restoring it must not award a turn."""
        word_id = self.state.pending_word_id
        if word_id is None:
            return None
        word = self.words.find(word_id)
        row = self.state.get_word_state(word_id)
        if word is None or row is None:
            return None
        return WordSnapshot(
            word.id, word.english, word.vietnamese, word.level,
            row.times_shown, row.times_confirmed, row.times_shown > 1,
            self._review_no_for(row), row.cycle,
        )

    def ensure_current(self) -> WordSnapshot | None:
        """Restore the pending word, or present a first word for a brand-new learner."""
        current = self.current()
        if current is not None and current.level in self.active_levels:
            return current

        with self.db.transaction():
            if current is not None:
                # The learner deselected this word's level: put it back without awarding anything.
                self.state.pending_word_id = None
                self.state.add_event(self.state.turn, current.word_id, "level-dropped", now())
            return self._pick_next(self.state.turn, self.state.last_word_id)

    def advance(self) -> WordSnapshot | None:
        """One arrow press: credit the current word, schedule its review, move on. All or nothing."""
        with self.db.transaction():
            turn = self.state.turn
            pending_id = self.state.pending_word_id

            if pending_id is not None:
                self._credit_word(pending_id, turn + 1)
                self.state.turn = turn + 1
                self.state.last_word_id = pending_id

            return self._pick_next(self.state.turn, self.state.last_word_id)

    def _credit_word(self, word_id: int, new_turn: int) -> None:
        row = self.state.get_word_state(word_id)
        if row is None:
            return
        stamp = now()
        anchor = row.first_seen_turn

        if row.times_shown <= 1:
            self.state.schedule_review(word_id, 1, self.profile.due_turn_review1(anchor, new_turn, self.rng), stamp)
            self.state.record_confirmed(word_id, None)
            self.state.add_event(new_turn, word_id, "learned", stamp)
        elif row.times_shown == 2:
            self.state.schedule_review(word_id, 2, self.profile.due_turn_review2(anchor, new_turn, self.rng), stamp)
            self.state.record_confirmed(word_id, None)
            self.state.add_event(new_turn, word_id, "review-1-done", stamp)
        else:
            self.state.clear_reviews(word_id)
            self.state.record_confirmed(word_id, stamp)
            self.state.add_event(new_turn, word_id, "cycle-complete", stamp)

    def _pick_next(self, turn: int, avoid_word_id: int | None) -> WordSnapshot | None:
        """Chooses the next word and records it as the one on screen, so a restart shows it again."""
        levels = self.active_levels
        stamp = now()

        picked = self._present_review(levels, turn, avoid_word_id, stamp, due_only=True)
        if picked is None:
            fresh = self.words.pick_unseen(levels, avoid_word_id)
            if fresh is not None:
                picked = self._present_new_word(fresh, turn, stamp, "new-word")
            else:
                # The pool is smaller than the review gaps: pull the nearest review forward rather
                # than let the card go blank.
                picked = self._present_review(levels, turn, avoid_word_id, stamp, due_only=False)
                if picked is None and self._recycle_oldest(levels):
                    again = self.words.pick_unseen(levels, avoid_word_id)
                    if again is not None:
                        picked = self._present_new_word(again, turn, stamp, "recycled-new-word")

        self.state.pending_word_id = picked.word_id if picked is not None else None
        return picked

    def _present_review(self, levels, turn, avoid_word_id, stamp, due_only: bool) -> WordSnapshot | None:
        due = (self.state.next_due_review(levels, turn, avoid_word_id) if due_only
               else self.state.earliest_queued_review(levels, avoid_word_id))
        if due is None:
            return None
        word = self.words.find(due[0])
        if word is None:
            return None
        self.state.delete_review(word.id, due[1])
        self.state.record_shown(word.id, turn, stamp)
        self.state.add_event(turn, word.id, f"review-{due[1]}", stamp)
        row = self.state.get_word_state(word.id)
        return WordSnapshot(word.id, word.english, word.vietnamese, word.level,
                            row.times_shown, row.times_confirmed, True, due[1], row.cycle)

    def _present_new_word(self, word: Word, turn: int, stamp: str, kind: str) -> WordSnapshot:
        self.state.record_shown(word.id, turn, stamp)
        self.state.add_event(turn, word.id, kind, stamp)
        row = self.state.get_word_state(word.id)
        return WordSnapshot(word.id, word.english, word.vietnamese, word.level,
                            row.times_shown, row.times_confirmed, False, 0, row.cycle)

    def _recycle_oldest(self, levels: tuple[str, ...]) -> bool:
        batch = 400 if len(levels) > 3 else 200
        stamp = now()
        recycled = 0
        for word in self.words.oldest_completed(levels, batch):
            self.state.begin_cycle(word.id, stamp)
            recycled += 1
        if recycled:
            self.state.add_event(self.state.turn, None, f"pool-refill:{recycled}", stamp)
        return recycled > 0

    def stats(self) -> LearningStats:
        levels = self.active_levels
        available = self.words.count_unseen(levels)
        pending = self.state.count_pending_reviews_for(levels)
        return LearningStats(
            self.state.turn,
            self.state.count_learned(),
            self.state.count_pending_reviews(),
            self.state.count_completed(),
            available,
            self.words.count_for_levels(levels),
            len(levels),
            available == 0 and pending == 0,
        )

    def is_pool_low(self, threshold: int = 60) -> bool:
        levels = self.active_levels
        return self.words.count_unseen(levels) + self.state.count_pending_reviews_for(levels) < threshold

    @staticmethod
    def _review_no_for(row) -> int:
        if row.times_shown == 2:
            return 1
        if row.times_shown >= 3:
            return 2
        return 0

    def queue_dump(self) -> list[tuple[int, int, int]]:
        """For tests and the audit log only. A learner must never see the upcoming queue."""
        return self.state.all_queued_reviews()
