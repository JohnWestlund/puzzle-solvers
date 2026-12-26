// The page: drawing a puzzle, sending it to the solver, showing the answer.
import {
  MAX_PIECES, MAX_SIDE, OPEN, WALL,
  formatGrid, openCells, parseGrid, parsePaste, shapeText, tilingRows,
} from "./grid.js";
import { EXAMPLES, PRESETS } from "./examples.js";
import * as juice from "./juice.js";

const $ = (id) => document.getElementById(id);

// Larger than this and the browser may take minutes; docs/WEB.md has the timings.
const NUMBERLINK_WARN = 324;            // open squares (18 x 18)
const TILING_WARN = 576;                // squares to cover (24 x 24)
const STAR_WARN = 196;                  // squares (14 x 14)
const SLOW_AFTER = 10_000;              // ms before a running solve says it may be long
// Above this many open squares the difficulty is worked out only when asked for.
const RATE_AT_ONCE = { numberlink: 144, tiling: 48, starbattle: 100 };

// ---------------------------------------------------------------- the puzzle

const blank = (width, height, value) =>
  Array.from({ length: height }, () => Array(width).fill(value));

const state = {
  type: "numberlink",
  numberlink: { cells: blank(5, 5, OPEN), fill: true },
  tiling: { cells: blank(6, 6, OPEN), pieces: [], rotate: true, reflect: false },
  // cells hold region letters; brush is the region a tap paints
  starbattle: { cells: blank(6, 6, "A"), stars: 1, brush: "A" },
  answer: null,           // the solver's reply while it matches what is drawn
  replay: null,           // while an answer is being shown step by step
  focus: [0, 0],
};

const current = () => state[state.type];
const size = () => [current().cells[0].length, current().cells.length];

/** Labels in the order they first appear, which fixes their colours. */
function labels() {
  const seen = new Set();
  for (const row of state.numberlink.cells) {
    for (const cell of row) if (typeof cell === "string") seen.add(cell);
  }
  return [...seen];
}

function countOf(label) {
  return state.numberlink.cells.flat().filter((c) => c === label).length;
}

/** The letter the next click places: finish a pair, else start a new one. */
function nextLetter() {
  const used = labels();
  const half = used.find((label) => countOf(label) === 1);
  if (half !== undefined) return half;
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
  for (const letter of letters) if (!used.includes(letter)) return letter;
  return "?";
}

// ---------------------------------------------------------------- the regions

const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";

/** How many squares each region of the Star Battle board has, by letter. */
function regions() {
  const sizes = new Map();
  for (const row of state.starbattle.cells) {
    for (const label of row) sizes.set(label, (sizes.get(label) ?? 0) + 1);
  }
  return sizes;
}

/** A region keeps its colour however the board changes. */
function regionClass(label) {
  const i = LETTERS.indexOf(label);
  return `r${(i >= 0 ? i : [...label].reduce((sum, c) => sum + c.codePointAt(0), 0)) % 12}`;
}

/** The first letter no square uses: what "New region" paints. */
function unusedLetter() {
  const used = regions();
  return [...LETTERS].find((letter) => !used.has(letter)) ?? state.starbattle.brush;
}

function pickRegion(label) {
  state.starbattle.brush = label;
  drawSwatches();
  showNext();
}

function drawSwatches() {
  const box = $("swatches");
  const focused = box.contains(document.activeElement) && document.activeElement.dataset.label;
  const { brush } = state.starbattle;
  const labels = [...new Set([...regions().keys(), brush])]
    .sort((a, b) => a.localeCompare(b, "en", { caseFirst: "upper" }));
  const swatch = (text, name, label) => {
    const el = document.createElement("button");
    el.type = "button";
    el.textContent = text;
    el.setAttribute("aria-label", name);
    el.dataset.label = label;
    return el;
  };
  box.replaceChildren(...labels.map((label) => {
    const el = swatch(label, `Paint region ${label}`, label);
    el.className = `swatch ${regionClass(label)}`;
    el.setAttribute("aria-pressed", label === brush);
    el.addEventListener("click", () => pickRegion(label));
    return el;
  }));
  const [width] = size();
  if (regions().has(brush) && labels.length < width) {
    const more = swatch("+ New region", "New region", "");
    more.addEventListener("click", () => {
      pickRegion(unusedLetter());
      box.querySelector('[aria-pressed="true"]').focus();
    });
    box.append(more);
  }
  if (focused !== false) box.querySelector(`[data-label="${CSS.escape(focused)}"]`)?.focus();
}

const pieceLetter = (i) =>
  "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"[i] ?? `p${i}`;

const placementMark = (k) =>
  "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"[k % 62];

const boardText = () =>
  formatGrid(state.tiling.cells.map((row) => row.map((c) => (c === OPEN ? OPEN : WALL))));

const pieceTexts = (pieces = state.tiling.pieces) =>
  pieces.flatMap((p) => Array(p.count).fill(shapeText(p.cells)));
// A piece with nothing drawn yet would make text or a link that cannot be read.
const drawnPieceTexts = () => pieceTexts(state.tiling.pieces.filter((p) => p.cells.length));

/** A value the command line accepts: a leading "-" needs a backslash, and a
 *  quote must not end the quoting (a shared link chooses the labels). */
const quoted = (text) =>
  `'${text.startsWith("-") ? "\\" : ""}${text.replaceAll("'", "'\\''")}'`;

