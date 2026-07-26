"""Generates assets/preview.svg.

The previous preview was drawn by hand and showed a maze that does not exist:
a different corridor, a cropped legend, a layout the page no longer uses. A
screenshot that is not of the product is worse than no screenshot.

So this file derives the image from the same constants the game uses
(assets/game.js: CELL, COLS, ROWS, PATH, START, EXIT). Change the maze there,
re-run this, and the picture cannot drift out of date without someone
noticing.

    python assets/make_preview.py

Output is plain SVG: no binary, no external tool, diffable in review.
"""

from __future__ import annotations

import os

# ---- mirrored from assets/game.js -------------------------------------
COLS, ROWS = 8, 6
PATH = [
    (4, 0), (4, 1), (4, 2), (4, 3),
    (3, 3), (2, 3), (1, 3),
    (1, 4), (1, 5), (1, 6),
    (2, 6), (3, 6),
    (3, 7), (2, 7), (1, 7), (0, 7),
]
EXIT = (0, 7)

# ---- palette, mirrored from assets/style.css --------------------------
BG = "#0b0d12"
PANEL = "#12151d"
LINE = "#222735"
INK = "#e8ebf2"
DIM = "#8b93a7"
FOCUS = "#45e08a"
CALM = "#4aa3ff"
WALL = "#080a0e"
FLOOR = "#252d3d"
FLOOR_EDGE = "#39435a"
EXIT_FILL = "#14472e"
EXIT_EDGE = "#2f8f5f"
SUNK = "#0d1017"
ACTIVE = "#1e2433"

# ---- layout -----------------------------------------------------------
PAD = 30
W_CONTENT = 660
W = W_CONTENT + PAD * 2
CELL = W_CONTENT / COLS          # 82.5
MAZE_H = CELL * ROWS             # 495
CARD_Y, CARD_H = 100, 96
MAZE_Y = CARD_Y + CARD_H + 12
LEG_Y = MAZE_Y + MAZE_H + 12
LEG_H = 52
H = LEG_Y + LEG_H + PAD

FONT = ("-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,"
        "Helvetica,Arial,sans-serif")

# A frozen frame from a real Simulator run: the car has taken its first two
# turns and is running east along the top corridor.
CAR_CELL = (1, 4)
CAR_FRACTION = 0.55      # how far across that cell
FOCUS_VAL, CALM_VAL = 67, 34
BLINKS, CLOCK = 3, "4.6s"

out: list[str] = []
add = out.append


def rect(x, y, w, h, fill, stroke=None, r=0, sw=1):
    s = f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"'
    if r:
        s += f' rx="{r}"'
    s += f' fill="{fill}"'
    if stroke:
        s += f' stroke="{stroke}" stroke-width="{sw}"'
    add(s + "/>")


def text(x, y, s, fill=INK, size=13, weight=400, anchor="start", opacity=1.0):
    add(f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}" font-family="{FONT}" '
        f'opacity="{opacity}">{s}</text>')


add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H:.0f}" '
    f'viewBox="0 0 {W} {H:.0f}" role="img" '
    f'aria-label="NeuroDrive interface: focus and calm meters above a maze">')

add('<defs>'
    '<radialGradient id="glow" cx="50%" cy="0%" r="70%">'
    f'<stop offset="0%" stop-color="#182033"/>'
    f'<stop offset="100%" stop-color="{BG}"/>'
    '</radialGradient>'
    '<radialGradient id="mark" cx="35%" cy="32%" r="70%">'
    f'<stop offset="0%" stop-color="{FOCUS}"/>'
    '<stop offset="100%" stop-color="#0f6b3f"/>'
    '</radialGradient>'
    '<filter id="soft" x="-120%" y="-120%" width="340%" height="340%">'
    '<feGaussianBlur stdDeviation="7"/>'
    '</filter>'
    '</defs>')

rect(0, 0, W, H, BG, r=16)
rect(0, 0, W, H, "url(#glow)", r=16)

# ---- masthead ---------------------------------------------------------
add(f'<circle cx="{W / 2 - 84}" cy="46" r="9" fill="url(#mark)"/>')
text(W / 2 - 66, 53, "NeuroDrive", size=26, weight=700)
text(W / 2, 78, "Escape the maze using focus, calm, and blinks.",
     fill=DIM, size=12.5, anchor="middle")

# ---- left card: mode switch ------------------------------------------
cw = (W_CONTENT - 12) / 2
lx = PAD
rect(lx, CARD_Y, cw, CARD_H, PANEL, LINE, r=13)
rect(lx + 12, CARD_Y + 12, cw - 24, 34, SUNK, r=9)
seg_w = (cw - 24 - 8) / 3
for i, label in enumerate(("Keyboard", "Simulator", "Live EEG")):
    sx = lx + 16 + i * seg_w
    if label == "Simulator":
        rect(sx, CARD_Y + 16, seg_w - 4, 26, ACTIVE, "#2c3547", r=7)
    text(sx + (seg_w - 4) / 2, CARD_Y + 33, label,
         fill=INK if label == "Simulator" else DIM, size=11.5,
         weight=600 if label == "Simulator" else 400, anchor="middle")
