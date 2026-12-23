// Sound, movement and the replay of an answer. Nothing here knows about puzzle
// types: app.js says which squares snap and when.

export const stillness = matchMedia("(prefers-reduced-motion: reduce)");

// ------------------------------------------------------------------- sound

export const sound = { on: true };      // kept in memory only, never stored
let context = null;

/** Call inside a tap or a key press: browsers play nothing otherwise. */
export function unlock() {
  const Audio = window.AudioContext ?? window.webkitAudioContext;
  if (!sound.on || !Audio) return;
  try {
    context ??= new Audio();
    if (context.state !== "running") context.resume().catch(() => {});
  } catch {
    context = null;                     // no sound on this device
  }
}

function tone(frequency, ms, volume, delay = 0) {
  if (!sound.on || !context) return;
  const from = context.currentTime + delay / 1000;
  const to = from + ms / 1000;
  const source = context.createOscillator();
  const gain = context.createGain();
  source.frequency.value = frequency;
  gain.gain.setValueAtTime(0, from);
  gain.gain.linearRampToValueAtTime(volume, from + 0.002);
  gain.gain.exponentialRampToValueAtTime(0.0001, to);
  source.connect(gain);
  gain.connect(context.destination);
  source.start(from);
  source.stop(to);
}

const GAP = 80;                         // ms between sounds that are limited
let last = -Infinity;

/** With ``limit``, skip the sound if another limited one has just played. */
function spaced(limit, play) {
  if (limit) {
    const now = performance.now();
    if (now - last < GAP) return;
    last = now;
  }
  play();
}

export const click = ({ limit = false } = {}) => spaced(limit, () => tone(620, 30, 0.12));
export const tick = ({ limit = false } = {}) => spaced(limit, () => tone(620, 15, 0.06));
export function notes() {
  tone(523, 100, 0.08);
  tone(784, 100, 0.08, 100);
}

// ---------------------------------------------------------------- movement

function move(el, frames, duration, id) {
  if (el && !stillness.matches) el.animate?.(frames, { duration, id, easing: "ease-out" });
}

const scaled = (...sizes) => sizes.map((size) => ({ transform: `scale(${size})` }));

export const swell = (el) => move(el, scaled(1, 1.12, 1), 160, "swell");
export const settle = (el) => move(el, scaled(0.9, 1), 160, "settle");
export const grow = (el) => move(el, scaled(0.4, 1), 160, "grow");

export function glow(el) {
  const colour = getComputedStyle(el).getPropertyValue("--accent").trim();
  move(el, [{ boxShadow: `0 0 0 0 ${colour}` }, { boxShadow: "0 0 0 .6rem transparent" }],
    300, "glow");
}

let outlined = null;

/** "That can't be done": 4 px to each side, three times. An outline instead for
 *  people who asked for less movement. */
export function shake(box) {
  if (!stillness.matches) {
    const steps = [0, -4, 4, -4, 4, -4, 4, 0].map((x) => ({ transform: `translateX(${x}px)` }));
    move(box, steps, 350, "shake");
    return;
  }
  box.classList.add("refused");
  clearTimeout(outlined);
  outlined = setTimeout(() => box.classList.remove("refused"), 1000);
}

// ------------------------------------------------------------------ replay

const STEP = 400;                       // ms: 300 to fill a step, 100 to rest
const LONGEST = 4000;                   // ms for a whole replay

/**
 * Play ``count`` steps one after another. ``progress.done`` steps are complete
 * and ``progress.part`` (0 to 1) of the next one; ``draw(i)`` is called when
 * step i looks different, ``landed(i)`` when it completes, ``end()`` after all.
 */
export function replay(count, { draw, landed, end }) {
  const each = Math.min(STEP, LONGEST / count);
  const filling = each * 0.75;
  const progress = { done: 0, part: 0 };
  let start = null;
  let frame = requestAnimationFrame(function step(now) {
    start ??= now;
    const t = now - start;
    while (progress.done < count && t >= progress.done * each + filling) {
      progress.done += 1;
      progress.part = 0;
      draw(progress.done - 1);
      landed(progress.done - 1);
    }
    if (progress.done === count) {
      end();
      return;
    }
    progress.part = Math.max(0, (t - progress.done * each) / filling);
    if (progress.part > 0) draw(progress.done);
    frame = requestAnimationFrame(step);
  });
  return { progress, stop: () => cancelAnimationFrame(frame) };
}