function puzzleText() {
  if (state.type === "numberlink") {
    const grid = formatGrid(state.numberlink.cells);
    // bare unless reading it back could change it
    if (state.numberlink.fill && !grid.startsWith("-") && !/['"]/.test(grid)) return grid;
    return `-g ${quoted(grid)}${state.numberlink.fill ? "" : " --no-fill"}`;
  }
  if (state.type === "starbattle") {
    return `-g ${quoted(formatGrid(state.starbattle.cells))} --stars ${state.starbattle.stars}`;
  }
  const t = state.tiling;
  const pieces = drawnPieceTexts().map(quoted).join(" ");
  return `-b ${quoted(boardText())}${pieces ? ` -p ${pieces}` : ""}`
    + (t.rotate ? " --rotate" : "") + (t.reflect ? " --reflect" : "");
}

/** What to type to solve the same puzzle with the command line tool. */
function command() {
  const text = puzzleText();
  const args = state.type === "numberlink" && !text.startsWith("-") ? `-g ${quoted(text)}` : text;
  return `python -m puzzlesolvers ${state.type} ${args}`;
}

function request(op) {
  if (state.type === "numberlink") {
    return {
      op, type: "numberlink", grid: formatGrid(state.numberlink.cells),
      fill: state.numberlink.fill,
    };
  }
  if (state.type === "starbattle") {
    return {
      op, type: "starbattle", grid: formatGrid(state.starbattle.cells),
      stars: state.starbattle.stars,
    };
  }
  return {
    op, type: "tiling", board: boardText(), pieces: pieceTexts(),
    rotate: state.tiling.rotate, reflect: state.tiling.reflect, useAll: true,
  };
}

// ------------------------------------------------------------------ the grid

const gridEl = $("grid");
let cellEls = [];

function fitCells() {
  const [width] = size();
  const room = gridEl.parentElement.clientWidth - 8;
  const side = Math.max(24, Math.min(44, Math.floor(room / width)));
  gridEl.style.setProperty("--cell", `${side}px`);
  // A grid too big for the screen has to be swiped to be seen, so on a touch
  // screen it pans; squares are then changed by tapping.
  const box = gridEl.parentElement;
  gridEl.classList.toggle("pans",
    box.scrollWidth > box.clientWidth || gridEl.offsetHeight > window.innerHeight * 0.7);
}

function buildGrid() {
  const [width, height] = size();
  state.focus = [Math.min(state.focus[0], width - 1), Math.min(state.focus[1], height - 1)];
  const hadFocus = gridEl.contains(document.activeElement);
  cellEls = [];
  gridEl.replaceChildren();
  gridEl.setAttribute("aria-rowcount", height);
  gridEl.setAttribute("aria-colcount", width);
  for (let y = 0; y < height; y++) {
    const row = document.createElement("div");
    row.className = "grid-row";
    row.setAttribute("role", "row");
    cellEls.push([]);
    for (let x = 0; x < width; x++) {
      const cell = document.createElement("div");
      cell.setAttribute("role", "gridcell");
      cell.className = "cell";               // sized now, for fitCells to measure
      cell.dataset.x = x;
      cell.dataset.y = y;
      cell.tabIndex = x === state.focus[0] && y === state.focus[1] ? 0 : -1;
      row.append(cell);
      cellEls[y].push(cell);
    }
    gridEl.append(row);
  }
  fitCells();
  drawGrid();
  if (hadFocus) cellEls[state.focus[1]][state.focus[0]].focus();
}

function describe(x, y) {
  return `Row ${y + 1}, column ${x + 1}: ${cellEls[y][x].dataset.what}`;
}

function span(className, text) {
  const el = document.createElement("span");
  el.className = className;
  el.textContent = text;
  el.setAttribute("aria-hidden", "true");
  return el;
}

/** What the answer puts on the grid, as steps: the squares each one fills, in
 *  order, and the squares that snap once it is filled. A new puzzle type gives
 *  this and puzzleReady(); the replay, sounds and shake are shared. */
function answerSteps(solution) {
  if (state.type === "numberlink") {
    return Object.entries(solution).map(([label, path]) => ({
      label, cells: path, snap: [path[0], path[path.length - 1]], grows: true,
    }));
  }
  if (state.type === "starbattle") {
    return solution.map((star) => ({ cells: [star], snap: [star], grows: false }));
  }
  return solution.map(([, placed]) => ({ cells: placed, snap: placed, grows: false }));
}

/** The answer's squares, by "x,y". */
function picture() {
  const at = new Map();
  const solution = state.answer?.solution;
  if (!solution) return at;
  answerSteps(solution).forEach((step, k) => {
    step.cells.forEach(([x, y], i) => {
      const sides = [];
      if (step.grows) {
        for (const [nx, ny] of [step.cells[i - 1], step.cells[i + 1]].filter(Boolean)) {
          sides.push(nx > x ? "e" : nx < x ? "w" : ny > y ? "s" : "n");
        }
      }
      at.set(`${x},${y}`,
        { step: k, index: i, of: step.cells.length, grows: step.grows, label: step.label, sides });
    });
  });
  return at;
}

/** Whether the replay has reached this square of the answer. */
function reached(mark) {
  if (!state.replay) return true;
  const { done, part } = state.replay.progress;
  return mark.step < done
    || (mark.step === done && mark.grows && mark.index < part * mark.of);
}

/** Draw one square. It is named after the whole answer, seen or not yet. */
function paintCell(x, y, answer, order) {
  const el = cellEls[y][x];
  const value = current().cells[y][x];
  const mark = answer.get(`${x},${y}`);
  const seen = mark && reached(mark) ? mark : null;
  const colour = (label) => `c${order.indexOf(label) % 12}`;
  let classes = "cell";
  let what = "empty";
  const parts = [];
  el.style.boxShadow = "";
  if (state.type === "numberlink") {
    if (mark) what = `on path ${mark.label}`;
    if (seen) {
      classes += ` ${colour(seen.label)}`;
      for (const side of seen.sides) parts.push(span(`arm ${side}`, ""));
    }
    if (value === WALL) {
      classes += " wall";
      what = "wall";
    } else if (typeof value === "string") {
      if (!seen) classes += ` ${colour(value)}`;
      parts.push(span("end", value));
      what = `letter ${value}`;
    } else if (seen) {
      parts.push(span("through", seen.label.toLowerCase()));
    }
  } else if (state.type === "starbattle") {
    const { cells } = state.starbattle;
    classes += ` region ${regionClass(value)}`;
    what = `region ${value}${mark ? ", with a star" : ""}`;
    parts.push(span("tag", value));
    if (seen) parts.push(span("star", "\u2605"));
    // a heavy line wherever the neighbour is in another region
    for (const [side, nx, ny] of [["n", x, y - 1], ["s", x, y + 1], ["w", x - 1, y], ["e", x + 1, y]]) {
      const other = cells[ny]?.[nx];
      if (other !== undefined && other !== value) classes += ` edge-${side}`;
    }
  } else if (value !== OPEN) {
    classes += " hole";
    what = "hole";
  } else if (mark) {
    const k = mark.step;
    what = `covered by piece ${placementMark(k)}`;
    if (seen) {
      classes += ` placed c${k % 12}`;
      parts.push(span("mark", placementMark(k)));
      const edges = [["inset 0 3px", x, y - 1], ["inset 0 -3px", x, y + 1],
        ["inset 3px 0", x - 1, y], ["inset -3px 0", x + 1, y]];
      el.style.boxShadow = edges
        .filter(([, nx, ny]) => answer.get(`${nx},${ny}`)?.step !== k)
        .map(([at]) => `${at} 0 0 var(--bg)`).join(", ");
    }
  } else {
    what = "to cover";
  }
  el.className = classes;
  el.replaceChildren(...parts);
  el.dataset.what = what;
  el.setAttribute("aria-label", describe(x, y));
}

function drawGrid() {
  const [width, height] = size();
  const answer = picture();
  const order = state.type === "numberlink" ? labels() : [];
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) paintCell(x, y, answer, order);
  }
  gridEl.classList.toggle("painting", state.type !== "numberlink" || tool() !== "letter");
  showNext();
}

/** One line saying what a tap on the grid will do now. */
function showNext() {
  // a finger cannot drag on a grid that it has to swipe
  const taps = gridEl.classList.contains("pans") && matchMedia("(pointer: coarse)").matches;
  const act = taps ? "Tap" : "Tap or drag";
  let text;
  if (state.type === "tiling") text = `Optional: ${act.toLowerCase()} to cut holes in the board.`;
  else if (state.type === "starbattle") {
    const [width] = size();
    const have = regions().size;
    const count = have < width ? `${have} of ${width} regions so far.`
      : have > width ? `${have} regions, but the board needs ${width}.` : `${width} region${width > 1 ? "s" : ""}: all there.`;
    const { brush } = state.starbattle;
    // With one region on the board, painting with it would change nothing.
    text = have === 1 && width > 1 && regions().has(brush)
      ? `Press + New region, then ${act.toLowerCase()} to paint it. ${count}`
      : `${act} to paint region ${brush}. ${count}`;
  }
  else if (tool() === "wall") text = `${act} to add walls.`;
  else if (tool() === "erase") text = `${act} to rub out.`;
  else {
    const letter = nextLetter();
    text = countOf(letter) ? `Next tap places the second ${letter}.` : `Next tap places ${letter}.`;
  }
  if ($("next").textContent !== text) $("next").textContent = text;
}

function repaint(cells) {
  const answer = picture();
  const order = state.type === "numberlink" ? labels() : [];
  for (const [x, y] of cells) paintCell(x, y, answer, order);
}

// ----------------------------------------------------------- showing an answer

/** A replay or a shake is no use off the screen. */
function bringGridIntoView() {
  const box = gridEl.parentElement;
  const { top, bottom } = box.getBoundingClientRect();
  const room = window.innerHeight - parseFloat(getComputedStyle(box).scrollMarginBottom);
  if (top < 0 || bottom > room) box.scrollIntoView({ block: "nearest" });
}

