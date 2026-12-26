// The library's grid text format (see puzzlesolvers/gridfmt.py), in JavaScript,
// so that the page can draw what is pasted without waiting for Python.
// tests/test_web_grid.py checks the two against each other.

export const OPEN = true;
export const WALL = false;
export const MAX_SIDE = 30;          // the same limits as puzzlesolvers/webapi.py
export const MAX_PIECES = 200;
export const MAX_LABEL = 8;

const INTEGER = /^[+-]?\d+$/;

/** Rows of OPEN, WALL or label strings. Throws an Error with a plain message. */
export function parseGrid(input) {
  const text = String(input).replaceAll("\\", "").replaceAll(";", ".").trim();
  if (!text) throw new Error("The grid text is empty.");
  if (text.length > 20000) throw new Error("The grid text is too long.");
  const rows = [];
  for (const raw of text.split(".")) {
    const row = [];
    for (let token of raw.split(",")) {
      token = token.trim();
      if (!token) continue;
      if (INTEGER.test(token)) {
        const n = Number(token);
        const length = n > 0 ? n : Math.max(1, -n);
        if (row.length + length > MAX_SIDE) throw tooWide();
        for (let i = 0; i < length; i++) row.push(n > 0 ? OPEN : WALL);
      } else {
        if (/^[+-]?\p{Nd}+$/u.test(token)) {
          throw new Error(`Write numbers with the digits 0 to 9, not "${token.slice(0, 8)}".`);
        }
        // a label is shown in a command to copy: a terminal would obey these
        if (/\p{Cc}/u.test(token)) throw new Error("A label has a character that cannot be shown.");
        if ([...token].length > MAX_LABEL) {
          throw new Error(`The label "${[...token].slice(0, MAX_LABEL).join("")}…" is too long.`);
        }
        if (/\s/.test(token)) {
          throw new Error(`"${token}" has a space in it. Separate squares with commas.`);
        }
        if (row.length + 1 > MAX_SIDE) throw tooWide();
        row.push(token);
      }
    }
    if (row.length) rows.push(row);
    if (rows.length > MAX_SIDE) throw new Error(`The grid has more than ${MAX_SIDE} rows.`);
  }
  if (!rows.length) throw new Error("The grid text has no squares.");
  const width = Math.max(...rows.map((row) => row.length));
  for (const row of rows) while (row.length < width) row.push(WALL);
  return rows;
}

function tooWide() {
  return new Error(`The grid is wider than ${MAX_SIDE} squares.`);
}

/**
 * The rows of a tiling board or piece. These are numbers only, so anything else
 * is refused rather than quietly read as a wall. `what` names it in the message
 * ("The board", "Piece 2"); puzzlesolvers/tiling.py says the same.
 */
export function tilingRows(text, what) {
  if (!String(text).replaceAll("\\", "").trim()) throw new Error(`${what} is empty.`);
  if (/\\(?![-\\])/.test(text)) throw new Error(`${what}: a backslash only goes before a '-'.`);
  let rows;
  try {
    rows = parseGrid(text);
  } catch (error) {
    const named = error.message.replace(/^The grid( text)?/, what);
    if (named === error.message) throw new Error(`${what}: ${named}`);
    throw new Error(named.replace(/^The board has no squares\.$/, "The board has no squares to cover."));
  }
  const label = rows.flat().find((cell) => cell !== OPEN && cell !== WALL);
  if (label !== undefined) throw new Error(`${what}: '${label}' is not a number.`);
  return rows;
}

/** The inverse of parseGrid. */
export function formatGrid(rows) {
  return rows.map((row) => {
    const tokens = [];
    let kind = null;
    let length = 0;
    const flush = () => {
      if (kind !== null) tokens.push(String(kind === OPEN ? length : -length));
      kind = null;
      length = 0;
    };
    for (const cell of row) {
      if (cell === OPEN || cell === WALL) {
        if (cell !== kind) flush();
        kind = cell;
        length++;
      } else {
        flush();
        tokens.push(cell);
      }
    }
    flush();
    return tokens.join(",") || "0";
  }).join(".");
}

/** Grid text for a list of [x, y] cells, cropped to the box around them. */
export function shapeText(cells) {
  if (!cells.length) return "0";
  const x0 = Math.min(...cells.map((c) => c[0]));
  const y0 = Math.min(...cells.map((c) => c[1]));
  const width = Math.max(...cells.map((c) => c[0])) - x0 + 1;
  const height = Math.max(...cells.map((c) => c[1])) - y0 + 1;
  const rows = Array.from({ length: height }, () => Array(width).fill(WALL));
  for (const [x, y] of cells) rows[y - y0][x - x0] = OPEN;
  for (const row of rows) while (row.length && row.at(-1) === WALL) row.pop();
  return formatGrid(rows);
}

