"""Contract tests for the bridge protocol (docs/PROTOCOL.md).

These do not test the game. They test the promise the game relies on, because
that promise is the part other people are invited to reimplement: anyone
writing a bridge for their own device should be able to run this file against
it and find out whether they got the contract right.

    python bridge/test_bridge.py

Standard library only, like the bridge itself.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from demo_bridge import DISCONNECTED, SyntheticSource, TurnLog, serve  # noqa: E402

PORT = 8971
BASE = f"http://127.0.0.1:{PORT}"

REQUIRED = {
    "connected": bool,
    "focus": (int, float),
    "calm": (int, float),
    "throttle": (int, float),
    "brake": bool,
    "turns": list,
}


def get_state(path: str = "/state") -> dict:
    with urllib.request.urlopen(BASE + path, timeout=3) as r:
        return json.loads(r.read())


class FlakySource:
    """A source that raises. A real device will, eventually."""

    def read(self) -> dict:
        raise RuntimeError("device unplugged")


class QueueSource:
    """Emits one turn on the first read only, to prove the queue drains."""

    def __init__(self) -> None:
        self.reads = 0

    def read(self) -> dict:
        self.reads += 1
        return {
            "connected": True, "focus": 50.0, "calm": 20.0,
            "throttle": 0.4, "brake": False,
            "turns": ["left"] if self.reads == 1 else [],
        }


class BridgeContract(unittest.TestCase):
    """Runs the real HTTP server, not a mock: the contract is the wire format."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SyntheticSource()
        cls.thread = threading.Thread(
            target=serve, args=(cls.source,), kwargs={"port": PORT}, daemon=True)
        cls.thread.start()
        for _ in range(50):          # server needs a moment to bind
            try:
                get_state()
                return
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.05)
        raise RuntimeError("bridge did not come up")

    def test_state_has_every_required_field_with_the_right_type(self) -> None:
        s = get_state()
        for key, typ in REQUIRED.items():
            self.assertIn(key, s, f"missing field: {key}")
            self.assertIsInstance(s[key], typ, f"wrong type for {key}: {s[key]!r}")

    def test_continuous_values_stay_inside_their_declared_range(self) -> None:
        for _ in range(40):
            s = get_state()
            self.assertGreaterEqual(s["focus"], 0.0)
            self.assertLessEqual(s["focus"], 100.0)
            self.assertGreaterEqual(s["calm"], 0.0)
            self.assertLessEqual(s["calm"], 100.0)
            self.assertGreaterEqual(s["throttle"], 0.0)
            self.assertLessEqual(s["throttle"], 1.0)

    def test_turns_only_ever_contains_left_or_right(self) -> None:
        for _ in range(40):
            for t in get_state()["turns"]:
                self.assertIn(t, ("left", "right"))

    def test_response_is_marked_uncacheable(self) -> None:
        """A cached /state is a car driving on a stale decision."""
        with urllib.request.urlopen(BASE + "/state", timeout=3) as r:
            self.assertEqual(r.headers.get("Content-Type"), "application/json")
            self.assertIn("no-store", (r.headers.get("Cache-Control") or ""))

    def test_the_bridge_also_serves_the_game_so_it_is_same_origin(self) -> None:
        with urllib.request.urlopen(BASE + "/index.html", timeout=3) as r:
            self.assertEqual(r.status, 200)
            self.assertIn(b"<canvas", r.read())

    def test_turns_is_a_queue_that_drains_exactly_once(self) -> None:
        q = QueueSource()
        self.assertEqual(q.read()["turns"], ["left"])
        self.assertEqual(q.read()["turns"], [])
        self.assertEqual(q.read()["turns"], [])

    def test_a_turn_reaches_every_client_even_if_one_response_is_lost(self) -> None:
        port = PORT + 2
        threading.Thread(target=serve, args=(QueueSource(),),
                         kwargs={"port": port}, daemon=True).start()
        polls = []
        for _ in range(50):
            try:
                while len(polls) < 3:
                    with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/state", timeout=3) as r:
                        polls.append(json.loads(r.read()))
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.05)
        self.assertEqual([p["turns"] for p in polls], [["left"], [], []])
        logs = [p["recent_turns"] for p in polls]
        self.assertEqual([e["turn"] for e in logs[0]], ["left"])
        self.assertEqual(logs[0], logs[1])      # same number: not a new turn
        self.assertEqual(logs[0], logs[2])

    def test_turn_numbers_rise_and_old_turns_expire(self) -> None:
        log = TurnLog()
        a, b = log.update(["left", "right"])
        self.assertLess(a["seq"], b["seq"])
        log.KEEP_S = 0.0
        time.sleep(0.01)
        self.assertEqual(log.update([]), [])

    def test_synthetic_throttle_starts_from_zero_without_a_jump(self) -> None:
        s = SyntheticSource()
        s._drift = lambda value, target, rate: value    # hold focus still
        for focus, want in ((20.0, 0.0), (35.0, 0.0), (36.0, 0.015), (100.0, 1.0)):
            s._focus = focus
            self.assertAlmostEqual(s.read()["throttle"], want, places=3)

    def test_a_source_that_raises_reports_disconnected_instead_of_dying(self) -> None:
        """Rule 2 of the protocol: unknown state must read as 'stop'."""
        port = PORT + 1
        threading.Thread(target=serve, args=(FlakySource(),),
                         kwargs={"port": port}, daemon=True).start()
        for _ in range(50):
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/state", timeout=3) as r:
                    s = json.loads(r.read())
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.05)
        else:
            self.fail("flaky bridge did not come up")

        self.assertFalse(s["connected"])
        self.assertEqual(s["throttle"], 0.0)
        self.assertEqual(s["turns"], [])
        self.assertIn("device unplugged", s["detail"])

    def test_disconnected_default_is_itself_a_safe_state(self) -> None:
        self.assertFalse(DISCONNECTED["connected"])
        self.assertEqual(DISCONNECTED["throttle"], 0.0)
        self.assertFalse(DISCONNECTED["brake"])
        self.assertEqual(DISCONNECTED["turns"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