/** Put the answer on the grid, one connection at a time. */
function present() {
  bringGridIntoView();
  if (juice.stillness.matches) {
    drawGrid();
    $("solution-text").hidden = false;
    juice.click();
    return;
  }
  const steps = answerSteps(state.answer.solution);
  state.replay = juice.replay(steps.length, {
    draw: (k) => {
      if (steps[k].grows || k < state.replay.progress.done) repaint(steps[k].cells);
    },
    landed: (k) => {
      for (const [x, y] of steps[k].snap) {
        if (steps[k].grows) juice.swell(cellEls[y][x].querySelector(".end"));
        else juice.settle(cellEls[y][x]);
      }
      juice.click({ limit: true });
    },
    // no redraw here: it would wipe the last snap before it is seen
    end: () => { stopReplay(); $("solution-text").hidden = false; },
  });
  drawGrid();
  $("show-all").hidden = false;
}

function stopReplay() {
  if (!state.replay) return;
  state.replay.stop();
  state.replay = null;
  const lost = document.activeElement === $("show-all");
  $("show-all").hidden = true;
  if (!lost) return;
  const next = [$("solve"), $("cancel")].find((button) => !button.disabled)
    ?? cellEls[state.focus[1]][state.focus[0]];
  next.focus({ preventScroll: true });
}

/** Finish the replay at once. */
function showAll() {
  stopReplay();
  drawGrid();
  $("solution-text").hidden = false;
}

// ---------------------------------------------------------------- ready to try

/** Whether the puzzle is complete enough to be worth solving. */
function puzzleReady() {
  if (state.type === "numberlink") {
    const used = labels();
    return used.length > 0 && used.every((label) => countOf(label) === 2);
  }
  if (state.type === "starbattle") {
    const [width, height] = size();
    const sizes = [...regions().values()];
    return width === height && sizes.length === width
      && sizes.every((n) => n >= state.starbattle.stars);
  }
  const need = openCells(state.tiling.cells).length;
  const have = state.tiling.pieces.reduce((sum, p) => sum + p.cells.length * p.count, 0);
  return need > 0 && have === need && state.tiling.pieces.every((p) => p.cells.length);
}

const cue = {
  was: false,         // ready when last looked
  spent: false,       // Solve has been pressed since the last change
  wanted: false,      // the two notes are still to be played
  timer: null,
  lit: false,
};

/** After a change. Loading a puzzle is ``quiet``. */
function checkReady({ quiet = false } = {}) {
  const now = puzzleReady();
  clearTimeout(cue.timer);
  cue.timer = null;                     // any change starts the wait again
  if (quiet || !now) cue.wanted = false;
  else if (!cue.was) cue.wanted = true;
  cue.was = now;
  showReady();
}

function showReady() {
  const lit = cue.was && everReady && !cue.spent;
  if (lit && !cue.lit) juice.glow($("solve"));
  cue.lit = lit;
  $("solve").classList.toggle("lit", lit);
  const words = lit ? "Ready to try" : "";
  if ($("ready").textContent !== words) $("ready").textContent = words;
  $("area").classList.toggle("match", lit && state.type === "tiling");
  if (!lit) {
    clearTimeout(cue.timer);
    cue.timer = null;
  } else if (cue.wanted && !cue.timer && !drag?.moved && !brush?.moved) {
    // Letters are placed one by one, so wait for a pause; a piece after its click.
    cue.timer = setTimeout(() => {
      cue.timer = null;
      cue.wanted = false;
      juice.notes();
    }, state.type === "tiling" ? 120 : 1000);
  }
}

const tool = () => document.querySelector('input[name="tool"]:checked').value;

function announce(text) {
  $("announce").textContent = text;
}

/** Change one square, and say what happened. */
function setCell(x, y, value) {
  const old = current().cells[y][x];
  if (old === value) return;
  current().cells[y][x] = value;
  changed({ quiet: typeof old === "string" && typeof value !== "string" });
  announce(describe(x, y));
  setupEffect(x, y, old, value);
}

/** A letter placed, or a wall or hole added or removed. */
function setupEffect(x, y, old, value) {
  const limit = !!drag?.moved;
  if (state.type === "starbattle") {
    juice.settle(cellEls[y][x]);
    const [width] = size();
    const sizes = regions();
    // the last region the board needs clicks into place
    if (sizes.size === width && sizes.get(value) === 1) juice.click();
    else juice.tick({ limit });
  } else if (typeof value === "string") {
    const ends = [];
    current().cells.forEach((row, b) => row.forEach((c, a) => {
      if (c === value) ends.push(cellEls[b][a]);
    }));
    if (ends.length === 2) {
      for (const el of ends) juice.swell(el.querySelector(".end"));
      juice.click();
    } else {
      juice.swell(cellEls[y][x].querySelector(".end"));
      juice.tick({ limit });
    }
  } else if (old === WALL || value === WALL) {
    juice.settle(cellEls[y][x]);
    juice.tick({ limit });
  }
}

function placeLetter(x, y, letter) {
  const value = current().cells[y][x];
  if (value === letter) return;
  if (countOf(letter) >= 2) {
    announce(`Letter ${letter} already has its two squares. Clear one first.`);
    return;
  }
  setCell(x, y, letter);
}

/** What a tap or the Enter key does to a square. */
function apply(x, y) {
  const value = current().cells[y][x];
  if (state.type === "tiling") setCell(x, y, value === OPEN ? WALL : OPEN);
  else if (state.type === "starbattle") setCell(x, y, state.starbattle.brush);
  else if (tool() === "wall") setCell(x, y, value === WALL ? OPEN : WALL);
  else if (tool() === "erase") setCell(x, y, OPEN);
  else if (typeof value === "string") setCell(x, y, OPEN);
  else placeLetter(x, y, nextLetter());
}

function moveFocus(x, y) {
  const [width, height] = size();
  x = Math.max(0, Math.min(width - 1, x));
  y = Math.max(0, Math.min(height - 1, y));
  const [ox, oy] = state.focus;
  if (cellEls[oy]?.[ox]) cellEls[oy][ox].tabIndex = -1;
  state.focus = [x, y];
  cellEls[y][x].tabIndex = 0;
  cellEls[y][x].focus();
}

function cellAt(target) {
  const el = target?.closest?.(".cell");
  return el && gridEl.contains(el) ? [Number(el.dataset.x), Number(el.dataset.y)] : null;
}

gridEl.addEventListener("keydown", (event) => {
  const at = cellAt(event.target);
  if (!at || event.ctrlKey && !["Home", "End"].includes(event.key) || event.metaKey || event.altKey) return;
  const [x, y] = at;
  const [width, height] = size();
  const moves = {
    ArrowLeft: [x - 1, y], ArrowRight: [x + 1, y], ArrowUp: [x, y - 1], ArrowDown: [x, y + 1],
    Home: [0, event.ctrlKey ? 0 : y], End: [width - 1, event.ctrlKey ? height - 1 : y],
  };
  if (moves[event.key]) moveFocus(...moves[event.key]);
  else if (event.key === "Enter" || event.key === " ") apply(x, y);
  else if (state.type === "starbattle") {
    if (!/^[a-z]$/i.test(event.key)) return;
    pickRegion(event.shiftKey ? event.key.toLowerCase() : event.key.toUpperCase());
    apply(x, y);
  } else if (["Delete", "Backspace"].includes(event.key)) {
    setCell(x, y, state.type === "tiling" ? WALL : OPEN);
  } else if (event.key === "#" || event.key === "-") setCell(x, y, WALL);
  else if (state.type === "numberlink" && /^[a-z]$/i.test(event.key)) {
    placeLetter(x, y, event.key.toUpperCase());
  } else return;
  event.preventDefault();
});

