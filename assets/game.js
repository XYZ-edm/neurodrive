/* NeuroDrive -- maze, vehicle physics and rendering.
 *
 * This file deliberately knows nothing about EEG hardware. It consumes a
 * small, device-agnostic control signal:
 *
 *   { connected, focus, calm, throttle, brake, turns[] }
 *
 * Three sources can produce that signal:
 *   keyboard  -- arrow keys, or the on-screen pad on touch screens
 *   simulator -- synthetic signal + autopilot, for demos without hardware
 *   live      -- an EEG bridge on 127.0.0.1:8000 (see docs/PROTOCOL.md)
 *
 * Swap the source and nothing below changes. That is the whole point: the
 * same control contract that drives this car is meant to drive a physical
 * RC car later.
 */

// ---------------------------------------------------------------- maze

const CELL = 80;
const COLS = 8;
const ROWS = 6;

/* Corridor, in travel order from start to exit. */
const PATH = [
  [4, 0], [4, 1], [4, 2], [4, 3],
  [3, 3], [2, 3], [1, 3],
  [1, 4], [1, 5], [1, 6],
  [2, 6], [3, 6],
  [3, 7], [2, 7], [1, 7], [0, 7],
];
const START = { r: 4, c: 0 };
const EXIT = { r: 0, c: 7 };
const START_HEADING = 0; // degrees, 0 = east

const walkable = Array.from({ length: ROWS }, () => Array(COLS).fill(false));
PATH.forEach(([r, c]) => { walkable[r][c] = true; });
const isOpen = (r, c) => r >= 0 && c >= 0 && r < ROWS && c < COLS && walkable[r][c];
const centerOf = ({ r, c }) => ({ x: c * CELL + CELL / 2, y: r * CELL + CELL / 2 });

// ------------------------------------------------------------- vehicle

const CAR_R = 21;
const TOP_SPEED = 215;    // px/s at throttle 1
const TURN_RATE = 90 / 0.22;  // deg/s -- a 90 degree turn takes 0.22 s

const canvas = document.getElementById("stage");
const ctx = canvas.getContext("2d");

let car, won, startedAt, blinkTally;

function reset() {
  const p = centerOf(START);
  car = { x: p.x, y: p.y, heading: START_HEADING, target: START_HEADING };
  won = false;
  blinkTally = 0;
  startedAt = performance.now();
  autopilot.reset();
  /* Drop anything queued by the previous run or the previous input source,
     so a turn pressed a second before the reset does not fire after it. */
  kbTurns = [];
  held.up = held.down = false;
  bridge.turns = [];
  document.getElementById("veil-win").classList.add("hidden");
}

const wrap = (a) => ((a % 360) + 360) % 360;
function delta(target, current) {
  let d = wrap(target - current);
  return d > 180 ? d - 360 : d;
}
const turn = (dir) => { car.target = wrap(car.target + (dir === "left" ? -90 : 90)); };

/* Push the car out of any wall cell it overlaps (circle vs. AABB). */
function deWall() {
  const cr = Math.floor(car.y / CELL), cc = Math.floor(car.x / CELL);
  for (let dr = -1; dr <= 1; dr++) {
    for (let dc = -1; dc <= 1; dc++) {
      const r = cr + dr, c = cc + dc;
      if (isOpen(r, c)) continue;
      const rx = c * CELL, ry = r * CELL;
      const nx = Math.max(rx, Math.min(car.x, rx + CELL));
      const ny = Math.max(ry, Math.min(car.y, ry + CELL));
      const dx = car.x - nx, dy = car.y - ny;
      const d2 = dx * dx + dy * dy;
      if (d2 < CAR_R * CAR_R) {
        const d = Math.sqrt(d2) || 1e-4;
        car.x += (dx / d) * (CAR_R - d);
        car.y += (dy / d) * (CAR_R - d);
      }
    }
  }
}

// ----------------------------------------------------- control sources

let mode = "keyboard";

/* --- keyboard --- */
const held = { up: false, down: false };
let kbTurns = [];

