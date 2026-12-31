"""Headless tests for the learning engine: the 3-appearance rule, spacing, restore and recovery.

Run with:  python tests/test_engine.py
"""

from __future__ import annotations

import os
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

# Tests must never seed the real vocabulary packs into a throwaway database.
_ISOLATED = tempfile.mkdtemp(prefix="avc-test-packs-")
os.environ["AVC_PACK_DIR"] = _ISOLATED
os.environ["AVC_DATA_DIR"] = _ISOLATED

from avc_core.context import AvcContext
from avc_core.engine import SchedulingProfile
from avc_core.store import WordStore, now


def build(count: int = 400, level: str = "A1", profile: SchedulingProfile | None = None,
          seed: int = 1234, directory: str | None = None) -> AvcContext:
    directory = directory or tempfile.mkdtemp(prefix="avc-test-")
    context = AvcContext(Path(directory) / "avc.db", profile, random.Random(seed))
    words = WordStore(context.db)
    for index in range(count):
        words.insert(f"word{index:04d}", f"nghĩa {index}", level, "noun", index, "test")
    settings = context.settings.load()
    settings.levels = [level]
    context.settings.replace(settings)
    return context


def sequence(context: AvcContext, presses: int) -> list[str]:
    """Presses the arrow and records every word that reached the screen, starting with the current one."""
    current = context.engine.ensure_current()
    trail = [current.english] if current else []
    for _ in range(presses):
        nxt = context.engine.advance()
        if nxt is None:
            break
        trail.append(nxt.english)
    return trail


def test_three_appearances_then_complete():
    """One learning pass plus exactly two returns, then the word leaves the active pool."""
    profile = SchedulingProfile(review1_gap=5, review1_jitter=0, review2_gap=9, review2_jitter=0,
                                 min_gap_after_review1=3, min_gap_jitter=0)
    context = build(30, profile=profile)
    try:
        first = context.engine.ensure_current()
        word_id = first.word_id
        presses_to_third = 0
        while True:
            step = context.engine.advance()
            presses_to_third += 1
            assert step is not None, "a 30-word pool must not run dry this early"
            if step.word_id == word_id and step.appearance == 3:
                assert step.is_review and step.review_no == 2, "the third appearance must be review 2"
                break
            assert presses_to_third < 300, "the word never reached its third appearance"

        state = context.state.get_word_state(word_id)
        assert state.times_shown == 3 and state.times_confirmed == 2
        # Pressing the arrow on the third appearance is what finishes the word.
        context.engine.advance()
        state = context.state.get_word_state(word_id)
        assert state.status == "completed", f"expected completed, got {state.status}"
        assert state.times_confirmed == 3
        queued = {wid for wid, _no, _due in context.engine.queue_dump()}
        assert word_id not in queued, "a completed word must not stay in the review queue"
    finally:
        context.close()


def test_no_word_twice_in_a_row():
    context = build(200)
    try:
        trail = sequence(context, 1200)
        adjacent = [(a, b) for a, b in zip(trail, trail[1:]) if a == b]
        assert not adjacent, f"word repeated back to back: {adjacent[:3]}"
    finally:
        context.close()


def test_review_distances_are_measured_in_turns():
    profile = SchedulingProfile(review1_gap=150, review1_jitter=0, review2_gap=306, review2_jitter=0,
                                min_gap_after_review1=120, min_gap_jitter=0)
    context = build(200, profile=profile)
    try:
        first = context.engine.ensure_current()
        word_id = first.word_id
        anchor = context.state.get_word_state(word_id).first_seen_turn
        context.engine.advance()  # credits the first word and schedules review 1
        queue = {word: (no, due) for word, no, due in context.engine.queue_dump()}
        assert word_id in queue, "the learned word must be queued for review"
        assert queue[word_id] == (1, anchor + 150), f"review 1 due at {queue[word_id]}, expected {anchor + 150}"

        # Run far enough to trigger it, then check review 2.
        for _ in range(420):
            step = context.engine.advance()
            if step and step.word_id == word_id and step.review_no == 1:
                assert context.state.get_word_state(word_id).times_shown == 2
                context.engine.advance()  # confirming review 1 is what schedules review 2
                queued = {w: (n, d) for w, n, d in context.engine.queue_dump()}
                assert word_id in queued and queued[word_id][0] == 2, f"review 2 missing: {queued.get(word_id)}"
                assert queued[word_id][1] >= anchor + 306, f"review 2 due at {queued[word_id][1]}"
                break
        else:
            raise AssertionError("review 1 never came back within 420 turns")
    finally:
        context.close()