// Dragging paints walls, holes and erasures; a plain tap or click is "click".
let drag = null;
gridEl.addEventListener("pointerdown", (event) => {
  const at = cellAt(event.target);
  if (!at || event.button !== 0) return;
  const panning = event.pointerType === "touch" && gridEl.classList.contains("pans");
  const paints = !panning && (state.type !== "numberlink" || tool() !== "letter");
  drag = { start: at, last: at.join(), value: null, paints, moved: false };
});
gridEl.addEventListener("pointermove", (event) => {
  if (!drag?.paints) return;
  const at = cellAt(document.elementFromPoint(event.clientX, event.clientY));
  if (!at || at.join() === drag.last) return;
  if (!drag.moved) {                        // the drag starts: paint where it began
    const [sx, sy] = drag.start;
    drag.moved = true;
    apply(sx, sy);
    drag.value = current().cells[sy][sx];
  }
  drag.last = at.join();
  setCell(at[0], at[1], drag.value);
});
/** The light waits for a drag to end. */
function endDrag(ended) {
  if (!ended || drag !== ended) return;         // a newer drag has begun
  drag = null;
  if (ended.moved) checkReady({ quiet: ended.removed });
}
window.addEventListener("pointerup", () => {
  if (!drag) return;
  if (!drag.moved) drag = null;
  else setTimeout(endDrag, 0, drag);            // after the click that may follow
});
window.addEventListener("pointercancel", () => endDrag(drag));
gridEl.addEventListener("click", (event) => {
  const at = cellAt(event.target);
  if (!at || drag?.moved) return;
  moveFocus(...at);
  apply(...at);
});

// ---------------------------------------------------------------- the pieces

let editing = null;       // the piece whose squares are open for drawing
let brush = null;         // a drag over those squares

/** A shape as a small picture. */
function picture_of(cells) {
  const x0 = Math.min(...cells.map((c) => c[0]));
  const y0 = Math.min(...cells.map((c) => c[1]));
  const width = Math.max(...cells.map((c) => c[0])) - x0 + 1;
  const filled = new Set(cells.map(([x, y]) => `${x - x0},${y - y0}`));
  const height = Math.max(...cells.map((c) => c[1])) - y0 + 1;
  const box = document.createElement("span");
  box.className = "shape";
  box.setAttribute("aria-hidden", "true");
  box.style.setProperty("--span", Math.max(width, height));
  box.classList.toggle("long", Math.max(width, height) > 12);   // gaps would eat the squares
  box.style.gridTemplateColumns = `repeat(${width}, var(--dot))`;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const dot = document.createElement("span");
      if (filled.has(`${x},${y}`)) dot.className = "on";
      box.append(dot);
    }
  }
  return box;
}

/** The shape in words, for a screen reader. */
function shapeWords(cells) {
  const x0 = Math.min(...cells.map((c) => c[0]));
  const rows = new Map();
  for (const [x, y] of [...cells].sort((a, b) => a[1] - b[1] || a[0] - b[0])) {
    if (!rows.has(y)) rows.set(y, []);
    rows.get(y).push(x - x0 + 1);
  }
  const y0 = Math.min(...rows.keys());
  return `${cells.length} square${cells.length === 1 ? "" : "s"}. ` + [...rows].map(([y, columns]) =>
    `Row ${y - y0 + 1}: column${columns.length === 1 ? "" : "s"} ${columns.join(", ")}.`).join(" ");
}

function button(text, className, run) {
  const el = document.createElement("button");
  el.type = "button";
  el.textContent = text;
  el.className = className;
  el.addEventListener("click", run);
  return el;
}

/** Note the shape before the first change to it, for the click when it is done. */
function startDrawing(piece) {
  if (drawing?.piece !== piece) drawing = { piece, before: shapeText(piece.cells) };
}

/** Fill or empty one square of the piece being drawn. */
function paintSquare(piece, key, value) {
  const [x, y] = key.split(":")[1].split(",").map(Number);
  const has = piece.cells.some(([a, b]) => a === x && b === y);
  if (has === value) return false;
  startDrawing(piece);
  if (value) piece.cells.push([x, y]);
  else piece.cells = piece.cells.filter(([a, b]) => a !== x || b !== y);
  return true;
}

/** The drawing grid's size: at least 5 x 5, and always a spare column and row
 *  to grow into. */
const room = (piece) => [0, 1].map((axis) =>
  Math.min(MAX_SIDE, Math.max(5, ...piece.cells.map((c) => c[axis] + 2))));

/** The squares of the piece being drawn, as buttons. */
function editor(piece, i) {
  const filled = new Set(piece.cells.map((c) => c.join()));
  const [width, height] = room(piece);
  const shape = document.createElement("div");
  shape.className = "piece-grid";
  shape.dataset.size = room(piece).join();
  shape.style.gridTemplateColumns = `repeat(${width}, var(--square))`;
  shape.setAttribute("role", "group");
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const square = button("", "", () => {
        if (brush?.moved) return;                 // the drag has done it
        const value = square.getAttribute("aria-pressed") !== "true";
        if (!paintSquare(piece, square.dataset.key, value)) return;
        square.setAttribute("aria-pressed", value);
        changed();
        juice.tick();
        makeRoom(piece);
      });
      square.tabIndex = x || y ? -1 : 0;          // Tab goes past; arrows move
      square.dataset.key = `${i}:${x},${y}`;
      square.setAttribute("aria-pressed", filled.has(`${x},${y}`));
      square.setAttribute("aria-label", `Row ${y + 1}, column ${x + 1}`);
      shape.append(square);
    }
  }
  return shape;
}

/** Draw the list again only if the piece now needs a bigger grid, keeping the
 *  place: otherwise a tap would move the squares under the finger. */
function makeRoom(piece) {
  const grid = itemOf(piece)?.querySelector(".piece-grid");
  if (!grid) return;
  const shown = grid.dataset.size.split(",").map(Number);
  if (room(piece).every((side, axis) => side <= shown[axis])) return;
  const { scrollLeft, scrollTop } = grid;
  drawPieces();
  const next = itemOf(piece).querySelector(".piece-grid");
  [next.scrollLeft, next.scrollTop] = [scrollLeft, scrollTop];
}

/** Whether the drawing grid must be swiped to be seen, so touch cannot paint. */
function fitEditor() {
  const grid = $("pieces").querySelector(".piece-grid");
  grid?.classList.toggle("pans", grid.scrollWidth > grid.clientWidth
    || grid.scrollHeight > grid.clientHeight || grid.offsetHeight > window.innerHeight * 0.7);
}

/** A blank piece that was left behind is nothing: take it out. */
function dropBlanks(keep = null) {
  const kept = state.tiling.pieces.filter((p) => p.cells.length || p === keep);
  if (kept.length === state.tiling.pieces.length) return false;
  if (editing && !kept.includes(editing)) editing = null;
  state.tiling.pieces = kept;
  return true;
}

/** Open a piece's drawing grid, with a spare column and row on every side. */
function openEditor(piece) {
  for (const axis of [0, 1]) {
    const least = Math.min(...piece.cells.map((c) => c[axis]));
    const most = Math.max(...piece.cells.map((c) => c[axis]));
    if (least === 0 && most + 1 < MAX_SIDE) piece.cells = piece.cells.map((c) => c.map((v, i) => v + (i === axis)));
  }
  editing = piece;
  // opening changes nothing about the puzzle, so an answer stays on the board
  if (dropBlanks(piece)) changed({ pieces: true, quiet: true });
  else drawPieces();
  focusSquare(itemOf(piece).querySelector(".piece-grid button"));
}

function focusSquare(square) {
  for (const other of square.parentElement.children) other.tabIndex = other === square ? 0 : -1;
  square.focus();
}

function setCount(piece, wanted) {
  const others = state.tiling.pieces.reduce((sum, p) => sum + p.count, 0) - piece.count;
  const before = piece.count;
  piece.count = Math.max(1, Math.min(MAX_PIECES - others, Math.floor(wanted) || 1));
  changed({ quiet: piece.count < before });
  namePieces();
  return piece.count !== before;
}

