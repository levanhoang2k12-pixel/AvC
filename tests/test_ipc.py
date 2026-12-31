"""Regression test for the pipe transport.

The deadlock this guards against: the background answers settings.set from its accept thread and,
in the same breath, broadcasts the new settings to the subscriber connection. A synchronous pipe
handle can only hold one pending operation, so that broadcast used to wait for a read that would
never come, and the Control Center never got its reply.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from avc_core import ipc  # noqa: E402

NAME = "AvC.TransportTest.v1"
EVENTS: list[dict] = []
SEEN: list[float] = []


def handler(line: str, server: ipc.PipeServer) -> str:
    payload = json.loads(line)
    op = payload.get("op")
    if op == ipc.OP_SUBSCRIBE:
        return ipc.response(True, {"subscribed": True})
    if op == ipc.OP_SET_SETTINGS:
        started = time.time()
        server.broadcast(ipc.event(ipc.EVENT_SETTINGS, {"width": 152, "filler": "y" * 400}))
        SEEN.append(round(time.time() - started, 3))
        return ipc.response(True, {"settings": {"width": 152}})
    return ipc.response(False, None, f"unknown op {op}")


def subscribe(client: ipc.PipeClient, stop: threading.Event) -> None:
    client.listen(lambda event: EVENTS.append(event), stop)


def main() -> int:
    server = ipc.PipeServer(NAME, handler=None, instances=4)
    server.handler = lambda line: handler(line, server)
    server.start()

    events_stop = threading.Event()
    subscriber = ipc.PipeClient(NAME)
    thread = threading.Thread(target=subscribe, args=(subscriber, events_stop), daemon=True)
    thread.start()
    time.sleep(0.4)

    caller = ipc.PipeClient(NAME)
    failures = []
    for round_index in range(20):
        started = time.time()
        try:
            data = caller.call(ipc.OP_SET_SETTINGS, {"width": 152})
        except Exception as exc:  # noqa: BLE001 - the test reports what went wrong
            failures.append(f"round {round_index}: {type(exc).__name__}: {exc}")
            break
        elapsed = time.time() - started
        if not data.get("settings"):
            failures.append(f"round {round_index}: empty reply")
        if elapsed > 1.0:
            failures.append(f"round {round_index}: reply took {elapsed:.2f}s")
    time.sleep(0.4)
    events_stop.set()
    server.stop()

    print(f"slowest broadcast: {max(SEEN) if SEEN else 'n/a'}s over {len(SEEN)} rounds")
    print(f"events received by subscriber: {len(EVENTS)}")
    if len(EVENTS) < len(SEEN):
        failures.append(f"subscriber lost {len(SEEN) - len(EVENTS)} of {len(SEEN)} events")
    for failure in failures:
        print("FAIL " + failure)
    if failures:
        return 1
    print("PASS pipe transport: 20 state-changing calls answered while a subscriber was parked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
