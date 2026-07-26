<div align="center">

<img src="assets/hero.svg" alt="NeuroDrive" width="100%">

**A maze you escape with your mind.**
Focus is the throttle. Calm is the brake. Blinks are the steering wheel.

<a href="#quick-start"><img alt="no dependencies" src="https://img.shields.io/badge/dependencies-none-45e08a?style=flat-square"></a>
<a href="#quick-start"><img alt="python" src="https://img.shields.io/badge/python-3.9%2B-4aa3ff?style=flat-square"></a>
<a href="docs/PROTOCOL.md"><img alt="protocol" src="https://img.shields.io/badge/bring%20your%20own-device-ffd166?style=flat-square"></a>
<a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-8b93a7?style=flat-square"></a>

</div>

---

## The idea

Most brain-controlled demos try to steer with concentration alone. It does not
work. Concentration is a slow, noisy, drifting signal — a decent *dial*, and a
terrible *button*. Push it into doing both jobs and you get a vehicle that
wanders while you strain at it.

NeuroDrive splits the problem in two:

|  | signal | feels like | drives |
|---|---|---|---|
| **Continuous** | focus / calm | a dial you lean on | throttle, brake |
| **Discrete** | blinks | a button you press | 90° turns |

Blinks are deliberate, unambiguous, and land within milliseconds. Giving them
the *decisions* — and leaving mental state to handle *speed* — is what turns
the thing from a science demo into something you can actually play.

<div align="center">
<img src="assets/preview.svg" alt="NeuroDrive interface" width="88%">
</div>

## Quick start

No build step, no package install. Any static server works:

```bash
python -m http.server 8080
```

Open `http://127.0.0.1:8080` and play with the arrow keys. Or drop
`index.html` straight into a browser.

To watch it drive itself, pick **Simulator** — a synthetic signal plus an
autopilot that blinks at each junction. Useful for demos and for checking the
interface without strapping anything to your head.

## Driving it for real

The game never touches hardware. It polls one endpoint, ten times a second:

```
GET /state → { "connected": true, "focus": 62, "calm": 31,
               "throttle": 0.5, "brake": false, "turns": ["left"] }
```

Anything that can serve that JSON can drive the car — an EEG headset, an eye
tracker, a heart-rate strap, a recording being replayed. That process is called
a **bridge**, and there is a working one in the box:

```bash
python bridge/demo_bridge.py
```

Then open `http://127.0.0.1:8000` and pick **Live EEG**. It ships with a
synthetic source, so it runs with no hardware attached. Swap that source for
your device and the game will not notice the difference:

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

## One design decision worth stealing

`connected: false` means **stop**, not **coast**.

A bridge should report it whenever signal quality drops — not only when the
device unplugs. Feeding through a stale-but-plausible value is worse than
admitting you have nothing, because the same contract is meant to drive a
physical vehicle next, and *"keep doing the last thing you understood"* is
exactly the wrong default for something with wheels.

## Layout

```
index.html              the game — open it, it runs
assets/game.js          maze, vehicle physics, three input sources
assets/style.css        the shell
bridge/demo_bridge.py   reference bridge + synthetic source
docs/PROTOCOL.md        the /state contract
```

`game.js` contains no reference to any specific device. That is deliberate: the
plan is to keep this control layer unchanged and swap the canvas for a physical
RC car, so the thing you learn to drive here is the thing that drives there.

## Roadmap

- [x] Maze, vehicle physics, keyboard control
- [x] Device-agnostic bridge protocol
- [x] Self-driving simulator for hardware-free demos
- [ ] Physical RC car sharing this exact control layer
- [ ] Generated mazes and time trials

## License

MIT — see [LICENSE](LICENSE).