def test_reviews_never_arrive_early():
    context = build(300)
    try:
        schedule = {}
        for _ in range(900):
            step = context.engine.advance()
            if step is None:
                break
            turn = context.state.turn
            previous = schedule.get(step.word_id)
            if previous is not None and step.is_review:
                assert turn - previous >= 8, f"word {step.word_id} returned after only {turn - previous} turns"
            schedule[step.word_id] = turn
    finally:
        context.close()


def test_restart_restores_the_same_word_without_a_new_turn():
    directory = tempfile.mkdtemp(prefix="avc-test-")
    context = build(80, directory=directory)
    first_word = context.engine.ensure_current()
    turn_before = context.state.turn
    context.close()

    reopened = AvcContext(Path(directory) / "avc.db", SchedulingProfile(), random.Random(7))
    try:
        restored = reopened.engine.current()
        assert restored is not None and restored.word_id == first_word.word_id, "must restore the same word"
        assert reopened.state.turn == turn_before, "restart must not change the turn counter"
        assert restored.times_confirmed == first_word.times_confirmed
        assert reopened.words.count() == 80, "library must survive a restart"
    finally:
        reopened.close()


def test_deselecting_a_level_keeps_history_and_moves_on():
    context = build(60, level="A1")
    other = WordStore(context.db)
    other.insert("advanced", "nâng cao", "B2", "adjective", 1, "test")
    settings = context.settings.load()
    settings.levels = ["A1", "B2"]
    context.settings.replace(settings)

    shown = None
    for _ in range(200):
        step = context.engine.advance()
        if step and step.level == "B2":
            shown = step
            break
    assert shown is not None, "expected a B2 word to appear"
    confirmed_before = context.state.get_word_state(shown.word_id).times_confirmed

    settings = context.settings.load()
    settings.levels = ["A1"]
    context.settings.replace(settings)
    after = context.engine.ensure_current()
    assert after.level == "A1", "must move on to a selected level"
    state = context.state.get_word_state(shown.word_id)
    assert state.times_confirmed == confirmed_before, "deselecting a level must not award a confirmation"
    assert state.last_shown_turn > 0, "the word's history must still be there"
    context.close()


def test_pool_exhaustion_recycles_without_losing_history():
    context = build(3)
    try:
        for _ in range(40):
            context.engine.advance()
        lifetime = [context.state.get_word_state(word.id).lifetime_shown for word in
                    [context.words.find(i + 1) for i in range(3)]]
        cycles = [context.state.get_word_state(word.id).cycle for word in
                  [context.words.find(i + 1) for i in range(3)]]
        assert all(value >= 3 for value in lifetime), f"lifetime counters must not reset: {lifetime}"
        assert all(value >= 2 for value in cycles), f"a second cycle must have started: {cycles}"
        assert context.engine.stats().pool_is_empty is False
    finally:
        context.close()


def test_a_failed_step_leaves_the_database_untouched():
    context = build(50)
    context.engine.ensure_current()
    turn_before = context.state.turn
    pending_before = context.state.pending_word_id

    try:
        with context.db.transaction():
            context.state.turn = turn_before + 99
            raise RuntimeError("simulated crash in the middle of a step")
    except RuntimeError:
        pass

    assert context.state.turn == turn_before, "a rolled-back step must not move the counter"
    assert context.state.pending_word_id == pending_before
    context.close()


def test_soak_thousand_turns():
    context = build(500)
    try:
        seen: dict[int, list[int]] = {}
        for _ in range(1000):
            step = context.engine.advance()
            assert step is not None, "a 500-word pool must not run dry in 1000 turns"
            seen.setdefault(step.word_id, []).append(context.state.turn)
        assert len(seen) >= 300, f"expected broad coverage, saw {len(seen)} words"
        for word_id, turns in seen.items():
            state = context.state.get_word_state(word_id)
            assert state.times_shown <= 3, f"word {word_id} appeared {state.times_shown} times in one cycle"
            for a, b in zip(turns, turns[1:]):
                assert b - a >= 8, f"word {word_id} returned after {b - a} turns"
    finally:
        context.close()


def main() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    failures = []
    for test in tests:
        try:
            test()
            print(f"PASS  {test.__name__}")
        except Exception as exc:
            print(f"FAIL  {test.__name__}: {type(exc).__name__}: {exc}")
            failures.append(test.__name__)
    print(f"\n{len(tests) - len(failures)}/{len(tests)} tests passed  ({now()})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