function drawPieces() {
  const list = $("pieces");
  const focused = document.activeElement?.closest?.("#pieces") && document.activeElement.dataset.key;
  list.replaceChildren();
  state.tiling.pieces.forEach((piece, i) => {
    const li = document.createElement("li");
    const open = piece === editing;
    li.className = open ? "piece editing" : "piece";
    const title = document.createElement("p");
    title.className = "piece-title";

    let body;
    if (open) body = editor(piece, i);
    else {
      body = piece.cells.length ? picture_of(piece.cells) : document.createElement("span");
      if (!piece.cells.length) body.textContent = "No squares yet";
      else {
        body.removeAttribute("aria-hidden");
        body.setAttribute("role", "img");
        body.setAttribute("aria-label", shapeWords(piece.cells));
      }
    }

    const controls = document.createElement("div");
    controls.className = "row stepper";
    const count = document.createElement("input");
    count.type = "number";
    count.min = 1;
    count.max = MAX_PIECES;
    count.value = piece.count;
    count.dataset.key = `${i}:count`;
    const step = (by) => {
      if (!setCount(piece, piece.count + by)) return;
      count.value = piece.count;
      const had = document.activeElement === fewer;
      fewer.disabled = piece.count <= 1;
      // a disabled button loses the focus; not to "+", which a held Enter would press
      if (had && fewer.disabled) count.focus();
      juice.tick();
    };
    const fewer = button("−", "fewer", () => step(-1));
    fewer.dataset.key = `${i}:fewer`;
    fewer.disabled = piece.count <= 1;
    const more = button("+", "more", () => step(1));
    more.dataset.key = `${i}:more`;
    count.addEventListener("change", () => {
      setCount(piece, Number(count.value));
      count.value = piece.count;
      fewer.disabled = piece.count <= 1;
    });
    controls.append(fewer, count, more);

    const actions = document.createElement("div");
    actions.className = "row";
    const edit = button(open ? "Done" : "Edit shape", open ? "done" : "edit", () => {
      if (!open) {
        openEditor(piece);
        return;
      }
      editing = null;
      if (!piece.cells.length) {                  // nothing was drawn
        state.tiling.pieces.splice(state.tiling.pieces.indexOf(piece), 1);
        drawing = null;
        changed({ pieces: true, quiet: true });
        $("add-piece").focus();
        return;
      }
      lockNow();
      drawPieces();
      itemOf(piece).querySelector(".edit").focus();
    });
    edit.dataset.key = `${i}:edit`;
    const remove = button("Remove", "remove", () => {
      state.tiling.pieces.splice(state.tiling.pieces.indexOf(piece), 1);
      if (editing === piece) editing = null;
      changed({ pieces: true, quiet: true });
      $("add-piece").focus();
    });
    actions.append(edit, remove);
    li.append(title, body, controls, actions);
    list.append(li);
  });
  namePieces();
  fitEditor();
  if (!focused) return;
  const next = list.querySelector(`[data-key="${focused}"]`);
  if (next?.closest(".piece-grid")) {
    for (const other of next.parentElement.children) other.tabIndex = other === next ? 0 : -1;
  }
  next?.focus({ preventScroll: true });
}

/** Letters follow the counts: a piece used three times takes three letters. */
function namePieces() {
  let index = 0;
  [...$("pieces").children].forEach((li, i) => {
    const piece = state.tiling.pieces[i];
    const letter = pieceLetter(index);
    index += piece.count;
    const name = (selector, text) => li.querySelector(selector)?.setAttribute("aria-label", text);
    li.querySelector(".piece-title").textContent = `Piece ${letter}`;
    name(".piece-grid", `Shape of piece ${letter}`);
    name("input", `How many of piece ${letter}`);
    name(".fewer", `One fewer of piece ${letter}`);
    name(".more", `One more of piece ${letter}`);
    name(".edit", `Edit shape of piece ${letter}`);
    name(".done", `Done drawing piece ${letter}`);
    name(".remove", `Remove piece ${letter}`);
  });
}

// A drag fills or empties squares of the piece being drawn.
// Arrows move about the drawing grid, and Escape is Done.
$("pieces").addEventListener("keydown", (event) => {
  const square = event.target.closest(".piece-grid button");
  if (!square || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === "Escape") {
    event.stopPropagation();
    square.closest(".piece").querySelector(".done").click();
    return;
  }
  const by = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
  if (!by) return;
  event.preventDefault();
  const [x, y] = square.dataset.key.split(":")[1].split(",").map(Number);
  const next = square.parentElement.querySelector(`[data-key$=":${x + by[0]},${y + by[1]}"]`);
  if (next) focusSquare(next);
});

$("pieces").addEventListener("pointerdown", (event) => {
  const square = event.target.closest(".piece-grid button");
  if (!square || event.button !== 0 || !editing) return;
  if (event.pointerType === "touch" && square.parentElement.classList.contains("pans")) return;
  brush = {
    piece: editing, value: square.getAttribute("aria-pressed") !== "true",
    start: square, last: square.dataset.key, moved: false,
  };
});
window.addEventListener("pointermove", (event) => {
  if (!brush || !(event.buttons & 1)) return;
  const square = document.elementFromPoint(event.clientX, event.clientY)?.closest(".piece-grid button");
  if (!square || square.dataset.key === brush.last) return;
  const grid = brush.start.parentElement;
  if (square.parentElement !== grid) return;
  // every square on the way, or a quick drag leaves gaps
  const at = (key) => key.split(":")[1].split(",").map(Number);
  const [from, to] = [at(brush.last), at(square.dataset.key)];
  const steps = Math.max(Math.abs(to[0] - from[0]), Math.abs(to[1] - from[1]));
  const squares = brush.moved ? [] : [brush.start];
  for (let k = 1; k <= steps; k++) {
    const [x, y] = from.map((v, i) => Math.round(v + (to[i] - v) * (k / steps)));
    squares.push(grid.querySelector(`[data-key$=":${x},${y}"]`));
  }
  brush.moved = true;
  brush.last = square.dataset.key;
  for (const el of squares) {
    if (!paintSquare(brush.piece, el.dataset.key, brush.value)) continue;
    el.setAttribute("aria-pressed", brush.value);
    changed({ quiet: !brush.value });
    juice.tick({ limit: true });
  }
});
function endBrush(ended) {
  if (!ended || brush !== ended) return;         // a newer drag has begun
  brush = null;
  if (!ended.moved) return;
  makeRoom(ended.piece);
  checkReady({ quiet: !ended.value });
}
window.addEventListener("pointerup", () => {
  if (!brush) return;
  if (!brush.moved) brush = null;
  else setTimeout(endBrush, 0, brush);           // after the click that may follow
});
window.addEventListener("pointercancel", () => endBrush(brush));

// The piece being drawn square by square locks in at Done, or at the first tap
// or key press outside it.
let drawing = null;       // { piece, before: its shape when drawing began }

const itemOf = (piece) => $("pieces").children[state.tiling.pieces.indexOf(piece)];

function lockNow() {
  if (!drawing) return;
  const { piece, before } = drawing;
  drawing = null;
  if (!piece.cells.length || shapeText(piece.cells) === before) return;
  // After the tap has done its own work, which may redraw or remove the piece.
  setTimeout(() => {
    const item = itemOf(piece);
    if (!item || state.type !== "tiling") return;       // removed or left: quiet
    juice.settle(item);
    juice.click();
  }, 0);
}

function lockIn(event) {
  if (brush?.moved) return;                       // a drag that ends outside
  if (!drawing || itemOf(drawing.piece)?.contains(event.target)) return;
  lockNow();
}

function areaText() {
  const need = openCells(state.tiling.cells).length;
  const have = state.tiling.pieces.reduce((sum, p) => sum + p.cells.length * p.count, 0);
  const next = (have < need ? ` Add ${need - have} more.` : have > need ? ` Remove ${have - need}.` : "")
    + (state.tiling.pieces.some((p) => !p.cells.length) ? " One piece is still blank." : "");
  return `The board has ${need} square${need === 1 ? "" : "s"} to cover; the pieces have ${have}.${next}`;
}

