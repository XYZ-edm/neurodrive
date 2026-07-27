# Contributing to NeuroDrive

This repository is the game, the device-agnostic bridge protocol, and the
contract tests - not a specific EEG headset integration (see the README's
"Known limits" for what is deliberately out of scope here).

Contributions and feedback are welcome.

## Useful ways to contribute

- **BCI / neurotechnology researchers**: write a bridge for a real headset
  against `bridge/test_bridge.py` and report whether the contract holds.
- **Embedded / hardware engineers**: help validate the control layer against
  a physical RC car.
- **Game / interaction designers**: feedback on the maze, the input scheme,
  or the simulator.

## Process

1. Open an issue first describing what you want to change or add, so scope is
   agreed before any work happens.
2. Keep pull requests small and focused on one thing.
3. Any change to `bridge/` should keep `python bridge/test_bridge.py` passing
   and should not add a dependency on a specific device.

## Not looking for

- PRs that hardcode a specific EEG headset into `demo_bridge.py` (the point
  of the bridge is that it stays device-agnostic).
- Claims about blink-detection accuracy without a reproducible measurement.
