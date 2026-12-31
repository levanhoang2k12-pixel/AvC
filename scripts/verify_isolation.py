"""Two real AvC backgrounds, two databases, one loopback feed, no shared learning state."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "website" / "dist"
sys.path.insert(0, str(ROOT / "app"))

from avc_core import ipc  # noqa: E402

results: list[tuple[str, bool, str]] = []
requests: list[dict] = []
requests_lock = threading.Lock()


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


class FeedHandler(BaseHTTPRequestHandler):
    directory = DIST
    log_message = lambda *args: None

    def _record(self, body_bytes: int = 0) -> None:
        with requests_lock:
            requests.append({
                "method": self.command,
                "path": self.path,
                "headers": {key.lower(): value for key, value in self.headers.items()},
                "bodyBytes": body_bytes,
            })

    def _serve(self, send_body: bool = True) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length) if length else b""
        self._record(len(body))
        parsed = urlsplit(self.path)
        relative = unquote(parsed.path).lstrip("/")
        target = (self.directory / relative).resolve()
        if self.directory.resolve() not in target.parents or not target.is_file():
            self.send_error(404)
            return
        payload = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("ETag", '"isolation-feed-1"')
        self.end_headers()
        if send_body:
            self.wfile.write(payload)

    def do_GET(self) -> None:
        self._serve()

    def do_HEAD(self) -> None:
        self._serve(send_body=False)

    def _reject(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length) if length else b""
        self._record(len(body))
        self.send_response(405)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_POST = _reject
    do_PUT = _reject
    do_PATCH = _reject
    do_DELETE = _reject
    do_OPTIONS = _reject


def serve() -> tuple[ThreadingHTTPServer, threading.Thread, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FeedHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}/v1/index.json"


def preseed(data: Path, levels: list[str], feed_url: str) -> None:
    data.mkdir(parents=True)
    connection = sqlite3.connect(data / "avc.db")
    try:
        connection.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);")
        settings = {
            "levels": levels,
            "mini_enabled": False,
            "show_mini_on_startup": False,
            "auto_sync": True,
            "start_with_windows": False,
        }
        rows = {
            "settings": json.dumps(settings),
            "feed_url": feed_url,
            "turn": "0",
            "pending_word_id": "",
            "last_word_id": "",
        }
        connection.executemany(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value;",
            rows.items(),
        )
        connection.commit()
    finally:
        connection.close()


def launch(label: str, data: Path) -> tuple[subprocess.Popen, ipc.PipeClient, str]:
    suffix = f".isolation-{label.lower()}-{os.getpid()}"
    env = dict(
        os.environ,
        QT_QPA_PLATFORM="offscreen",
        AVC_DATA_DIR=str(data),
        AVC_INSTANCE_SUFFIX=suffix,
    )
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "app" / "avc_background" / "main.py")],
        cwd=str(ROOT.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        text=True,
    )
    return process, ipc.PipeClient(name=f"AvC.Background.v1{suffix}"), suffix


def wait_ready(process: subprocess.Popen, client: ipc.PipeClient, data: Path) -> dict:
    deadline = time.monotonic() + 40
    last_error = "chưa có phản hồi"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            error = process.stderr.read() if process.stderr else ""
            raise RuntimeError(f"tiến trình thoát sớm ({process.returncode}): {error.strip()}")
        try:
            ping = client.call(ipc.OP_PING)
            status = client.call(ipc.OP_STATUS)
            if ping.get("pid") == process.pid and Path(status["dataDir"]).resolve() == (data / "avc.db").resolve():
                return status
            last_error = (
                f"pid {ping.get('pid')} != {process.pid} hoặc "
                f"db {status.get('dataDir')} != {(data / 'avc.db').resolve()}"
            )
        except (TimeoutError, ConnectionError, OSError, RuntimeError) as exc:
            last_error = str(exc)
        time.sleep(0.1)
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    error = process.stderr.read() if process.stderr else ""
    raise TimeoutError(f"AvC không sẵn sàng sau 40 giây: {last_error}; stderr={error.strip()}")


def wait_sync(client: ipc.PipeClient) -> dict:
    deadline = time.monotonic() + 30
    status = client.call(ipc.OP_STATUS)
    while status.get("syncState") == "never" and time.monotonic() < deadline:
        time.sleep(0.1)
        status = client.call(ipc.OP_STATUS)
    if status.get("syncState") not in {"ok", "uptodate"}:
        raise RuntimeError(f"đồng bộ không đạt: {status.get('syncState')}")
    return status


def database_snapshot(data: Path) -> dict:
    connection = sqlite3.connect(f"file:{data / 'avc.db'}?mode=ro", uri=True, timeout=5)
    try:
        meta = dict(connection.execute(
            "SELECT key,value FROM meta WHERE key IN ('turn','pending_word_id','last_word_id');"
        ))
        events = connection.execute("SELECT COUNT(*) FROM events;").fetchone()[0]
        seen = connection.execute("SELECT COUNT(*) FROM word_state;").fetchone()[0]
        confirmed = connection.execute(
            "SELECT COUNT(*) FROM word_state WHERE times_confirmed > 0;"
        ).fetchone()[0]
        return {
            "turn": int(meta.get("turn", "0") or 0),
            "pending": int(meta.get("pending_word_id", "0") or 0),
            "last": int(meta.get("last_word_id", "0") or 0),
            "events": events,
            "seen": seen,
            "confirmed": confirmed,
        }
    finally:
        connection.close()


def fingerprint(status: dict, data: Path) -> dict:
    word = status.get("word") or {}
    return {
        **database_snapshot(data),
        "wordId": word.get("wordId"),
        "appearance": word.get("appearance"),
        "levels": status.get("settings", {}).get("levels"),
    }


def stop(process: subprocess.Popen, client: ipc.PipeClient) -> None:
    if process.poll() is not None:
        return
    try:
        client.call(ipc.OP_QUIT)
    except (TimeoutError, ConnectionError, OSError, RuntimeError):
        pass
    try:
        process.wait(timeout=10)
        return
    except subprocess.TimeoutExpired:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def main() -> int:
    if not (DIST / "v1" / "index.json").is_file():
        print("Thiếu website/dist/v1/index.json")
        return 1

    server, server_thread, feed_url = serve()
    children: list[tuple[subprocess.Popen, ipc.PipeClient]] = []
    temporary = tempfile.TemporaryDirectory(prefix="avc-isolation-", ignore_cleanup_errors=True)
    try:
        root = Path(temporary.name)
        data_a, data_b = root / "may-A", root / "may-B"
        preseed(data_a, ["A1"], feed_url)
        preseed(data_b, ["A2"], feed_url)

        process_a, client_a, suffix_a = launch("A", data_a)
        children.append((process_a, client_a))
        time.sleep(1)
        ready_a = wait_ready(process_a, client_a, data_a)
        process_b, client_b, suffix_b = launch("B", data_b)
        children.append((process_b, client_b))
        time.sleep(1)
        ready_b = wait_ready(process_b, client_b, data_b)
        check(
            "Hai tiến trình AvC thật khởi động độc lập",
            ready_a["pid"] == process_a.pid and ready_b["pid"] == process_b.pid
            and ready_a["pid"] != ready_b["pid"] and suffix_a != suffix_b,
            f"PID {process_a.pid} / {process_b.pid}, pipe {suffix_a} / {suffix_b}",
        )
        check(
            "Hai máy có thư mục dữ liệu và SQLite khác nhau",
            Path(ready_a["dataDir"]).resolve() == (data_a / "avc.db").resolve()
            and Path(ready_b["dataDir"]).resolve() == (data_b / "avc.db").resolve()
            and (data_a / "avc.db").is_file() and (data_b / "avc.db").is_file(),
            f"{data_a.name}/avc.db ≠ {data_b.name}/avc.db",
        )

        synced_a = wait_sync(client_a)
        synced_b = wait_sync(client_b)
        check(
            "Cả hai máy đồng bộ từ vựng thành công",
            synced_a["syncState"] in {"ok", "uptodate"}
            and synced_b["syncState"] in {"ok", "uptodate"},
            f"A={synced_a['syncState']}, B={synced_b['syncState']}",
        )

        before_a = fingerprint(synced_a, data_a)
        before_b = fingerprint(synced_b, data_b)
        check(
            "Trình độ và tiến độ ban đầu không bị trộn",
            before_a["levels"] == ["A1"] and before_b["levels"] == ["A2"]
            and before_a["turn"] == before_b["turn"] == 0,
            f"A={before_a['levels']} lượt {before_a['turn']}, "
            f"B={before_b['levels']} lượt {before_b['turn']}",
        )

        next_a = client_a.call(ipc.OP_NEXT_WORD)
        after_a = fingerprint(client_a.call(ipc.OP_STATUS), data_a)
        untouched_b = fingerprint(client_b.call(ipc.OP_STATUS), data_b)
        check(
            "Bấm mũi tên ở máy A không chuyển từ ở máy B",
            bool(next_a) and after_a["turn"] == before_a["turn"] + 1
            and after_a["wordId"] != before_a["wordId"] and untouched_b == before_b,
            f"A: lượt {before_a['turn']}→{after_a['turn']}, "
            f"B vẫn lượt {untouched_b['turn']}, từ {untouched_b['wordId']}",
        )

        next_b = client_b.call(ipc.OP_NEXT_WORD)
        after_b = fingerprint(client_b.call(ipc.OP_STATUS), data_b)
        untouched_a = fingerprint(client_a.call(ipc.OP_STATUS), data_a)
        check(
            "Bấm mũi tên ở máy B không chuyển từ ở máy A",
            bool(next_b) and after_b["turn"] == before_b["turn"] + 1
            and after_b["wordId"] != before_b["wordId"] and untouched_a == after_a,
            f"B: lượt {before_b['turn']}→{after_b['turn']}, "
            f"A vẫn lượt {untouched_a['turn']}, từ {untouched_a['wordId']}",
        )

        with requests_lock:
            observed = list(requests)
        methods = {item["method"] for item in observed}
        forbidden_headers = {
            "authorization", "proxy-authorization", "cookie", "set-cookie",
            "x-user-id", "x-instance-id", "x-device-id",
        }
        header_names = {key for item in observed for key in item["headers"]}
        paths = [urlsplit(item["path"]).path for item in observed]
        queries = [urlsplit(item["path"]).query for item in observed]
        index_requests = paths.count("/v1/index.json")
        allowed_paths = all(
            path == "/v1/index.json" or path.startswith("/v1/packs/")
            for path in paths
        )
        check(
            "Đồng bộ chỉ gửi GET không danh tính và không upload tiến độ",
            bool(observed) and methods == {"GET"} and not (header_names & forbidden_headers)
            and not any(queries) and all(item["bodyBytes"] == 0 for item in observed)
            and allowed_paths and index_requests >= 2,
            f"{len(observed)} request, method={sorted(methods)}, "
            f"{index_requests} lần đọc feed, 0 cookie/token/query/body",
        )
    finally:
        for process, client in reversed(children):
            stop(process, client)
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)
        temporary.cleanup()

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} kiểm tra đạt "
          f"({time.strftime('%Y-%m-%d %H:%M:%S')})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
