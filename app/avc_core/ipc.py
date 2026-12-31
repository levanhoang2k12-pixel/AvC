"""Line-delimited JSON over a Windows named pipe.

The background process is the only writer of learning state, so the Control Center asks it to do
everything instead of opening the database itself. No network port is ever opened, and only the
current user can reach the pipe.

Every handle here is opened for overlapped I/O. A synchronous pipe handle carries only one pending
operation, so the background thread that answers a request would block behind the reader thread that
is parked on the same client. Overlapped calls each get their own event, which lets replies and
pushed events travel on one connection from different threads at the same time.
"""

from __future__ import annotations

import ctypes
import json
import threading
import time
from ctypes import wintypes

from .startup import instance_suffix

# A test run with AVC_INSTANCE_SUFFIX set talks to its own pipe, never to a learner's live instance.
PIPE_NAME = "AvC.Background.v1" + instance_suffix()
MAX_INSTANCES = 8
CONNECT_TIMEOUT_MS = 2000

OP_PING = "ping"
OP_SUBSCRIBE = "subscribe"
OP_STATUS = "status"
OP_STATS = "stats"
OP_SET_SETTINGS = "settings.set"
OP_SET_LEVELS = "settings.levels"
OP_MINI_VISIBILITY = "mini.visibility"
OP_NEXT_WORD = "word.next"
OP_RESET_POSITION = "window.reset"
OP_SYNC_NOW = "sync.now"
OP_QUIT = "app.quit"
OP_DATA_SUMMARY = "data.summary"

EVENT_WORD = "word"
EVENT_SETTINGS = "settings"
EVENT_STATS = "stats"
EVENT_SHUTDOWN = "shutdown"

PIPE_ACCESS_DUPLEX = 0x00000003
FILE_FLAG_OVERLAPPED = 0x40000000
PIPE_TYPE_BYTE = 0x00000000
PIPE_READMODE_BYTE = 0x00000000
PIPE_WAIT = 0x00000000
PIPE_UNLIMITED_INSTANCES = 255
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
ERROR_IO_PENDING = 997
ERROR_PIPE_CONNECTED = 534
ERROR_NO_DATA = 232
ERROR_BROKEN_PIPE = 109
ERROR_FILE_NOT_FOUND = 2
ERROR_PIPE_BUSY = 231
ERROR_MORE_DATA = 234
WAIT_OBJECT_0 = 0
ACCEPT_POLL_MS = 500
READ_CHUNK = 8192

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateNamedPipeW.restype = wintypes.HANDLE
kernel32.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                 wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel32.ConnectNamedPipe.restype = wintypes.BOOL
kernel32.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.ReadFile.restype = wintypes.BOOL
kernel32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel32.WriteFile.restype = wintypes.BOOL
kernel32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.WaitNamedPipeW.restype = wintypes.BOOL
kernel32.WaitNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.GetOverlappedResult.restype = wintypes.BOOL
kernel32.GetOverlappedResult.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                         ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.CancelIoEx.restype = wintypes.BOOL
kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_void_p),
        ("InternalHigh", ctypes.c_void_p),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", wintypes.HANDLE),
    ]


def request(op: str, args: dict | None = None) -> str:
    payload = {"op": op}
    if args is not None:
        payload["args"] = args
    return json.dumps(payload, ensure_ascii=False)


def response(ok: bool, data=None, error: str | None = None) -> str:
    payload: dict = {"ok": ok}
    if data is not None:
        payload["data"] = data
    if error is not None:
        payload["error"] = error
    return json.dumps(payload, ensure_ascii=False)


def event(kind: str, data=None) -> str:
    payload: dict = {"event": kind}
    if data is not None:
        payload["data"] = data
    return json.dumps(payload, ensure_ascii=False)


def _await_completion(handle, overlapped, event_handle, transferred, stop: threading.Event) -> bool:
    """Waits in short slices so a parked reader can still notice that its owner is shutting down."""
    while not stop.is_set():
        if kernel32.WaitForSingleObject(event_handle, ACCEPT_POLL_MS) == WAIT_OBJECT_0:
            return kernel32.GetOverlappedResult(handle, ctypes.byref(overlapped),
                                                ctypes.byref(transferred), False)
    kernel32.CancelIoEx(handle, ctypes.byref(overlapped))
    return False


