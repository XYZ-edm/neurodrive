<div align="center">

<img src="assets/hero.svg" alt="NeuroDrive" width="100%">

**A maze you escape with your mind.**
Focus is the throttle. Calm is the brake. Blinks are the steering wheel.
No hands needed, so it could be fun for people with paralysis or other disabilities too.

<a href="https://XYZ-edm.github.io/neurodrive/"><img alt="play in browser" src="https://img.shields.io/badge/play-in%20your%20browser-45e08a?style=for-the-badge"></a>

<a href="#quick-start"><img alt="no dependencies" src="https://img.shields.io/badge/dependencies-none-45e08a?style=flat-square"></a>
<a href="#quick-start"><img alt="python" src="https://img.shields.io/badge/python-3.9%2B-4aa3ff?style=flat-square"></a>
<a href="#the-contract-is-tested"><img alt="tests" src="https://img.shields.io/badge/contract%20tests-11%2F11-45e08a?style=flat-square"></a>
<a href="docs/PROTOCOL.md"><img alt="protocol" src="https://img.shields.io/badge/bring%20your%20own-device-ffd166?style=flat-square"></a>
<a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-8b93a7?style=flat-square"></a>

</div>

---

## The idea

Most brain-controlled demos try to steer with concentration alone. It does not
work. Concentration is a slow, noisy, drifting signal &mdash; a decent *dial*, and a
terrible *button*. Push it into doing both jobs and you get a vehicle that
wanders while you strain at it.

NeuroDrive splits the problem in two:

|  | signal | feels like | drives |
|---|---|---|---|
| **Continuous** | focus / calm | a dial you lean on | throttle, brake |
| **Discrete** | blinks | a button you press | 90&deg; turns |

Blinks are deliberate, unambiguous, and land within milliseconds. Giving them
the *decisions* &mdash; and leaving mental state to handle *speed* &mdash; is what turns
the thing from a science demo into something you can actually play.

<div align="center">
<img src="assets/preview.svg" alt="NeuroDrive interface" width="88%">
</div>

## A game without hands

With a headset, NeuroDrive needs no hands, no controller and no voice. That
could make it a fun game for people who are paralyzed or have other
disabilities, and I would like it to open up more entertainment made with them
in mind.