/** The [x, y] cells of parsed rows that are open (labels and walls are not). */
export function openCells(rows) {
  const out = [];
  rows.forEach((row, y) => row.forEach((cell, x) => {
    if (cell === OPEN) out.push([x, y]);
  }));
  return out;
}

// Split a command line into words, honouring quotes.
function words(line) {
  const out = [];
  const pattern = /'([^']*)'|"([^"]*)"|\\(.)|([^\s'"\\]+)/g;
  let match;
  let end = -1;
  while ((match = pattern.exec(line)) !== null) {
    const word = match[1] ?? match[2] ?? match[3] ?? match[4];
    if (match.index === end) out[out.length - 1] += word;
    else out.push(word);
    end = pattern.lastIndex;
  }
  return out;
}

/**
 * What a paste describes. Accepts bare grid text (Numberlink), or the
 * command line's arguments, with or without what comes before them:
 *   -g GRID [--no-fill]
 *   -b BOARD -p PIECE ... [--rotate] [--reflect]
 *   -g REGIONS --stars N
 */
export function parsePaste(input) {
  let text = String(input).trim().replace(/^Puzzle:\s*/, "");
  if (!text) throw new Error("There is nothing to read. Paste a puzzle into the box first.");
  if (text.length > 20000) throw new Error("That text is too long to be a puzzle.");
  if (!/(^|\s)-[a-z-]/i.test(text)) {
    return { type: "numberlink", grid: text.replace(/^(['"])(.*)\1$/s, "$2"), fill: true };
  }
  // "--stars=2" means "--stars 2", as it does to the command line
  const list = words(text.replace(/\\\r?\n/g, " "))
    .flatMap((word) => /^(--[a-z-]+)=(.*)$/s.exec(word)?.slice(1) ?? [word]);
  const value = {};
  const pieces = [];
  const flags = new Set();
  for (let i = 0; i < list.length; i++) {
    const word = list[i];
    if (word === "-g" || word === "--grid" || word === "-b" || word === "--board") {
      const key = word === "-g" || word === "--grid" ? "grid" : "board";
      if (i + 1 >= list.length) throw new Error(`Nothing follows ${word}.`);
      value[key] = list[++i];
    } else if (word === "-p" || word === "--pieces") {
      while (i + 1 < list.length && !/^-[a-z-]/i.test(list[i + 1])) pieces.push(list[++i]);
    } else if (word === "--stars") {
      if (i + 1 >= list.length) throw new Error(`Nothing follows ${word}.`);
      value.stars = list[++i];
    } else if (["--no-fill", "--rotate", "--reflect"].includes(word)) {
      flags.add(word);
    } else if (["-m", "--max", "--backend"].includes(word)) {
      i++;                                  // its value; also "python -m puzzlesolvers"
    } else if (/^-[a-z-]/i.test(word)
        && !["-v", "-vv", "-s", "--solve", "-c", "--color", "--verbose", "--difficulty"].includes(word)) {
      throw new Error(`The page does not understand "${word}".`);
    }
  }
  if (value.stars !== undefined || list.includes("starbattle")) {
    if (value.grid === undefined) throw new Error("A Star Battle puzzle needs -g and the regions.");
    value.stars ??= "1";                                   // as the command line does
    if (!/^[123]$/.test(value.stars)) throw new Error("--stars takes 1, 2 or 3.");
    return { type: "starbattle", grid: value.grid, stars: Number(value.stars) };
  }
  if (value.grid !== undefined) {
    return { type: "numberlink", grid: value.grid, fill: !flags.has("--no-fill") };
  }
  if (value.board !== undefined) {
    if (!pieces.length) throw new Error("A tiling puzzle needs pieces: add -p and the pieces.");
    if (pieces.length > MAX_PIECES) throw new Error(`More than ${MAX_PIECES} pieces.`);
    return {
      type: "tiling", board: value.board, pieces,
      rotate: flags.has("--rotate"), reflect: flags.has("--reflect"),
    };
  }
  throw new Error("Found no puzzle: expected -g for Numberlink, -b and -p for tiling, or -g and --stars for Star Battle.");
}