def _transfer(function, handle, buffer, length: int, stop: threading.Event | None = None) -> int:
    """Runs one overlapped ReadFile or WriteFile and returns the bytes it moved."""
    event_handle = kernel32.CreateEventW(None, True, False, None)
    if not event_handle:
        raise OSError(f"pipe event failed ({ctypes.get_last_error()})")
    overlapped = OVERLAPPED()
    overlapped.hEvent = event_handle
    transferred = wintypes.DWORD()
    try:
        if not function(handle, buffer, length, ctypes.byref(transferred), ctypes.byref(overlapped)):
            error = ctypes.get_last_error()
            if error not in (ERROR_IO_PENDING, ERROR_MORE_DATA):
                raise OSError(f"pipe operation failed ({error})")
        if stop is None:
            done = kernel32.GetOverlappedResult(handle, ctypes.byref(overlapped),
                                                ctypes.byref(transferred), True)
        else:
            done = _await_completion(handle, overlapped, event_handle, transferred, stop)
        if not done:
            raise OSError(f"pipe operation failed ({ctypes.get_last_error()})")
        return transferred.value
    finally:
        kernel32.CloseHandle(event_handle)


def _write_line(handle, text: str) -> None:
    data = (text + "\n").encode("utf-8")
    if _transfer(kernel32.WriteFile, handle, data, len(data)) != len(data):
        raise OSError("pipe write was truncated")


def _read_line(handle, buffer: bytearray, stop: threading.Event | None = None) -> str | None:
    """Returns one complete line, keeping any leftover bytes in the shared buffer."""
    chunk = ctypes.create_string_buffer(READ_CHUNK)
    while b"\n" not in buffer:
        try:
            count = _transfer(kernel32.ReadFile, handle, chunk, READ_CHUNK, stop)
        except OSError:
            return None
        if count == 0:
            return None
        buffer.extend(chunk.raw[:count])
    index = buffer.index(b"\n")
    line = bytes(buffer[:index]).decode("utf-8", "replace")
    del buffer[: index + 1]
    return line


class _Connection:
    """One client endpoint, read by the accept thread and written by whoever broadcasts."""

    def __init__(self, handle):
        self.handle = handle
        self.lock = threading.Lock()
        self.subscribed = False

    def write(self, text: str) -> None:
        with self.lock:
            _write_line(self.handle, text)

    def cancel(self) -> None:
        kernel32.CancelIoEx(self.handle, None)

    def close(self) -> None:
        kernel32.CloseHandle(self.handle)


