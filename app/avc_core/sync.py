"""Background vocabulary refresh.

One static JSON feed over HTTPS, fetched with urllib: no browser, no tab, no window. It caches what
it downloads, refuses anything whose checksum does not match, resumes an interrupted download,
caps how much it can pull per run, and simply waits when the machine has no connection.
"""

from __future__ import annotations

import hashlib
import json
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .database import Database
from .model import level_from_code
from .packs import PackImporter, read_pack
from .store import StateStore, WordStore, SettingsStore, now

FEED_URL = "https://avo-tiny-english-y9p0xle8zbe.qoder.website/v1/index.json"
KEY_FEED_URL = "feed_url"
KEY_LAST_ATTEMPT = "sync_last_attempt"
KEY_LAST_RESULT = "sync_last_result"
KEY_ETAG = "sync_etag"

MIN_INTERVAL_SECONDS = 6 * 60 * 60
MAX_PACK_BYTES = 6 * 1024 * 1024
MAX_BYTES_PER_RUN = 24 * 1024 * 1024
TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class SyncResult:
    state: str
    imported: int
    detail: str
    rejected: int = 0

    def to_dict(self) -> dict:
        return {"state": self.state, "imported": self.imported,
                "rejected": self.rejected, "detail": self.detail}


class VocabSyncService:
    def __init__(self, db: Database, words: WordStore, state: StateStore, settings: SettingsStore):
        self.db = db
        self.words = words
        self.state = state
        self.settings = settings
        self.importer = PackImporter(db, words, state)

    @property
    def feed_url(self) -> str:
        return self.db.get_meta(KEY_FEED_URL) or FEED_URL

    def status(self) -> SyncResult:
        last = self.db.get_meta(KEY_LAST_RESULT)
        if not last:
            return SyncResult("never", 0, "chưa đồng bộ lần nào")
        state, _, detail = last.partition(":")
        attempt = self.db.long_meta(KEY_LAST_ATTEMPT, 0)
        return SyncResult(state, 0, f"{detail} (lần trước {_format_age(attempt)})")

    def run(self, forced: bool = False) -> SyncResult:
        settings = self.settings.load()
        if not settings.auto_sync and not forced:
            return self._record(SyncResult("off", 0, "tự đồng bộ đang tắt"))
        if not forced and self._too_soon():
            return self._record(SyncResult("idle", 0, "chưa tới lịch đồng bộ"))

        self.db.set_meta(KEY_LAST_ATTEMPT, str(int(now_epoch())))
        try:
            feed = self._fetch_feed()
            if feed is None:
                return self._record(SyncResult("uptodate", 0, "kho từ vựng đã mới nhất"))
            return self._record(self._import_feed(feed))
        except urllib.error.HTTPError as exc:
            # A server that answered is not a missing connection: say which one it was.
            paths.info(f"Sync postponed, the feed answered HTTP {exc.code}")
            return self._record(SyncResult("unreachable", 0, f"kho từ trả lời HTTP {exc.code}"))
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
            # No network is a normal state for AvC: teaching continues from the offline packs.
            paths.info(f"Sync postponed, no connection ({type(exc).__name__})")
            return self._record(SyncResult("offline", 0, "không có kết nối mạng"))
        except Exception as exc:
            paths.error("Vocabulary sync failed", exc)
            return self._record(SyncResult("error", 0, type(exc).__name__))

    def _too_soon(self) -> bool:
        last = self.db.long_meta(KEY_LAST_ATTEMPT, 0)
        return last > 0 and now_epoch() - last < MIN_INTERVAL_SECONDS

    def _fetch_feed(self):
        """Returns the pack list, or None when the feed says nothing has changed."""
        request = urllib.request.Request(self.feed_url, headers={"User-Agent": f"AvC/{paths.VERSION}"})
        etag = self.db.get_meta(KEY_ETAG)
        if etag:
            request.add_header("If-None-Match", etag)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as handle:
                new_etag = handle.headers.get("ETag")
                if new_etag:
                    self.db.set_meta(KEY_ETAG, new_etag)
                body = handle.read(MAX_BYTES_PER_RUN)
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return None
            raise  # an answered request is not a missing connection; run() says which code it was
        document = json.loads(body.decode("utf-8"))
        return document.get("packs") or []

    def _import_feed(self, packs: list) -> SyncResult:
        imported = rejected = 0
        budget = MAX_BYTES_PER_RUN

        for entry in packs:
            level = level_from_code(entry.get("level"))
            url = entry.get("url") or ""
            sha = entry.get("sha256") or ""
            size = int(entry.get("bytes") or 0)

            if not level or not url:
                rejected += 1
                continue
            if size <= 0 or size > MAX_PACK_BYTES or size > budget:
                rejected += 1
                continue
            # The stored checksum is the only honest "already have this exact pack". The database keeps
            # words from older pack versions and never deletes them, so a local word count can be above
            # or below the feed count for reasons that have nothing to do with freshness.
            if self._hash_matches(level, sha):
                continue

            local = self._download(_absolute(self.feed_url, url), level, sha)
            if local is None:
                rejected += 1
                continue
            budget -= size

            pack = read_pack(local)
            try:
                if not pack or level_from_code(pack.get("level")) != level or not pack.get("words"):
                    rejected += 1
                    continue
                report = self.importer.import_pack(pack)
                imported += report.inserted
                rejected += report.rejected
                self.db.set_meta(f"sync_hash_{level}", sha)
            finally:
                _try_delete(local)

        detail = f"+{imported} từ" if imported else "không có từ mới"
        return SyncResult("ok", imported, detail, rejected)

    def _hash_matches(self, level: str, sha: str) -> bool:
        return bool(sha) and self.db.get_meta(f"sync_hash_{level}") == sha

    def _download(self, url: str, level: str, expected_sha: str) -> Path | None:
        paths.sync_cache_dir().mkdir(parents=True, exist_ok=True)
        target = paths.sync_cache_dir() / f"{level.lower()}.json"
        part = target.with_suffix(target.suffix + ".part")

        offset = part.stat().st_size if part.exists() else 0
        if offset > MAX_PACK_BYTES:
            _try_delete(part)
            offset = 0

        request = urllib.request.Request(url, headers={"User-Agent": f"AvC/{paths.VERSION}"})
        if offset:
            request.add_header("Range", f"bytes={offset}-")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as handle:
                partial = handle.status == 206 and offset > 0
                if handle.status in (200, 206):
                    with part.open("ab" if partial else "wb") as sink:
                        while True:
                            chunk = handle.read(65536)
                            if not chunk:
                                break
                            sink.write(chunk)
                            if sink.tell() > MAX_PACK_BYTES:
                                raise OSError("pack too large")
                else:
                    return None
        except urllib.error.HTTPError as exc:
            if exc.code == 416:  # the cached part is already the whole file
                pass
            else:
                paths.info(f"Download of {level} failed: HTTP {exc.code}")
                return None
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            paths.info(f"Download of {level} interrupted, it will resume ({type(exc).__name__})")
            return None

        if not part.exists():
            return None
        digest = hashlib.sha256(part.read_bytes()).hexdigest()
        if expected_sha and digest != expected_sha.lower():
            paths.info(f"Checksum mismatch for {level}: ignored")
            _try_delete(part)
            self.state.add_event(self.state.turn, None, "sync-checksum-mismatch", now())
            return None

        part.replace(target)
        return target

    def _record(self, result: SyncResult) -> SyncResult:
        self.db.set_meta(KEY_LAST_RESULT, f"{result.state}:{result.detail}")
        if result.state in ("ok", "error"):
            self.state.add_event(self.state.turn, None, f"sync-{result.state}", now())
        paths.info(f"Sync {result.state}: {result.detail} (imported {result.imported}, rejected {result.rejected})")
        return result


def _absolute(base: str, url: str) -> str:
    if url.startswith("http"):
        return url
    return base.rsplit("/", 1)[0] + "/" + url.lstrip("/")


def now_epoch() -> float:
    return time.time()


def _try_delete(path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        paths.error("Cache cleanup failed", exc)


def _format_age(epoch: float) -> str:
    if epoch <= 0:
        return "không rõ"
    seconds = max(0, time.time() - epoch)
    if seconds < 3600:
        return f"{int(seconds // 60)} phút trước"
    if seconds < 86400:
        return f"{int(seconds // 3600)} giờ trước"
    return f"{int(seconds // 86400)} ngày trước"
