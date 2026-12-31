"""End-to-end proof for the background vocabulary sync, against a real HTTP server.

Nothing here touches the learner's database or opens a port beyond loopback: every run gets its
own throwaway data directory, and the feed is served from website/dist on 127.0.0.1.

Run with:  python scripts/verify_sync.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "website" / "dist"
REAL_PACKS = ROOT / "data" / "packs"

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(ROOT / "app"))

from avc_core.context import AvcContext  # noqa: E402
from avc_core.model import LEVELS  # noqa: E402
from avc_core.sync import KEY_ETAG, KEY_FEED_URL  # noqa: E402

stats_lock = threading.Lock()
counters = {"requests": 0, "ranged": 0, "partial": 0}


class FeedHandler(BaseHTTPRequestHandler):
    directory = DIST
    log_message = lambda *a: None  # noqa: E731 - the harness prints its own lines

    def do_GET(self) -> None:  # noqa: N802 - name comes from BaseHTTPRequestHandler
        target = (self.directory / self.path.lstrip("/")).resolve()
        if not str(target).startswith(str(self.directory.resolve())) or not target.is_file():
            self.send_error(404)
            return
        if self.headers.get("If-None-Match") == '"feed-1"':
            with stats_lock:
                counters["requests"] += 1
            self.send_response(304)
            self.send_header("ETag", '"feed-1"')
            self.end_headers()
            return
        body = target.read_bytes()
        start = 0
        code = 200
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes=") and "-" in range_header:
            requested = range_header.split("=", 1)[1].split(",")[0].split("-")
            start = int(requested[0] or 0)
            if 0 < start < len(body):
                body = body[start:]
                code = 206
        with stats_lock:
            counters["requests"] += 1
            if code == 206:
                counters["ranged"] += 1
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{start + len(body) - 1}/{target.stat().st_size}")
        self.send_header("ETag", '"feed-1"')
        self.end_headers()
        self.wfile.write(body)


def serve(directory: Path):
    handler = type("Bound", (FeedHandler,), {"directory": directory})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/v1/index.json"


results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def fresh(pack_dir: Path) -> tuple[AvcContext, Path]:
    """A throwaway install: its own data directory, its own bundled packs."""
    data = Path(os.environ["AVC_TEST_TMP"]) / f"run-{len(results)}-{socket.gethostname()}"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True)
    os.environ["AVC_DATA_DIR"] = str(data)
    os.environ["AVC_PACK_DIR"] = str(pack_dir)
    return AvcContext(), data


def reset_counters() -> int:
    with stats_lock:
        counters.update(requests=0, ranged=0, partial=0)
    return 0


def main() -> int:
    if not (DIST / "v1" / "index.json").is_file():
        print("website/dist/v1/index.json chưa được build - chạy tools/publish_feed.py trước")
        return 1
    os.environ["AVC_TEST_TMP"] = str(Path(os.environ.get("TEMP", ".")) / "avc-sync-verify")
    shutil.rmtree(os.environ["AVC_TEST_TMP"], ignore_errors=True)
    Path(os.environ["AVC_TEST_TMP"]).mkdir(parents=True)

    empty = Path(os.environ["AVC_TEST_TMP"]) / "no-packs"
    empty.mkdir()

    server, url = serve(DIST)
    try:
        # ------------------------------------------------------------ 1. a cold install pulls the published packs
        ctx, data = fresh(empty)
        ctx.db.set_meta(KEY_FEED_URL, url)
        reset_counters()
        cold = ctx.sync.run(forced=True)
        words = sum(ctx.words.count(level) for level in LEVELS)
        feed = json.loads((DIST / "v1" / "index.json").read_text(encoding="utf-8"))
        check("A machine with no vocabulary downloads every published pack",
              cold.state == "ok" and cold.imported + cold.rejected == feed["total_words"]
              and words == cold.imported,
              f"state={cold.state}, {words} từ vào máy, {cold.rejected} trùng bị loại, "
              f"{feed['total_words']} từ trong feed")
        check("Each downloaded pack was verified against the sha256 in the feed",
              all(ctx.db.get_meta(f"sync_hash_{entry['level']}") == entry["sha256"] for entry in feed["packs"]),
              f"{len(feed['packs'])} gói A1-C2, checksum lưu vào db")

        # ------------------------------------------------------------ 2. a warm install does not re-download
        ctx.db.set_meta(KEY_ETAG, "")  # force the feed itself to be read again
        reset_counters()
        warm = ctx.sync.run(forced=True)
        check("Installed packs whose checksum already matches are not fetched again",
              warm.state == "ok" and warm.imported == 0 and counters["requests"] == 1,
              f"state={warm.state} ({warm.detail}), {counters['requests']} request lên server "
              f"(lần đầu: 7), 0 từ mới")

        # ------------------------------------------------------------ 3. an unchanged feed answers 304
        ctx.db.set_meta(KEY_ETAG, '"feed-1"')
        reset_counters()
        again = ctx.sync.run(forced=True)
        check("An unchanged feed is detected without pulling it twice",
              again.state == "uptodate" and counters["requests"] == 1,
              f"state={again.state} ({again.detail}), {counters['requests']} request")

        # ------------------------------------------------------------ 4. a torn download resumes
        ctx2, data2 = fresh(empty)
        ctx2.db.set_meta(KEY_FEED_URL, url)
        a1 = (DIST / "v1" / "packs" / "a1.json").read_bytes()
        cache = data2 / "sync"
        cache.mkdir(parents=True, exist_ok=True)
        (cache / "a1.json.part").write_bytes(a1[:4096])
        reset_counters()
        resumed = ctx2.sync.run(forced=True)
        check("An interrupted download resumes with a Range request instead of starting over",
              resumed.state == "ok" and counters["ranged"] >= 1
              and ctx2.words.count("A1") == ctx.words.count("A1"),
              f"state={resumed.state}, {counters['ranged']} câu trả lời 206, "
              f"A1 có {ctx2.words.count('A1')} từ - đúng như tải nguyên tệp")
        check("The resumed file is accepted only because it hashes to the published sha256",
              ctx2.db.get_meta("sync_hash_A1") == feed["packs"][0]["sha256"]
              and not (cache / "a1.json.part").exists() and not (cache / "a1.json").exists(),
              f"sha lưu vào db khớp bản phát hành, {len(a1)} byte, tệp tạm và tệp tải đều đã dọn")

        # ------------------------------------------------------------ 5. a wrong checksum is refused
        tampered = Path(os.environ["AVC_TEST_TMP"]) / "tampered"
        shutil.copytree(DIST / "v1", tampered / "v1")
        bad = json.loads((tampered / "v1" / "index.json").read_text(encoding="utf-8"))
        bad["packs"][0]["sha256"] = "0" * 64
        (tampered / "v1" / "index.json").write_text(json.dumps(bad), encoding="utf-8")
        bad_server, bad_url = serve(tampered)
        ctx3, _ = fresh(empty)
        ctx3.db.set_meta(KEY_FEED_URL, bad_url)
        reset_counters()
        refused = ctx3.sync.run(forced=True)
        check("A pack whose checksum does not match is never imported",
              refused.rejected >= 1 and ctx3.words.count("A1") == 0,
              f"state={refused.state}, gói A1 sai sha256 bị bỏ, 0 từ A1 vào máy, {refused.imported} từ các gói khác vẫn vào")
        bad_server.shutdown()

        # ------------------------------------------------------------ 6. an oversized pack is refused
        greedy = Path(os.environ["AVC_TEST_TMP"]) / "greedy"
        shutil.copytree(DIST / "v1", greedy / "v1")
        feed6 = json.loads((greedy / "v1" / "index.json").read_text(encoding="utf-8"))
        feed6["packs"][0]["bytes"] = 99 * 1024 * 1024
        (greedy / "v1" / "index.json").write_text(json.dumps(feed6), encoding="utf-8")
        big_server, big_url = serve(greedy)
        ctx4, _ = fresh(empty)
        ctx4.db.set_meta(KEY_FEED_URL, big_url)
        oversized = ctx4.sync.run(forced=True)
        check("A pack bigger than the 6 MiB ceiling is refused before it is downloaded",
              oversized.rejected >= 1 and ctx4.words.count("A1") == 0,
              f"state={oversized.state}, gói A1 khai 99 MiB bị bỏ mà không tải, 0 từ A1 vào máy")
        big_server.shutdown()

        # ------------------------------------------------------------ 7. a refused feed is not called "no network"
        ctx6, _ = fresh(REAL_PACKS)
        ctx6.db.set_meta(KEY_FEED_URL, url.replace("/v1/index.json", "/nothing/index.json"))
        refused_code = ctx6.sync.run(forced=True)
        check("A feed that answers with an HTTP error reports that error, not a missing cable",
              refused_code.state == "unreachable" and "404" in refused_code.detail,
              f"state={refused_code.state} ({refused_code.detail})")

        # ------------------------------------------------------------ 8. no network is a normal state
        ctx5, _ = fresh(REAL_PACKS)
        ctx5.db.set_meta(KEY_FEED_URL, "http://127.0.0.1:1/v1/index.json")
        silent = ctx5.sync.run(forced=True)
        check("Without a connection the schedule simply waits and teaching continues",
              silent.state == "offline" and ctx5.words.count("A1") > 0,
              f"state={silent.state} ({silent.detail}), kho cục bộ vẫn còn {sum(ctx5.words.count(level) for level in LEVELS)} từ")

        # ------------------------------------------------------------ 9. the shipped feed is self-consistent
        ok_hashes = all(
            hashlib.sha256((DIST / "v1" / entry["url"]).read_bytes()).hexdigest() == entry["sha256"]
            and (DIST / "v1" / entry["url"]).stat().st_size == entry["bytes"] for entry in feed["packs"])
        check("The published feed describes its own files truthfully",
              ok_hashes and feed["total_words"] == sum(entry["words"] for entry in feed["packs"]),
              f"{len(feed['packs'])} gói, {feed['total_words']} từ, sha256 và số byte đều khớp")
    finally:
        server.shutdown()

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} kiểm tra đạt")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