class PipeServer:
    def __init__(self, name: str = PIPE_NAME, handler=None, instances: int = MAX_INSTANCES):
        self.path = rf"\\.\pipe\{name}"
        self.handler = handler
        self.on_client_connected = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._connections: list[_Connection] = []
        self._threads: list[threading.Thread] = []
        self._instances = instances

    def start(self) -> None:
        for index in range(self._instances):
            thread = threading.Thread(target=self._accept_loop, name=f"AvC.Ipc.{index}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def _create_instance(self):
        return kernel32.CreateNamedPipeW(
            self.path, PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED,
            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT,
            PIPE_UNLIMITED_INSTANCES, 65536, 65536, 0, None)

    def _await_client(self, handle) -> bool:
        """Waits for one client, waking often enough to honour a shutdown request."""
        event_handle = kernel32.CreateEventW(None, True, False, None)
        if not event_handle:
            return False
        overlapped = OVERLAPPED()
        overlapped.hEvent = event_handle
        try:
            if kernel32.ConnectNamedPipe(handle, ctypes.byref(overlapped)):
                return True
            error = ctypes.get_last_error()
            if error == ERROR_PIPE_CONNECTED:
                return True
            if error != ERROR_IO_PENDING:
                return False
            while not self._stop.is_set():
                if kernel32.WaitForSingleObject(event_handle, ACCEPT_POLL_MS) == WAIT_OBJECT_0:
                    result = wintypes.DWORD()
                    return kernel32.GetOverlappedResult(handle, ctypes.byref(overlapped),
                                                        ctypes.byref(result), False)
            kernel32.CancelIoEx(handle, ctypes.byref(overlapped))
            return False
        finally:
            kernel32.CloseHandle(event_handle)

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            handle = self._create_instance()
            if handle is None or handle == INVALID_HANDLE_VALUE:
                self._stop.wait(0.5)
                continue
            if not self._await_client(handle):
                kernel32.CloseHandle(handle)
                continue
            connection = _Connection(handle)
            with self._lock:
                self._connections.append(connection)
            try:
                if self.on_client_connected:
                    self.on_client_connected()
                self._serve(connection)
            finally:
                with self._lock:
                    if connection in self._connections:
                        self._connections.remove(connection)
                connection.close()

    def _serve(self, connection: _Connection) -> None:
        buffer = bytearray()
        while not self._stop.is_set():
            try:
                line = _read_line(connection.handle, buffer)
            except OSError:
                return
            if line is None:
                return
            if not line.strip():
                continue
            try:
                answer = self.handler(line) if self.handler else response(False, None, "no-handler")
            except Exception as exc:  # a bad request must not take the background down
                answer = response(False, None, f"{type(exc).__name__}: {exc}")
            if '"subscribed"' in answer:
                connection.subscribed = True
            try:
                connection.write(answer)
            except OSError:
                return

    def broadcast(self, line: str) -> None:
        """Pushes to subscribers only, so a plain request never has to dodge events."""
        with self._lock:
            connections = [item for item in self._connections if item.subscribed]
        for connection in connections:
            try:
                connection.write(line)
            except OSError:
                with self._lock:
                    if connection in self._connections:
                        self._connections.remove(connection)

    def connected_clients(self) -> int:
        with self._lock:
            return len(self._connections)

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            connections = list(self._connections)
        for connection in connections:
            try:
                connection.cancel()
            except OSError:
                pass


class PipeClient:
    def __init__(self, name: str = PIPE_NAME, timeout_ms: int = CONNECT_TIMEOUT_MS):
        self.path = rf"\\.\pipe\{name}"
        self.timeout_ms = timeout_ms

    def _open(self):
        deadline = time.time() + self.timeout_ms / 1000
        while time.time() < deadline:
            handle = kernel32.CreateFileW(self.path, GENERIC_READ | GENERIC_WRITE, 0, None,
                                          OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
            if handle is not None and handle != INVALID_HANDLE_VALUE:
                return handle
            error = ctypes.get_last_error()
            if error == ERROR_PIPE_BUSY:
                kernel32.WaitNamedPipeW(self.path, 200)
                continue
            time.sleep(0.05)
        raise TimeoutError("AvC background process is not responding.")

    def call(self, op: str, args: dict | None = None) -> dict:
        handle = self._open()
        try:
            _write_line(handle, request(op, args))
            buffer = bytearray()
            payload = self._read_response(handle, buffer)
        finally:
            kernel32.CloseHandle(handle)
        if payload is None:
            raise ConnectionError("AvC background process closed the connection.")
        if not payload.get("ok"):
            raise RuntimeError(f"AvC background refused the request: {payload.get('error')}")
        return payload.get("data") or {}

    @staticmethod
    def _read_response(handle, buffer: bytearray) -> dict | None:
        """Pushed events can overtake the reply on the same pipe, so they are skipped here."""
        while True:
            line = _read_line(handle, buffer)
            if line is None:
                return None
            if not line.strip():
                continue
            payload = json.loads(line)
            if "ok" in payload:
                return payload

    def is_background_running(self) -> bool:
        try:
            return bool(self.call(OP_PING).get("running"))
        except (TimeoutError, ConnectionError, OSError, ValueError):
            return False

    def listen(self, on_event, stop: threading.Event) -> None:
        """Blocks until stopped, reconnecting quietly. AvC never polls the pipe."""
        while not stop.is_set():
            handle = None
            try:
                handle = self._open()
                _write_line(handle, request(OP_SUBSCRIBE))
                buffer = bytearray()
                while not stop.is_set():
                    line = _read_line(handle, buffer, stop)
                    if line is None:
                        break
                    if '"event"' in line:
                        on_event(json.loads(line))
            except (TimeoutError, ConnectionError, OSError, ValueError) as exc:
                from . import paths
                paths.info(f"event pipe ended: {type(exc).__name__}")
            finally:
                if handle is not None:
                    kernel32.CloseHandle(handle)
            if stop.is_set():
                return
            stop.wait(1.0)