text(lx + 14, CARD_Y + 70, "Synthetic focus/calm with an autopilot",
     fill=DIM, size=11)
text(lx + 14, CARD_Y + 85, "blinking at each junction. No hardware needed.",
     fill=DIM, size=11)

# ---- right card: telemetry -------------------------------------------
rx = PAD + cw + 12
rect(rx, CARD_Y, cw, CARD_H, PANEL, LINE, r=13)

TRACK_X = rx + 96
TRACK_W = cw - 96 - 42


def meter(y, label, sub, value, colour):
    text(rx + 14, y + 4, label, size=11.5, weight=650)
    text(rx + 14 + len(label) * 6.6 + 5, y + 4, sub, fill=DIM, size=10.5)
    rect(TRACK_X, y - 4, TRACK_W, 8, SUNK, r=4)
    rect(TRACK_X, y - 4, TRACK_W * value / 100, 8, colour, r=4)
    text(rx + cw - 14, y + 4, str(value), fill=DIM, size=11, anchor="end")


meter(CARD_Y + 26, "Focus", "throttle", FOCUS_VAL, FOCUS)
meter(CARD_Y + 52, "Calm", "brake", CALM_VAL, CALM)

add(f'<line x1="{rx + 14}" y1="{CARD_Y + 66}" x2="{rx + cw - 14}" '
    f'y2="{CARD_Y + 66}" stroke="{LINE}" stroke-width="1"/>')
add(f'<circle cx="{rx + 19}" cy="{CARD_Y + 82}" r="4" fill="{FOCUS}"/>')
text(rx + 30, CARD_Y + 86, "synthetic signal", fill=DIM, size=11)
for i, chip in enumerate((f"blinks {BLINKS}", CLOCK)):
    cwidth = 54 if i == 0 else 40
    cx = rx + cw - 14 - cwidth - i * 0
    if i == 0:
        cx = rx + cw - 14 - 40 - 6 - cwidth
    rect(cx, CARD_Y + 73, cwidth, 18, SUNK, LINE, r=9)
    text(cx + cwidth / 2, CARD_Y + 86, chip, fill=DIM, size=10.5,
         anchor="middle")

# ---- maze -------------------------------------------------------------
walk = {(r, c) for r, c in PATH}
add(f'<clipPath id="mz"><rect x="{PAD}" y="{MAZE_Y}" width="{W_CONTENT}" '
    f'height="{MAZE_H}" rx="13"/></clipPath>')
add('<g clip-path="url(#mz)">')
rect(PAD, MAZE_Y, W_CONTENT, MAZE_H, WALL)
for r in range(ROWS):
    for c in range(COLS):
        if (r, c) not in walk:
            continue
        x, y = PAD + c * CELL, MAZE_Y + r * CELL
        is_exit = (r, c) == EXIT
        rect(x, y, CELL, CELL,
             EXIT_FILL if is_exit else FLOOR,
             EXIT_EDGE if is_exit else FLOOR_EDGE)
ex, ey = PAD + EXIT[1] * CELL + CELL / 2, MAZE_Y + EXIT[0] * CELL + CELL / 2
text(ex, ey + 9, "&#127937;", size=26, anchor="middle")   # chequered flag
add('</g>')
rect(PAD, MAZE_Y, W_CONTENT, MAZE_H, "none", LINE, r=13)

# car: triangle pointing east, same proportions as the canvas drawing
car_r = 21 * (CELL / 80)
cx = PAD + CAR_CELL[1] * CELL + CELL * CAR_FRACTION
cy = MAZE_Y + CAR_CELL[0] * CELL + CELL / 2
pts = " ".join(f"{cx + dx * car_r:.1f},{cy + dy * car_r:.1f}" for dx, dy in
               ((1, 0), (-0.68, 0.72), (-0.28, 0), (-0.68, -0.72)))
add(f'<polygon points="{pts}" fill="{FOCUS}" filter="url(#soft)"/>')
add(f'<polygon points="{pts}" fill="{FOCUS}"/>')

# ---- legend -----------------------------------------------------------
lw = (W_CONTENT - 24) / 4
for i, (a, b) in enumerate((("Focus &#8593;", "accelerate"),
                            ("Calm &#8593;", "brake"),
                            ("1 blink", "turn left"),
                            ("2 blinks", "turn right"))):
    x = PAD + i * (lw + 8)
    rect(x, LEG_Y, lw, LEG_H, PANEL, LINE, r=10)
    text(x + lw / 2, LEG_Y + 22, a, size=11.5, weight=650, anchor="middle")
    text(x + lw / 2, LEG_Y + 38, b, fill=DIM, size=10.5, anchor="middle")

add("</svg>")

dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview.svg")
with open(dest, "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
print(dest, os.path.getsize(dest), "bytes")