addEventListener("keydown", (e) => {
  if (mode !== "keyboard") return;
  if (e.key === "ArrowUp") { held.up = true; e.preventDefault(); }
  if (e.key === "ArrowDown") { held.down = true; e.preventDefault(); }
  /* A held arrow key auto-repeats. A blink does not: one intent, one turn.
     Ignoring the repeat keeps the keyboard honest to the signal it stands
     in for, instead of spinning the car while the key is down. */
  if (e.repeat) return;
  if (e.key === "ArrowLeft") { kbTurns.push("left"); e.preventDefault(); }
  if (e.key === "ArrowRight") { kbTurns.push("right"); e.preventDefault(); }
});
addEventListener("keyup", (e) => {
  if (e.key === "ArrowUp") held.up = false;
  if (e.key === "ArrowDown") held.down = false;
});
/* Tab-out with the throttle down and the keyup never arrives: the car would
   drive on unattended. Same failure a real vehicle must not have. */
addEventListener("blur", () => { held.up = false; held.down = false; kbTurns = []; });

/* --- touch: the same two holds and two one-shot turns as the arrow keys,
       feeding the same variables, so the car cannot tell them apart. --- */
const TOUCH = matchMedia("(pointer: coarse)").matches;
const pad = document.getElementById("pad");

document.querySelectorAll(".pad-btn").forEach((btn) => {
  const { hold, turn: dir } = btn.dataset;
  const release = () => {
    btn.classList.remove("is-down");
    if (hold) held[hold] = false;
  };
  btn.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (mode !== "keyboard") return;
    /* Capture, so a thumb that slides off the button still releases it. */
    btn.setPointerCapture(e.pointerId);
    btn.classList.add("is-down");
    if (hold) held[hold] = true;
    else kbTurns.push(dir);
  });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach((ev) => btn.addEventListener(ev, release));
  btn.addEventListener("contextmenu", (e) => e.preventDefault());
});

function fromKeyboard() {
  const t = kbTurns; kbTurns = [];
  return {
    connected: true,
    focus: held.up ? 88 : 12,
    calm: held.down ? 82 : 24,
    throttle: held.up ? 1 : 0,
    brake: held.down,
    turns: t,
  };
}

/* --- simulator: smooth synthetic signal + an autopilot that blinks at
       the right junctions, so the page demos itself with no hardware. --- */

let simFocus = 30, simCalm = 45;
const drift = (v, target, rate) => v + (target - v) * rate + (Math.random() - 0.5) * 2.4;

const autopilot = {
  fired: -1,
  reset() { this.fired = -1; },
  /* Emit a turn once the car reaches the middle of a cell where the
     corridor bends. The trigger projects onto the current travel axis
     rather than using distance-to-centre, so a car that drifted sideways
     coming out of the previous curve still fires reliably. */
  poll() {
    const cr = Math.floor(car.y / CELL), cc = Math.floor(car.x / CELL);
    const here = PATH.findIndex(([r, c]) => r === cr && c === cc);
    if (here < 0 || here + 1 >= PATH.length || here <= this.fired) return [];

    const [r0, c0] = PATH[here];
    const [r1, c1] = PATH[here + 1];
    const want = wrap(Math.atan2(r1 - r0, c1 - c0) * 180 / Math.PI);
    const d = delta(want, car.target);
    if (Math.abs(d) < 1) return [];

    const mid = centerOf({ r: r0, c: c0 });
    const reached =
      car.target === 0   ? car.x >= mid.x :
      car.target === 180 ? car.x <= mid.x :
      car.target === 90  ? car.y >= mid.y :
                           car.y <= mid.y;
    if (!reached) return [];

    this.fired = here;
    return [d < 0 ? "left" : "right"];
  },
};

function fromSimulator() {
  simFocus = Math.max(0, Math.min(100, drift(simFocus, 68, 0.02)));
  simCalm = Math.max(0, Math.min(100, drift(simCalm, 34, 0.02)));
  const turns = autopilot.poll();
  return {
    connected: true,
    focus: simFocus,
    calm: simCalm,
    throttle: Math.max(0, Math.min(1, (simFocus - 35) / 65)),
    brake: simCalm > 70,
    turns,
  };
}

/* --- live EEG bridge --- */

