# The bridge protocol

NeuroDrive never touches hardware. It polls one endpoint and renders whatever
it gets back. Anything that can serve that endpoint can drive the car — an EEG
headset, an eye tracker, a game controller, a script replaying a recording.

That process is called a **bridge**.

```
┌──────────────┐   device-specific    ┌────────────┐   JSON over HTTP   ┌────────────┐
│  your device │ ───────────────────► │   bridge   │ ─────────────────► │ NeuroDrive │
└──────────────┘   (your problem)     └────────────┘   (this contract)  └────────────┘
```

## The endpoint

```
GET /state  →  200 application/json
```

Polled roughly 10× per second. It must be cheap and must never block.

```json
{
  "connected": true,
  "focus": 62.5,
  "calm": 31.0,
  "throttle": 0.5,
  "brake": false,
  "turns": ["left"],
  "detail": "optional human-readable status"
}
```

| field | type | meaning |
|---|---|---|
| `connected` | bool | Is the signal trustworthy **right now**? When `false`, the car stops and every other field is ignored. |
| `focus` | 0–100 | Continuous "engagement" level. Display only. |
| `calm` | 0–100 | Continuous "relaxation" level. Display only. |
| `throttle` | 0.0–1.0 | How hard to drive forward. |
| `brake` | bool | Overrides `throttle` completely. |
| `turns` | array | Discrete 90° steering events: `"left"` / `"right"`. |
| `recent_turns` | array | Optional. The last second of turns, numbered: `{"seq": 12, "turn": "left"}`. |
| `detail` | string | Optional. Shown to the user when disconnected. |

## Two rules that matter

**1. `turns` is a queue you must drain.**

Each event is consumed exactly once. Return the events that occurred *since the
last poll*, then clear your buffer. Do not re-send an event on the next poll —
the car would spin. If two events arrive between polls, return both, in order.

Sent only once, a turn is lost if that response is lost, or if a second open tab
polls first. `serve()` fixes this for you: it copies each turn into
`recent_turns` with a number and repeats it for one second, and the game runs
only the numbers it has not seen. Your `read()` does not change. If you write
your own server you can leave the field out (the game then uses `turns`). If you
send it, `seq` must keep rising, even after a restart.

**2. `connected: false` means stop, not coast.**

A bridge should report `false` whenever signal quality drops below whatever bar
it sets, not just when the device unplugs. Reporting a stale-but-plausible
value is worse than reporting nothing: NeuroDrive parks the car on `false`, and
that is the intended safe state. The same contract is meant to drive a physical
vehicle, where "keep doing the last thing you understood" is the dangerous
default.

## Why continuous *and* discrete

Continuous mental state is smooth but slow and noisy — good for a throttle,
useless as a button. Discrete events are sharp and intentional — good for a
command, useless as an axis. NeuroDrive splits them on purpose:

- **Continuous** (`throttle`, `brake`) — *how much*.
- **Discrete** (`turns`) — *what to do*.

Mapping a noisy continuous signal onto a discrete decision is where naive BCI
demos fall apart. Keeping the two channels separate is the single most useful
design choice in this project.

## Writing your own

Start from [`bridge/demo_bridge.py`](../bridge/demo_bridge.py). It ships a
`SyntheticSource` so the repo runs with no hardware; replace it with your own
class exposing one method:

```python
class MySource:
    def read(self) -> dict:
        ...  # talk to your device
        return {
            "connected": True,
            "focus": 60.0,
            "calm": 30.0,
            "throttle": 0.5,
            "brake": False,
            "turns": [],
        }

from demo_bridge import serve
serve(MySource(), port=8000)
```

Serving the game from the bridge process keeps everything same-origin. If you
host the page separately, note that a browser will refuse an `https://` page
calling `http://127.0.0.1` — serve the page over plain HTTP locally instead.

## Calibration is your job

The contract takes `throttle` and `brake` already decided. Turning raw biosignal
into those booleans and floats — thresholds, hysteresis, smoothing, per-person
baselines, artifact rejection — happens inside your bridge, because it depends
entirely on your hardware and your body. There are no universal numbers here,
and any project that hands you some is guessing.