function addPiece(cells, count = 1) {
  const total = state.tiling.pieces.reduce((sum, p) => sum + p.count, 0);
  if (total + count > MAX_PIECES) return null;
  const key = shapeText(cells);
  const same = state.tiling.pieces.find((p) => p.cells.length && shapeText(p.cells) === key);
  if (same && cells.length) {
    same.count += count;
    return same;
  }
  const piece = { cells, count };
  state.tiling.pieces.push(piece);
  return piece;
}

// -------------------------------------------------------------- keeping up

/** After any edit: the old answer is gone, and the text follows the drawing. */
function changed({ pieces = false, keepHash = false, quiet = false } = {}) {
  const stopped = busy;
  if (stopped) stop("Cancelled: the puzzle changed.");
  stopReplay();
  gridEl.parentElement.classList.remove("refused");
  cue.spent = false;
  if (state.answer || $("status").dataset.kind) {
    const kind = $("status").dataset.kind;
    const solved = state.answer || ["unique", "multiple", "none"].includes(kind);
    state.answer = null;
    // A solve that the change itself cut short keeps saying so.
    if (solved) showStatus("", "Changed since it was last solved.");
    else if (!stopped) showStatus("", "Not solved yet.");
    $("rating").textContent = "";
    $("rate").hidden = true;
    $("solution-text").hidden = true;
  }
  if (!keepHash && location.hash) history.replaceState(null, "", location.pathname + location.search);
  if (pieces) drawPieces();
  drawGrid();
  if (state.type === "starbattle") drawSwatches();
  $("text").value = puzzleText();
  $("command").textContent = command();
  $("paste-error").textContent = "";
  $("copied").textContent = "";
  $("copied-text").textContent = "";
  $("area").textContent = state.type === "tiling" ? areaText() : "";
  warnAboutSize();
  if (!drag?.moved && !brush?.moved) checkReady({ quiet });
  else if (drag?.moved) {                                      // wait for the drag to end
    clearTimeout(cue.timer);
    cue.timer = null;
    drag.removed ||= quiet;
  }
}

function openSquares() {
  if (state.type === "tiling") return openCells(state.tiling.cells).length;
  return current().cells.flat().filter((c) => c !== WALL).length;
}

function warnAboutSize() {
  const big = openSquares()
    > { tiling: TILING_WARN, numberlink: NUMBERLINK_WARN, starbattle: STAR_WARN }[state.type];
  let text = "";
  if (big) {
    text = (state.type === "tiling"
      ? "This is a very large board. A solution is often found quickly, but it can take many "
        + "minutes or not finish. "
      : "This is likely to be too large for the browser: it may take many minutes or not finish. ")
      + "You can try, and Cancel works at any time.";
  }
  // Written only when it changes, or a screen reader repeats it on every edit.
  if ($("size-warning").textContent !== text) $("size-warning").textContent = text;
}