const BRIDGE = "http://127.0.0.1:8000/state";
let bridge = { connected: false, focus: 0, calm: 0, throttle: 0, brake: false, turns: [], detail: "" };

/* A page served over https cannot call a plain-http bridge: the browser
   blocks it as mixed content, and the fetch fails with the same generic
   error as "no bridge running". Detecting it here means the hosted demo
   says what is actually wrong instead of blaming the user's setup. */
const INSECURE_BRIDGE = location.protocol === "https:";

/* A bridge that sends `recent_turns` repeats each turn for about a second,
   numbered, so a lost response or a second tab cannot swallow it. Run only the
   numbers not seen yet. Bridges that send just `turns` work as before. */
let lastTurnSeq = null;

function newTurns(s) {
  if (!Array.isArray(s.recent_turns)) return s.turns ?? [];
  const first = lastTurnSeq === null;
  const fresh = s.recent_turns.filter((e) => first || e.seq > lastTurnSeq);
  lastTurnSeq = Math.max(lastTurnSeq ?? 0, ...fresh.map((e) => e.seq));
  // On the first poll the log holds turns from before this page was listening.
  return first ? s.turns ?? [] : fresh.map((e) => e.turn);
}

async function pollBridge() {
  if (mode !== "live") return;
  if (INSECURE_BRIDGE) {
    bridge = { ...bridge, connected: false, turns: [],
      detail: "This page is served over https, so the browser blocks calls to a local http bridge. Run the game locally (see the README) to use a real device." };
    return;
  }
  try {
    const r = await fetch(BRIDGE, { cache: "no-store" });
    const s = await r.json();
    bridge = {
      connected: !!s.connected,
      focus: s.focus ?? 0,
      calm: s.calm ?? 0,
      throttle: s.throttle ?? 0,
      brake: !!s.brake,
      turns: newTurns(s),
      detail: s.detail || "",
    };
  } catch {
    bridge = { ...bridge, connected: false, turns: [], detail: "" };
  }
}
setInterval(pollBridge, 100);

function fromBridge() {
  const t = bridge.turns; bridge.turns = [];
  return { ...bridge, turns: t };
}

const readControl = () =>
  mode === "keyboard" ? fromKeyboard() :
  mode === "simulator" ? fromSimulator() :
  fromBridge();

// ------------------------------------------------------------ game loop

function update(dt, ctrl) {
  if (won) return;

  /* Tallied here, not in the sources, so the count freezes on the finish
     line instead of drifting up while the win card is on screen. A right
     turn costs two blinks, a left one. */
  ctrl.turns.forEach((dir) => {
    turn(dir);
    blinkTally += dir === "right" ? 2 : 1;
  });
  /* Constant-rate sweep, clamped so it never overshoots the target. An
     ease-towards-target (delta * dt/T) never actually arrives, which leaves
     the car permanently a fraction of a degree off-axis. */
  const dTurn = delta(car.target, car.heading);
  const step = Math.min(Math.abs(dTurn), TURN_RATE * dt);
  car.heading = wrap(car.heading + Math.sign(dTurn) * step);

  const moving = ctrl.connected && !ctrl.brake;
  const speed = moving ? ctrl.throttle * TOP_SPEED : 0;
  const rad = car.heading * Math.PI / 180;
  car.x += Math.cos(rad) * speed * dt;
  car.y += Math.sin(rad) * speed * dt;
  deWall();

  if (Math.floor(car.y / CELL) === EXIT.r && Math.floor(car.x / CELL) === EXIT.c) {
    won = true;
    const s = ((performance.now() - startedAt) / 1000).toFixed(1);
    const unit = mode === "keyboard" ? "turns" : "blinks";
    document.getElementById("win-time").textContent = `${s}s · ${blinkTally} ${unit}`;
    document.getElementById("veil-win").classList.remove("hidden");
  }
}