It is an early step: nobody with a disability has tested it yet, and it does
need blinks you can control. If you or someone you know would like to try it,
[open an issue](https://github.com/XYZ-edm/neurodrive/issues) and tell me what
would make it work for you.

## Quick start

**[Play it in your browser](https://XYZ-edm.github.io/neurodrive/)** &mdash; no install,
no headset. Arrow keys to drive (on a phone, on-screen buttons), or hit **Simulator** and watch it drive itself.

Locally, any static server works. No build step, no package install:

```bash
python -m http.server 8080
```

Open `http://127.0.0.1:8080` and play with the arrow keys. Or drop
`index.html` straight into a browser.

## What is actually measured

Small project, small numbers &mdash; but they are measured, not estimated. Every
figure below is reproducible from this repository on any machine.

| Measurement | Value |
|---|---|
| Autopilot clears the maze (Simulator mode) | **9.76 s &plusmn; 0.27** over 28 consecutive runs |
| Blinks needed for the optimal line | **7**, on every single run |
| Bridge contract tests | **11 / 11 passing**, one command, no test framework |
| Added input latency from the 10 Hz poll | **&le; 100 ms**, ~50 ms on average |
| Everything the browser downloads to play | **22 KB** uncompressed, **7.6 KB** gzipped |
| Runtime dependencies | **0** npm packages, Python standard library only |

The blink count is the interesting one. The maze has five junctions; a left
turn costs one blink and a right turn costs two, so the optimal line is
1+2+2+1+1 = **7**. The autopilot hits exactly 7 every run, which is the cheapest
possible proof that the turn queue is neither dropping events nor firing them
twice &mdash; the two failure modes the protocol spends most of its text warning
about.

## The contract is tested

```bash
python bridge/test_bridge.py
```

Eleven tests, standard library only, against the real HTTP server rather than a
mock &mdash; the wire format *is* the contract. They check the response schema and
value ranges, that `/state` is served uncacheable, that the `turns` queue
drains exactly once, that a turn survives a lost response, and that a source
which raises an exception degrades to `connected: false` instead of taking the
server down with it.

They exist mostly for other people: if you write a bridge for your own device,
point this file at it and find out whether you got the contract right.

## Driving it for real

The game never touches hardware. It polls one endpoint, ten times a second:

```
GET /state -> { "connected": true, "focus": 62, "calm": 31,
                "throttle": 0.5, "brake": false, "turns": ["left"] }
```

Anything that can serve that JSON can drive the car &mdash; an EEG headset, an eye
tracker, a heart-rate strap, a recording being replayed. That process is called
a **bridge**, and there is a working one in the box:

```bash
python bridge/demo_bridge.py
```

Then open `http://127.0.0.1:8000` and pick **Live EEG**. The bridge serves the
game itself, so everything stays same-origin. It ships with a synthetic source,
so it runs with no hardware attached. Swap that source for your device and the
game will not notice the difference:

```python
class MySource:
    def read(self) -> dict:
        return {"connected": True, "focus": 60.0, "calm": 30.0,
                "throttle": 0.5, "brake": False, "turns": []}

from demo_bridge import serve
serve(MySource(), port=8000)
```

Full contract, and the two rules that will bite you if you skip them, in
**[docs/PROTOCOL.md](docs/PROTOCOL.md)**.

> **Live EEG only works locally.** A browser blocks an `https://` page from
> calling a plain-`http` service on your own machine, so the hosted demo can
> offer Keyboard and Simulator but not a real device. The page detects this and
> says so instead of pretending no bridge is running.

## One design decision worth stealing

`connected: false` means **stop**, not **coast**.

A bridge should report it whenever signal quality drops &mdash; not only when the
device unplugs. Feeding through a stale-but-plausible value is worse than
admitting you have nothing, because the same contract is meant to drive a
physical vehicle next, and *"keep doing the last thing you understood"* is
exactly the wrong default for something with wheels.

## Known limits

Stated plainly, because a demo without caveats is a sales pitch:

- **No blink-detection accuracy is reported here, because none has been
  measured.** Turning raw EEG into a reliable blink event is the hard half of
  the problem and it lives inside the bridge, which is exactly the part this
  repository leaves to you. The numbers above measure the game and the
  contract; they say nothing about how well a headset works on your head.
- **End-to-end latency from an actual scalp electrode is unmeasured.** The
  &le; 100 ms figure is the polling interval only. Device acquisition, filtering
  and detection all sit upstream of it and will dominate.
- **The maze is fixed, hand-authored, and short.** Generated mazes are on the
  roadmap; the current one exists to make the control scheme legible in twenty
  seconds, not to be a game.
- **The autopilot is not a driver model.** It is a lookahead over a known path,
  used to prove the input plumbing works without hardware. It says nothing
  about whether a human can hold focus well enough to do the same.
- **The physical vehicle does not exist yet.** The control layer was written to
  be reused by one, which is a design intent, not a demonstrated result.

## Layout

```
index.html              the game - open it, it runs
assets/game.js          maze, vehicle physics, three input sources
assets/style.css        the shell
bridge/demo_bridge.py   reference bridge + synthetic source
bridge/test_bridge.py   contract tests for anyone writing their own bridge
docs/PROTOCOL.md        the /state contract
```

`game.js` contains no reference to any specific device. That is deliberate: the
plan is to keep this control layer unchanged and swap the canvas for a physical
RC car, so the thing you learn to drive here is the thing that drives there.

## Roadmap

- [x] Maze, vehicle physics, keyboard control
- [x] Device-agnostic bridge protocol
- [x] Self-driving simulator for hardware-free demos
- [x] Contract tests a third-party bridge can be checked against
- [ ] Measured blink-detection accuracy against a real headset
- [ ] Physical RC car sharing this exact control layer
- [ ] Generated mazes and time trials

## License

MIT &mdash; see [LICENSE](LICENSE).