/** Show the whole page for the current type: tools, size boxes, grid, pieces. */
function refresh({ keepHash = false } = {}) {
  const tiling = state.type === "tiling";
  const stars = state.type === "starbattle";
  document.querySelector(`input[name="type"][value="${state.type}"]`).checked = true;
  $("tools-numberlink").hidden = tiling || stars;
  $("tools-tiling").hidden = !tiling;
  $("tools-starbattle").hidden = !stars;
  $("stars").value = state.starbattle.stars;
  const steps = {
    tiling: ["Set the board’s size, and cut any holes.", "Add pieces until they fill the board.", "Press Solve."],
    numberlink: ["Set the size, and add any walls.", "Place each letter twice: its path joins the two.",
      "Press Solve."],
    starbattle: ["Set the size, or load an example.", "Press Make one for me, or paint as many regions as rows.",
      "Press Solve. Stars may not touch, even at a corner."],
  }[state.type];
  $("steps").replaceChildren(...steps.map((text) => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
  $("grid-help").textContent = stars
    ? "Tap a square, or press Space, to put it in the chosen region. Drag to paint. A letter key "
      + "chooses that region and paints; arrow keys move."
    : tiling
    ? "Tap a square, or press Space, to cut a hole or fill it again. Drag to paint. Arrow keys move, "
      + "on the board and on a piece being drawn; Escape closes the piece."
    : "With Letters chosen, tap an empty square to place the next letter, or a letter to remove it. "
      + "Keys: arrows move, a to z place a letter, # makes a wall, Delete clears.";
  $("grid-help").textContent += " On a touch screen, swiping a grid too big to show whole moves it.";
  [$("width").value, $("height").value] = size();
  $("fill").checked = state.numberlink.fill;
  $("rotate").checked = state.tiling.rotate;
  $("reflect").checked = state.tiling.reflect;
  const list = $("example");
  if (list.dataset.type !== state.type) {
    list.dataset.type = state.type;
    list.replaceChildren(...EXAMPLES[state.type].map(([name], i) => new Option(name, i)));
  }
  buildGrid();
  changed({ pieces: tiling, keepHash, quiet: true });     // loaded, not drawn
}

/** Read a paste or a link's contents into the drawing. Throws if it is bad. */
function load(puzzle) {
  if (puzzle.type === "numberlink") {
    const cells = parseGrid(puzzle.grid);
    state.numberlink = { cells, fill: puzzle.fill };
  } else if (puzzle.type === "starbattle") {
    const cells = parseGrid(puzzle.grid);
    if (cells.flat().some((c) => c === OPEN || c === WALL)) {
      throw new Error("Every square has to be in a region.");
    }
    if (cells.length !== cells[0].length) throw new Error("A Star Battle board has to be square.");
    state.starbattle = { cells, stars: puzzle.stars, brush: cells[0][0] };
  } else {
    const cells = tilingRows(puzzle.board, "The board");
    if (puzzle.pieces.length > MAX_PIECES) throw new Error(`More than ${MAX_PIECES} pieces.`);
    const shapes = puzzle.pieces.map((text, i) => {
      const found = openCells(tilingRows(text, `Piece ${i + 1}`));
      if (!found.length) throw new Error(`Piece ${i + 1} has no squares.`);
      const x0 = Math.min(...found.map((c) => c[0]));
      const y0 = Math.min(...found.map((c) => c[1]));
      return found.map(([x, y]) => [x - x0, y - y0]);
    });
    state.tiling = { cells, pieces: [], rotate: !!puzzle.rotate, reflect: !!puzzle.reflect };
    for (const shape of shapes) addPiece(shape);
  }
  state.type = puzzle.type;
}

// ------------------------------------------------------------------ the link

let linkError = "";

function linkFor() {
  const params = new URLSearchParams();
  if (state.type === "numberlink") {
    params.set("g", formatGrid(state.numberlink.cells));
    if (!state.numberlink.fill) params.set("nofill", "1");
  } else if (state.type === "starbattle") {
    params.set("s", formatGrid(state.starbattle.cells));
    params.set("k", state.starbattle.stars);
  } else {
    params.set("b", boardText());
    for (const text of drawnPieceTexts()) params.append("p", text);
    if (state.tiling.rotate) params.set("r", "1");
    if (state.tiling.reflect) params.set("m", "1");
  }
  // Commas and dots are fine in a link, and much easier to read unescaped.
  const query = params.toString().replaceAll("%2C", ",");
  return `${location.href.split("#")[0]}#${query}`;
}

/** The message is under Advanced, so open it. */
function showLinkError() {
  $("paste-error").textContent = linkError;
  if (!linkError) return;
  $("advanced").open = true;
  $("paste-error").scrollIntoView({ block: "nearest" });
}

// True if the address held a puzzle and it is now drawn.
function loadLink() {
  if (location.hash.length < 2) return false;
  const params = new URLSearchParams(location.hash.slice(1));
  try {
    if (params.has("g")) {
      load({ type: "numberlink", grid: params.get("g"), fill: !params.has("nofill") });
    } else if (params.has("s")) {
      const stars = Number(params.get("k") ?? 1);
      if (![1, 2, 3].includes(stars)) throw new Error("A Star Battle link takes 1, 2 or 3 stars.");
      load({ type: "starbattle", grid: params.get("s"), stars });
    } else if (params.has("b")) {
      load({
        type: "tiling", board: params.get("b"), pieces: params.getAll("p"),
        rotate: params.has("r"), reflect: params.has("m"),
      });
    } else if (params.has("p")) {
      throw new Error("It has pieces but no board.");
    } else return false;
  } catch (error) {
    linkError = `The link does not hold a puzzle this page can read. ${error.message}`;
    showLinkError();
    return false;
  }
  if (busy) stop("Cancelled: the puzzle changed.");
  state.answer = null;
  refresh({ keepHash: true });
  return true;
}

// ---------------------------------------------------------------- the solver

let worker = null;
let ready = false;
let everReady = false;      // loaded at least once
let busy = false;           // a solve or a rating is under way
let serial = 0;             // replies to older requests are ignored
let waiting = null;         // { id, resolve }
let offline = false;

function engineText() {
  if (!ready) return "Loading the solver…";
  return offline ? "Solver ready. The page now works offline." : "Solver ready.";
}

function buttons() {
  $("solve").disabled = !ready || busy;
  $("cancel").disabled = !busy;
  $("rate").disabled = !ready || busy;
  $("make").disabled = !ready || busy;
  showReady();
}

function startWorker() {
  ready = false;
  buttons();
  $("engine").textContent = engineText();
  worker = new Worker("worker.js", { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.type === "ready") {
      ready = true;
      everReady = true;
      $("engine").textContent = engineText();
      buttons();
      keepForOffline();
    } else if (data.type === "failed") {
      $("engine").textContent = `The solver could not start: ${data.error}`;
    } else if (data.type === "crashed") {
      stop("The solver stopped: this puzzle is too large to solve here.",
        "Difficulty: not worked out. The solver stopped: it takes too much memory here.");
    } else if (waiting && data.id === waiting.id) {
      const { resolve } = waiting;
      waiting = null;
      resolve(JSON.parse(data.reply));
    }
  };
  worker.onerror = (event) => {
    event.preventDefault();
    if (ready && busy) stop("The solver stopped unexpectedly.", "Difficulty: not worked out. "
      + "The solver stopped unexpectedly.");
    else $("engine").textContent = "The solver could not start. Reload the page to try again.";
  };
}

/** Kill whatever is running and start a fresh solver. Always works. */
function stop(message, rating = "Difficulty: not worked out (cancelled).") {
  worker.terminate();
  waiting = null;
  serial++;
  busy = false;
  if (state.answer) {
    $("rating").textContent = rating;
    $("rate").hidden = false;
  } else {
    showStatus("cancelled", message);
    $("rating").textContent = "";
  }
  startWorker();
}

function ask(message) {
  const id = ++serial;
  return new Promise((resolve) => {
    waiting = { id, resolve };
    worker.postMessage({ id, request: JSON.stringify(message) });
  });
}

function showStatus(kind, text) {
  const status = $("status");
  status.dataset.kind = kind;
  status.textContent = text;
}

const seconds = (ms) => (ms < 100 ? "under 0.1 s" : `${(ms / 1000).toFixed(1)} s`);

async function solve() {
  if (!ready || busy) return;
  busy = true;
  cue.spent = true;
  cue.wanted = false;
  buttons();
  const id = serial + 1;
  stopReplay();
  gridEl.parentElement.classList.remove("refused");
  state.answer = null;
  drawGrid();
  $("rating").textContent = "";
  $("rate").hidden = true;
  $("solution-text").hidden = true;
  showStatus("busy", "Solving…");
  $("cancel").focus({ preventScroll: true });
  const start = performance.now();
  const slow = setTimeout(() => {
    if (serial !== id) return;
    showStatus("busy", "Still working. A puzzle with no solution, or a very large one, can "
      + "take many minutes in the browser. Cancel works at any time.");
  }, SLOW_AFTER);
  const reply = await ask(request("solve"));
  clearTimeout(slow);
  if (serial !== id) return;
  const took = seconds(performance.now() - start);
  if (!reply.ok) {
    showStatus("error", `This puzzle can't be solved as it is. ${reply.error}`);
  } else if (reply.status === "none") {
    state.answer = reply;
    showStatus("none", `No solution. ${reply.reason}`.trim());
    bringGridIntoView();                      // only a proof that there is none
    juice.shake(gridEl.parentElement);
  } else {
    state.answer = reply;
    showStatus(reply.status, reply.status === "unique"
      ? `Solved in ${took}. This is the only solution.`
      : `Solved in ${took}. There is more than one solution; one of them is shown.`);
    $("solution-text").textContent = reply.text;
    present();
    if (openSquares() > RATE_AT_ONCE[state.type]) {
      $("rating").textContent = "Difficulty: not worked out. For a puzzle this large it can "
        + "take many minutes.";
      $("rate").hidden = false;
    } else if (!await rate()) return;
  }
  finish();
}

/** Ask for the difficulty of the solved puzzle. False if cancelled meanwhile. */
async function rate() {
  $("rating").textContent = "Working out the difficulty…";
  const several = state.answer.status === "multiple";
  const id = serial + 1;
  const rated = await ask(request("rate"));
  if (serial !== id) return false;
  $("rating").textContent = !rated.ok ? `Difficulty: not available. ${rated.error}`
    : `Difficulty: ${rated.words} (score ${rated.rating.score.toFixed(2)}).`
      + (several ? " Only a rough guide when there are several answers." : "");
  return true;
}

/** Solve is off while the new solver starts, so go back to the grid. */
function cancel() {
  const lost = [$("cancel"), $("rate"), document.body].includes(document.activeElement);
  stop("Cancelled.");
  announce("Cancelled.");
  if (lost) cellEls[state.focus[1]][state.focus[0]].focus({ preventScroll: true });
}

/** The solver is free again; put the focus somewhere useful. */
function finish() {
  const lost = [$("cancel"), $("rate"), document.body].includes(document.activeElement);
  busy = false;
  buttons();
  if (lost) $("solve").focus({ preventScroll: true });
}

// ------------------------------------------------------------------- offline

let registering = false;

/** Store the page's files, so that it opens without a connection next time. */
async function keepForOffline() {
  if (registering || !("serviceWorker" in navigator)) return;
  registering = true;
  try {
    await navigator.serviceWorker.register("sw.js");
    const { active } = await navigator.serviceWorker.ready;
    // "ready" means a worker is in charge, not that its files are stored: they
    // can have been cleared, and still be on their way back. Ask the worker.
    const { port1, port2 } = new MessageChannel();
    active.postMessage("stored?", [port2]);
    offline = await new Promise((done) => { port1.onmessage = ({ data }) => done(data); });
    if (ready) $("engine").textContent = engineText();
  } catch {
    registering = false;          // private windows and plain http: no offline copy
  }
}

// ------------------------------------------------------------------ controls

async function copy(text, note, done, otherwise) {
  try {
    await navigator.clipboard.writeText(text);
    $(note).textContent = done;
  } catch {
    $(note).textContent = `Could not reach the clipboard. ${otherwise()}`;
  }
}

for (const radio of document.querySelectorAll('input[name="type"]')) {
  radio.addEventListener("change", () => {
    if (busy) stop("Cancelled: the puzzle changed.");
    state.type = radio.value;
    state.answer = null;
    refresh();
  });
}
for (const radio of document.querySelectorAll('input[name="tool"]')) {
  radio.addEventListener("change", drawGrid);
}

function resize() {
  const clamp = (input, old) => {
    const n = Math.floor(Number(input.value));
    return input.value.trim() && Number.isFinite(n) ? Math.max(1, Math.min(MAX_SIDE, n)) : old;
  };
  const [width, height] = size();
  let w = clamp($("width"), width);
  let h = clamp($("height"), height);
  if (state.type === "starbattle") {          // always square
    if (w === width) w = h;
    else h = w;
  }
  [$("width").value, $("height").value] = [w, h];
  if (w === width && h === height) return;
  const old = current().cells;
  // a new square joins its neighbour's region, so no region appears from nowhere
  const fresh = (x, y) => (state.type === "starbattle"
    ? old[Math.min(y, height - 1)][Math.min(x, width - 1)] : OPEN);
  current().cells = blank(w, h, OPEN).map((row, y) => row.map((v, x) => old[y]?.[x] ?? fresh(x, y)));
  buildGrid();
  changed();
  cellEls.forEach((row, y) => row.forEach((el, x) => {
    if (x >= width || y >= height) juice.grow(el);
  }));
  juice.tick();
}
$("width").addEventListener("change", resize);
$("height").addEventListener("change", resize);

$("clear").addEventListener("click", () => {
  const [width, height] = size();
  current().cells = blank(width, height, state.type === "starbattle" ? "A" : OPEN);
  if (state.type === "starbattle") state.starbattle.brush = "A";
  changed({ quiet: true });
  announce("Grid cleared.");
});
$("fill").addEventListener("change", () => { state.numberlink.fill = $("fill").checked; changed(); });
$("rotate").addEventListener("change", () => { state.tiling.rotate = $("rotate").checked; changed(); });
$("reflect").addEventListener("change", () => { state.tiling.reflect = $("reflect").checked; changed(); });

/** Add a ready-made shape by name, or with no name a blank one to draw. */
function choose(name) {
  const blank = state.tiling.pieces.find((p) => !p.cells.length);
  if (!name && blank) {                       // one blank is enough
    openEditor(blank);
    return;
  }
  dropBlanks();
  const piece = addPiece(name ? openCells(parseGrid(PRESETS[name])) : []);
  if (!piece) {
    announce(`No more than ${MAX_PIECES} pieces.`);
    return;
  }
  editing = name ? null : piece;
  changed({ pieces: true });
  if (name) {                               // a ready-made shape snaps in
    juice.settle(itemOf(piece));
    juice.click();
    announce(`${name} added.`);
  } else {
    itemOf(piece).querySelector(".piece-grid button").focus();
    announce("Blank piece added. Fill in its squares, then press Done.");
  }
}

for (const [name, text] of Object.entries(PRESETS)) {
  const cells = openCells(parseGrid(text));
  const add = button("", "preset", () => choose(name));
  add.setAttribute("aria-label", `Add ${name}`);
  add.title = name;
  add.append(picture_of(cells));
  if (cells.length < 5) $("add-piece").before(add);
  else $("palette-more").append(add);
}
$("add-piece").addEventListener("click", () => choose(""));
$("clear-pieces").addEventListener("click", () => {
  state.tiling.pieces = [];
  changed({ pieces: true, quiet: true });
  announce("All pieces removed.");
});

$("stars").addEventListener("change", () => {
  state.starbattle.stars = Number($("stars").value);
  changed();
});

/** Have the solver make a puzzle of the board's size, and draw it. */
async function make() {
  if (!ready || busy) return;
  const [size_] = size();
  busy = true;
  buttons();
  const id = serial + 1;
  // any answer is put away first, as Solve does, so that Cancel means this
  stopReplay();
  gridEl.parentElement.classList.remove("refused");
  state.answer = null;
  drawGrid();
  $("rating").textContent = "";
  $("rate").hidden = true;
  $("solution-text").hidden = true;
  showStatus("busy", "Making a puzzle… A large board can take a while; Cancel works at any time.");
  $("cancel").focus({ preventScroll: true });
  $("status").scrollIntoView({ block: "nearest" });    // on a phone it is far below
  const reply = await ask({
    op: "generate", type: "starbattle", size: size_, stars: state.starbattle.stars,
    seed: crypto.getRandomValues(new Uint32Array(1))[0],
  });
  if (serial !== id) return;
  const lost = [$("cancel"), document.body].includes(document.activeElement);
  busy = false;
  buttons();
  if (!reply.ok) {
    showStatus("error", reply.error);
    $("status").scrollIntoView({ block: "nearest" });
  } else {
    load({ type: "starbattle", grid: reply.grid, stars: state.starbattle.stars });
    state.answer = null;
    refresh();
    showStatus("made", "A new puzzle is on the board. Press Solve to see its answer.");
    bringGridIntoView();
    juice.click();
    announce("A new puzzle is on the board.");
  }
  if (lost) $("make").focus({ preventScroll: true });
}
$("make").addEventListener("click", make);

$("load-example").addEventListener("click", () => {
  const [name, text] = EXAMPLES[state.type][Number($("example").value)];
  if (busy) stop("Cancelled: the puzzle changed.");
  state.answer = null;
  load(state.type === "numberlink" ? { type: "numberlink", grid: text, fill: true } : parsePaste(text));
  refresh();
  announce(`Example loaded: ${name}.`);
});

$("use-text").addEventListener("click", () => {
  const typed = $("text").value;
  // the board's own text before any piece is drawn: it is on the grid already
  if (state.type === "tiling" && !drawnPieceTexts().length && typed === puzzleText()) return;
  try {
    let puzzle = parsePaste(typed);
    // bare grid text pasted on the Star Battle page is a region map
    if (state.type === "starbattle" && !/(^|\s)-[a-z-]/i.test(typed.trim())) {
      puzzle = { type: "starbattle", grid: puzzle.grid, stars: state.starbattle.stars };
    }
    if (busy) stop("Cancelled: the puzzle changed.");
    load(puzzle);
  } catch (error) {
    $("paste-error").textContent = $("text").value.trim()
      ? `That text is not a puzzle. ${error.message}` : error.message;
    return;
  }
  state.answer = null;
  refresh();
  announce("Puzzle drawn from the text.");
});
$("copy-text").addEventListener("click", () => copy(puzzleText(), "copied-text", "Text copied.", () => {
  $("text").value = puzzleText();
  $("text").select();
  return "The text is selected in the box above: copy it from there.";
}));
$("copy-link").addEventListener("click", () => {
  const link = linkFor();
  history.replaceState(null, "", link);
  copy(link, "copied", "Link copied.",
    () => "The link is now in the address bar: copy it from there.");
});

$("solve").addEventListener("click", () => {
  if (state.type === "tiling" && dropBlanks()) changed({ pieces: true, quiet: true });
  solve();
});
$("show-all").addEventListener("click", showAll);
juice.sound.on = $("sound").checked;
$("sound").addEventListener("change", () => {
  juice.sound.on = $("sound").checked;
  juice.unlock();
});
// Capturing, so sound is allowed before the control's own handler wants it.
for (const type of ["pointerdown", "pointerup", "keydown", "click"]) {
  document.addEventListener(type, juice.unlock, true);
}
document.addEventListener("pointerup", lockIn, true);
document.addEventListener("keydown", lockIn, true);
$("rate").addEventListener("click", async () => {
  if (!ready || busy) return;
  busy = true;
  buttons();
  $("cancel").focus({ preventScroll: true });
  $("rate").hidden = true;
  if (await rate()) finish();
});
$("cancel").addEventListener("click", () => { if (busy) cancel(); });
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && busy) cancel();
});
window.addEventListener("hashchange", loadLink);
window.addEventListener("resize", () => { fitCells(); showNext(); fitEditor(); });

const announcer = document.createElement("p");
announcer.id = "announce";
announcer.className = "visually-hidden";
announcer.setAttribute("role", "status");
document.body.append(announcer);

startWorker();
if (!loadLink()) {
  load({ type: "numberlink", grid: EXAMPLES.numberlink[0][1], fill: true });
  refresh({ keepHash: true });
  showLinkError();                                // drawing the example cleared it
}