function draw(ctrl) {
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      const x = c * CELL, y = r * CELL;
      if (!walkable[r][c]) { ctx.fillStyle = "#080a0e"; ctx.fillRect(x, y, CELL, CELL); continue; }
      const exit = r === EXIT.r && c === EXIT.c;
      ctx.fillStyle = exit ? "#14472e" : "#252d3d";
      ctx.fillRect(x, y, CELL, CELL);
      ctx.strokeStyle = exit ? "#2f8f5f" : "#39435a";
      ctx.lineWidth = 1;
      ctx.strokeRect(x + 0.5, y + 0.5, CELL - 1, CELL - 1);
    }
  }

  const ex = centerOf(EXIT);
  ctx.font = "27px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("\uD83C\uDFC1", ex.x, ex.y);

  const glow = ctrl.brake ? "#ff5f6b" : (ctrl.throttle > 0.05 ? "#45e08a" : "#4aa3ff");
  ctx.save();
  ctx.translate(car.x, car.y);
  ctx.rotate(car.heading * Math.PI / 180);
  ctx.shadowColor = glow;
  ctx.shadowBlur = 16;
  ctx.fillStyle = glow;
  ctx.beginPath();
  ctx.moveTo(CAR_R, 0);
  ctx.lineTo(-CAR_R * 0.68, CAR_R * 0.72);
  ctx.lineTo(-CAR_R * 0.28, 0);
  ctx.lineTo(-CAR_R * 0.68, -CAR_R * 0.72);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function paintHud(ctrl) {
  const f = Math.round(ctrl.focus), c = Math.round(ctrl.calm);
  document.getElementById("bar-focus").style.width = `${Math.min(100, f)}%`;
  document.getElementById("val-focus").textContent = f;
  const calmBar = document.getElementById("bar-calm");
  calmBar.style.width = `${Math.min(100, c)}%`;
  calmBar.classList.toggle("braking", ctrl.brake);
  document.getElementById("val-calm").textContent = c;

  const dot = document.getElementById("link-dot");
  const text = document.getElementById("link-text");
  dot.classList.toggle("ok", ctrl.connected);
  text.textContent =
    mode === "keyboard" ? (TOUCH ? "touch mode" : "keyboard mode") :
    mode === "simulator" ? "synthetic signal -- autopilot driving" :
    ctrl.connected ? "EEG bridge live" : "no EEG bridge";

  document.getElementById("chip-blinks").textContent =
    mode === "keyboard" ? `turns ${blinkTally}` : `blinks ${blinkTally}`;
  if (!won) document.getElementById("chip-timer").textContent =
    `${((performance.now() - startedAt) / 1000).toFixed(1)}s`;

  const stalled = mode === "live" && !ctrl.connected;
  document.getElementById("veil-signal").classList.toggle("hidden", !stalled);
  if (stalled && bridge.detail) document.getElementById("signal-detail").textContent = bridge.detail;
}

let last = performance.now();
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  const ctrl = readControl();
  update(dt, ctrl);
  draw(ctrl);
  paintHud(ctrl);
  requestAnimationFrame(frame);
}

// ------------------------------------------------------------------ ui

const HINTS = {
  keyboard: TOUCH ? "Hold <b>Go</b> to drive, tap <b>&larr;</b> <b>&rarr;</b> to turn." :
    "Arrow keys -- <b>&uarr;</b> throttle &middot; <b>&darr;</b> brake &middot; <b>&larr;</b> <b>&rarr;</b> turn.",
  simulator: "Synthetic focus/calm with an autopilot blinking at each junction. No hardware needed.",
  live: "Polling an EEG bridge on <b>127.0.0.1:8000</b>. See <b>docs/PROTOCOL.md</b> to build one.",
};

document.querySelectorAll(".seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".seg-btn").forEach((b) => {
      b.classList.remove("is-active");
      b.setAttribute("aria-selected", "false");
    });
    btn.classList.add("is-active");
    btn.setAttribute("aria-selected", "true");
    mode = btn.dataset.mode;
    pad.classList.toggle("hidden", mode !== "keyboard");
    document.getElementById("mode-hint").innerHTML = HINTS[mode];
    reset();
  });
});

document.getElementById("btn-again").addEventListener("click", reset);

if (TOUCH) {
  document.body.classList.add("touch");
  document.getElementById("manual-label").textContent = "Touch";
  document.getElementById("mode-hint").innerHTML = HINTS.keyboard;
}

reset();
requestAnimationFrame(frame);
