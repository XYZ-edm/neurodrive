"""
NeuroDrive -- reference bridge.

A "bridge" is any local process that turns a biosignal into the small JSON
contract NeuroDrive consumes (see docs/PROTOCOL.md). NeuroDrive itself never
talks to hardware, so the game does not care whether the numbers come from an
EEG headset, an eye tracker, a heart-rate strap or, as here, a noise generator.

This file ships a SyntheticSource so the repository is runnable with zero
hardware. To drive the game from a real device, write a class exposing the
same `read()` method and pass it to `serve()`:

    from demo_bridge import serve
    serve(MyHeadsetSource(), port=8000)

Run the demo:

    python bridge/demo_bridge.py

then open http://127.0.0.1:8000/ and pick "Live EEG".

Serving the game from this same process keeps everything same-origin, which
avoids both CORS and mixed-content problems. CORS headers are sent anyway so
you can host the page elsewhere during development.
"""

from __future__ import annotations

import collections
import http.server
import json
import os
import random
import socketserver
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SyntheticSource:
    """Stand-in for a real device.

    Produces a plausible-looking control signal: two slow-moving continuous
    values plus occasional discrete turn events. Swap this out for your own
    hardware adapter -- `read()` is the entire interface.
    """

    TURN_EVERY_S = 3.0

    def __init__(self) -> None:
        self._focus = 30.0
        self._calm = 45.0
        self._next_turn = time.monotonic() + self.TURN_EVERY_S
        self._flip = False

    @staticmethod
    def _drift(value: float, target: float, rate: float) -> float:
        moved = value + (target - value) * rate + random.uniform(-1.2, 1.2)
        return max(0.0, min(100.0, moved))

    def read(self) -> dict:
        self._focus = self._drift(self._focus, 68.0, 0.06)
        self._calm = self._drift(self._calm, 34.0, 0.06)

        turns: list[str] = []
        now = time.monotonic()
        if now >= self._next_turn:
            self._next_turn = now + self.TURN_EVERY_S
            turns.append("right" if self._flip else "left")
            self._flip = not self._flip

        # Ramps up from 0 at the edge of the dead zone, so the car eases off.
        throttle = max(0.0, min(1.0, (self._focus - 35.0) / 65.0))

        return {
            "connected": True,
            "focus": round(self._focus, 1),
            "calm": round(self._calm, 1),
            "throttle": round(throttle, 3),
            "brake": self._calm >= 70.0,
            "turns": turns,
            "detail": "synthetic source",
        }


DISCONNECTED = {
    "connected": False,
    "focus": 0.0,
    "calm": 0.0,
    "throttle": 0.0,
    "brake": False,
    "turns": [],
    "detail": "source unavailable",
}


class TurnLog:
    """Numbers each turn and keeps it for a moment instead of sending it once.

    `turns` alone reaches only whoever polls first, so a dropped response or a
    second open tab loses it. With a number on each turn, every client can pick
    out the ones it has not executed yet. Old turns are dropped on purpose: a
    late blink should not steer the car.
    """

    KEEP_S = 1.0

    def __init__(self) -> None:
        # Starting from the clock keeps numbers rising across bridge restarts.
        self._seq = int(time.time() * 1000)
        self._log: collections.deque = collections.deque()

    def update(self, turns) -> list[dict]:
        now = time.monotonic()
        for turn in turns:
            self._seq += 1
            self._log.append((now, {"seq": self._seq, "turn": turn}))
        while self._log and now - self._log[0][0] > self.KEEP_S:
            self._log.popleft()
        return [event for _, event in self._log]


def serve(source, port: int = 8000, host: str = "127.0.0.1") -> None:
    """Serve the game and expose `source.read()` at GET /state."""
    lock = threading.Lock()
    turn_log = TurnLog()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=ROOT, **kwargs)

        def do_GET(self):
            if self.path.split("?")[0] != "/state":
                return super().do_GET()
            try:
                with lock:
                    state = dict(source.read())
                    state["recent_turns"] = turn_log.update(state.get("turns") or [])
            except Exception as exc:  # a flaky device must not kill the server
                state = dict(DISCONNECTED, detail=f"source error: {exc}")
            body = json.dumps(state).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    with Server((host, port), Handler) as httpd:
        print(f"NeuroDrive bridge -> http://{host}:{port}/  (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")


if __name__ == "__main__":
    serve(SyntheticSource())
