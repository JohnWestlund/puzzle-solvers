# The web page

A static page where a person draws a Numberlink, tiling or Star Battle puzzle
and has it solved in the browser. It runs this same Python library with
[Pyodide](https://pyodide.org) 314.0.8 in a web worker. There is no server
code.

| desktop | phone |
|---|---|
| ![desktop](screenshots/desktop-numberlink.png) | <img src="screenshots/phone-numberlink.png" width="260" alt="phone"> |

More pictures are in [`screenshots/`](screenshots).

## Using it

A short list above the grid gives the three steps, and a line over the grid says
what the next tap will do. For tiling, a shape is added by tapping its picture,
and tapping it again adds another. **Draw your own** opens a grid to tap or drag
on, and **Done** closes it. Each piece then shows its picture, a count with − and
+, **Edit shape** and **Remove**, and a line says how many squares are still to
be filled.

For Star Battle, pick a region and tap or drag squares into it (letter keys do
the same), or press **Make one for me**: the page makes a puzzle with one answer,
up to 12x12 with one star and 10x10 with two.

**Copy link** shares the puzzle. The puzzle as command line text, to copy or to
paste, is under **Advanced**, with the full command and a link to the
repository on GitHub. **Before publishing**, make sure that the repository's
default branch has the `puzzlesolvers` command, or that link leads people to
code that does not have it.

## Build it

```
python tools/build_web.py
```

This writes a clean copy to `dist/web/`. It needs Python and nothing else:
3.9 (what macOS developer tools ship) and 3.13 give the same bytes. The library
and its tests need 3.10. The first run downloads Pyodide from the npm registry, checks its
SHA-256 and keeps it in `.cache/web/`; later runs need no network. The same
sources give the same bytes.

## Run it

```
python -m http.server -d dist/web 8000
```

then open <http://localhost:8000/>. Opening `index.html` from disk does not
work: browsers only start workers and WebAssembly from a web server.

## Publish it

Copy the contents of `dist/web/` to any folder on any static web host. All
addresses are relative, so the folder can sit anywhere on the site. The host
needs to:

- serve over **HTTPS**, without which there is no offline copy and no clipboard
  button (`localhost` is exempt);
- send `.js` and `.mjs` files with a JavaScript content type, as almost every
  host does;
- preferably compress text files. `pyodide.asm.mjs` is 1.25 MB, or 0.26 MB
  compressed. The two biggest files are already compressed by the build;
- send `ETag` or `Last-Modified`, as almost every host does. Without either,
  storing the offline copy downloads every file a second time;
- send the scripts, styles and data files **unchanged**. A release is stored
  offline only when each one matches its hash, so a host that minifies them would
  leave **returning visitors on the last release they stored**, and new visitors
  without offline use: run the check under "Update it" after every upload.
  Unpacking the `.gz` files in transit is fine.

The two HTML pages travel inside `sw.js`: the host's copies serve only a first
visit, and whatever it adds to them or however it cuts them short is not stored.
Stored pages are therefore served without the host's headers; the policy written
inside the page still applies. If the stored files are ever lost (cleared data,
another app on the same site emptying every store), everything comes from the
network again and the next visit refills them.

Nothing was published or deployed while making this.

## Update it

1. Change the library or `web/`, run the tests (below), build, and upload the
   whole folder over the old one.
2. A visitor gets the new version on the visit after next: the first visit
   fetches it in the background, and it takes over once every tab of the page
   is closed (WebKit sometimes does so sooner; a reload settles it). While an
   upload is only half done, visitors keep the last release.
3. After uploading, check what the host really serves:
   `python tools/check_release.py https://your.host/folder/`. It reads only, and
   lists every file that would stop the release being stored. A page the host has
   added to is noted, not counted.
4. To move to a new Pyodide, change `PYODIDE_VERSION` and its SHA-256 in
   `tools/build_web.py`, check the licence list, and run the tests. The
   python-sat wheel, if used, has to match Pyodide's Python.

## Test it

```
python -m pytest                        # library, and the page's text reader
python tools/build_web.py
cd tests/web
npm install                             # Playwright, for development only
python cli_answers.py                   # what the command line answers
npx playwright test
```

Firefox and WebKit need `npx playwright install firefox webkit`, or run the
whole suite in Microsoft's image, which has all three:

```
docker run --rm --network none --ipc=host -v "$PWD/../..":/work -w /work/tests/web \
  mcr.microsoft.com/playwright:v1.63.0-noble npx playwright test
```

## Sound and movement

| when | what happens |
|---|---|
| an answer arrives | it is drawn one path, or one whole piece, at a time, each ending in a snap and a click; at most 4 seconds, and **Show all** skips to the end |
| there is proven to be no answer | the grid shakes once, without sound |
| a letter, wall, hole or size changes | a light tick; completing a pair snaps and clicks |
| a ready-made piece is added, or a drawn one is finished | it snaps in with a click |
| the puzzle is ready to try | **Solve** fills with colour and glows, "Ready to try" appears, and two notes rise |

"Ready to try" means the letters are all in pairs, or the pieces have as many
squares as the board has open. It does not mean there is an answer.

The **Sound** box turns all sound off until the page is closed; nothing is
stored. With "reduce motion" set on the device, the answer appears at once,
nothing moves, and a puzzle with no answer outlines the grid for a second.

The sounds are made by the browser, so there are no audio files. The code is
`web/juice.js`. A new puzzle type gives `web/app.js` two things:
`answerSteps` (which squares each step fills and which snap) and `puzzleReady`.

## The solver it uses

By default the page uses `puzzlesolvers/cdcl.py`, a small SAT solver in pure
Python. `python tools/build_web.py --engine python-sat` ships python-sat's much
faster one instead, but the decision is to publish with the built-in one.
**Read [BLOCKING_QUESTIONS_PUSH.md](../BLOCKING_QUESTIONS_PUSH.md) before
publishing the python-sat build**: it contains Lingeling, whose licence does not
allow this use.

The page gives the same answers as
`python -m puzzlesolvers numberlink --backend builtin --difficulty -g ...` (and
`tiling ... --backend builtin --difficulty`): the same verdict, the same
solution and the same score. Two other numbers on the command line are **not**
the page's score: `-v` prints the older search rating on small grids, and
`--difficulty` without `--backend builtin` counts with python-sat when it is
installed, which differs somewhat. On generated Numberlink puzzles the two
solvers ordered puzzles much alike (rank correlation 0.89 to 0.99 by size; the
same difficulty word for 27 of 30 at 12x12).

## How large a puzzle it can take

Measured with `node tests/web/measure.mjs limits` in Chromium 159 on a 4-core
cloud machine, built-in solver, giving up after 60 s. Times are median / worst.

| puzzle | solve | then difficulty rating |
|---|---|---|
| Numberlink 8x8 (10 generated) | 0.1 / 0.1 s | 0.2 / 0.2 s |
| Numberlink 10x10 (10) | 0.1 / 0.2 s | 0.8 / 0.8 s |
| Numberlink 12x12 (10) | 0.2 / 0.8 s | 2.3 / 5.8 s |
| Numberlink 14x14 (10) | 1.8 / 3.9 s | 15 / 43 s |
| Numberlink 16x16 (10) | 9.4 / 14.5 s | over 60 s |
| Numberlink 18x18 (5) | 7.9 / 21 s | over 60 s |
| **Numberlink 20x20 (5)** | **3 of 5 over 60 s** | over 60 s |
| 8x8, two paths that must cross, walled in (1) | 7.9 s | no answer |
| **10x10 and 12x12 of that kind** | **over 60 s** | no answer |
| Tiling 8x8, 10x10 tetrominoes (5 each) | 0.1 / 0.1 s | up to 29 s |
| Tiling 14x14 (5) | 0.1 / 0.2 s | over 60 s |
| Tiling 18x18 (3) | 0.1 / 1.8 s | not timed |
| Tiling 24x24 (3) | 0.8 / 4.9 s | not timed |
| Tiling 30x30 (3) | 0.8 / 0.8 s | not timed |

So, on this machine:

- **A Numberlink puzzle with an answer is comfortable up to 18x18** and usually
  too much at 20x20. A phone will be several times slower; none was measured.
- **A puzzle with no answer is the hard case**, even when small. Where a check
  that needs no search proves it (a checkerboard count, or two pairs whose ends
  take turns around the edge of the grid) the page says so at once; otherwise
  10x10 can already take many minutes. After 10 seconds the page says why it may
  be long. The two crossing paths timed above are walled in, away from the edge,
  so that the check does not see them.
- **Tiling depends on the pieces more than the size.** Generated boards solve in
  seconds up to the page's largest. A board with no tiling can take far longer;
  that was not measured.

**Star Battle.** Examples solve in under 0.1 s. "Make one for me" took, over
ten tries each: 8x8 one star, median 0.1 s and worst 0.3 s; 12x12 one star, 1.3
and 4.7 s; 10x10 two stars, 0.5 and 4.1 s. The page warns above 196 squares
(14x14).

The page accepts grids up to 30x30 and warns above 324 open squares (18x18) for
Numberlink, or 576 (24x24) for tiling. It works the difficulty out by itself up
to 144 open squares (Numberlink), 100 (Star Battle) or 48 (tiling), and on
request above that.
Cancel always works, because it ends the worker and starts a new one.

**On a slow processor.** Chromium capped to a quarter of one core of the same
machine (a stand-in for a modest phone; not a measurement of one): the page is
ready in 19 s; Numberlink with an answer solves within 1.4 s up to 12x12 and in
4 to 9 s at 14x14 (three puzzles each); the difficulty, rating included, takes up
to 10 s at 12x12 and about 70 s at 14x14, where it is only worked out on
request. "Make one for me", five tries each: 8x8 one star, median 0.7 s; 12x12
one star, median 9 s and worst 20 s; 10x10 two stars, 1.6 and 6 s. The limits
above were left as they are.

## Download size and first load

Measured with `node tests/web/measure.mjs load` in Chromium 159 on a 4-core
cloud machine, from a local server that compresses text files as an ordinary
host does.

| | |
|---|---|
| files in `dist/web/` | 27, 6.16 MB |
| downloaded by a first visit, offline copy included | **4.86 MB** |
| of which Pyodide's WebAssembly | 3.53 MB |
| of which Python's library | 0.89 MB |
| downloaded by a return visit | nothing but a check for a new version |

| connection (throttled by the server) | ready to solve, first visit | return visit |
|---|---|---|
| none (local) | 1.9 s | 1.8 s |
| 20 Mbit/s, 40 ms | 4.0 s | 1.8 s |
| 5 Mbit/s, 100 ms | 10.2 s | 1.8 s |

The page itself appears at once and can be drawn on while the solver loads.
Most of the 2 s is Python starting up, so a slower processor will take longer.

What was done to make it small: the unused parts of Python's library are left
out and the rest is gzipped as a whole (2.5 MB as Pyodide ships it, 0.89 MB
here), the WebAssembly is pre-compressed, and python-sat is not shipped. What is
left is almost all Pyodide itself. A solver rewritten in JavaScript would be far
smaller, but would be a second solver to maintain.

## Ready for visitors

Test names are in `tests/web/page.spec.mjs` unless another file is named. The
last full runs, on 2026-12-24: 252 Python tests passed; 346 browser tests passed,
6 were skipped by design and 1 failed from a race in the test itself (fixed, then
passed 20 times), across Chromium, Firefox, WebKit, an iPhone 13 profile and a
Pixel 7 profile.

**Drawing and sharing**

- [x] Pick Numberlink, tiling or Star Battle, set the size, draw by click or
  touch: letters and walls; board, holes, pieces and counts; regions and stars
  (`stars.spec.mjs`). *"draw a Numberlink puzzle and
  solve it", "walls can be painted by dragging", "draw a tiling and solve it".*
- [x] Paste and copy the library's grid text, under **Advanced**. *"says what is wrong with an
  invalid puzzle or a bad paste", "a link carries the puzzle";
  `tests/test_web_grid.py` checks that the page reads grid text exactly as
  Python does on 1,500 random texts.*
- [x] Load an example. *`tests/test_web_grid.py` solves every example and
  checks it has as many answers as its name says.*
- [x] Share by link. *"a link carries the puzzle".*

**Solving**

- [x] Runs in the browser, in a web worker, on the same Python library through
  Pyodide 314.0.8, served from the page's own folder.
- [x] Shows the solution on the grid, whether it is the only one, and a
  difficulty rating (above 144 open squares, 100 for Star Battle or 48 for
  tiling, by a button).
  *"says when there is more than one solution", "a large puzzle is rated only
  when asked".*
- [x] Cancel always works, also with Escape. *"Cancel stops a long solve, and
  the page still works", "Cancel during the rating keeps the answer".*
- [x] Says plainly when there is no solution, the puzzle is not valid, or it is
  likely to be too large. *"says when there is no solution, and why if it can",
  "says what is wrong with...", "warns about a puzzle likely to be too large".*
- [x] The limit is measured: see above.

**Sound and movement** (test names in `juice.spec.mjs`)

- [x] Connecting snaps and clicks. *"a Numberlink answer arrives one path at a
  time, with a click for each", "placing letters ticks, and completing a pair
  clicks".*
- [x] Answers arrive one connection at a time, within 4 seconds. *The same,
  "a tiling answer places one whole piece at a time, in letter order", "a big
  puzzle replays within 4 seconds, with clicks spaced out", "clicks that would
  crowd each other are skipped", "Show all ends on the same grid, and then it is
  quiet", "editing or solving again stops a replay at once", "the grid and Show
  all are brought within reach".*
- [x] A puzzle with no answer shakes, and nothing else does. *"the grid shakes
  once, silently, only when there is no solution".*
- [x] Setting up: letters, walls, holes, sizes and pieces. *"placing letters
  ticks...", "a change of size ticks once and the new squares grow", "pieces
  snap in: a ready shape at once, a drawn one when finished", "a drag ticks at
  spaced moments, and the light waits for it to end".*
- [x] Ready to try: light, words and notes. *"tiling is ready when the pieces
  match the open squares", "Numberlink is ready when every letter has its
  partner", "a loaded puzzle lights Solve without a sound", "taking things away
  is quiet, even when what is left is ready", "the light stays on while a
  cancelled solver starts again", "nothing moves about when a puzzle becomes
  ready or is replayed".*
- [x] Sound off, and reduced motion. *"with Sound off nothing plays, and the
  choice is not kept", "with reduced motion nothing moves".*

The tests count the sounds and animations the page starts. **Nobody has listened
to or watched them**: whether they feel right is for a person to judge.

**Tests**

- [x] Playwright: draw, solve, cancel, no solution, more than one, a bad paste,
  a phone-width screen.
- [x] Browser and command line agree on 158 puzzles: the verdict, the solution
  and the score the command line prints with `--backend builtin --difficulty`.
  *`agreement.spec.mjs`, `cli_answers.py`.*
- [x] Screenshots at phone and desktop width: [`screenshots/`](screenshots).

**Ready for visitors**

- [x] Every file comes from the page's own folder by relative links. A content
  security policy stops the page itself from loading anything else. A policy in
  the page does not cover the solver's worker: nothing in it asks for anything
  else, but to have the browser enforce that, send the same policy as a
  `Content-Security-Policy` header from the host. The one link to another site is
  to the repository on GitHub, under **Advanced**: nothing is requested unless a
  visitor follows it. *"nothing leaves the page's own folder, and nothing is
  kept about the visitor".*
- [x] No cookies, accounts, analytics or data sent anywhere. The only thing kept
  is the browser's offline copy of the page's own files. A shared link holds the
  puzzle after `#`, which browsers do not send to servers. *Same test.*
- [x] Keyboard: the whole page, including drawing. *"the keyboard alone can draw
  and solve".*
- [ ] Screen reader: squares, controls and results are labelled and announced
  (*"controls have names, and the layout fits the screen"*), but **no screen
  reader was actually run**.
- [x] Chrome, Firefox and Safari's engine: the Chromium, Firefox and WebKit
  runs.
- [x] A phone, as far as emulation goes: **no real phone was used**, and no
  real finger swiped a large grid. *"a grid too big for the screen can be
  swiped" checks the setting that allows it.*
- [x] Works offline after the first load. *"works without a server after the
  first load".*
- [x] A new release reaches returning visitors, and a second copy of the page
  on the same site leaves the first one's offline files alone. A half-uploaded
  release is not stored. *`update.spec.mjs`.*
- [x] Download size and first-load time measured, above.
- [x] Licence texts for everything shipped, under
  [`web/licences/`](../web/licences), linked from the foot of the page: CPython
  and what it bundles (HACL*, bzip2, xz, SQLite, zstd), Emscripten, Pyodide
  and the two small packages inside it, and this repository's GPL-3.0.

**Build and documents**

- [x] One command: `python tools/build_web.py`.
- [x] Nothing published, GitHub Pages not turned on.

Browsers need module workers, `DecompressionStream` and WebAssembly exception
handling: worked out from those features, Chrome 95, Firefox 114 and Safari
16.4 or later. Only the current versions were tested.

## Not checked

- No real phone, and not real Safari, Firefox for Android or Chrome on iOS.
  "Phone" above means Playwright's iPhone 13 and Pixel 7 profiles, and
  "Safari's engine" means Playwright's WebKit.
- No real screen reader (NVDA, JAWS, VoiceOver, TalkBack). The tests check
  names, roles and keyboard use, which is not the same as hearing it.
- The sounds on real speakers. A phone's silent switch or a browser's mute
  setting may silence them.
- The effects on a real phone or a Mac.
- No real web host, slow processor or metered connection. Load times come from
  this machine with a throttled local server.
- No automated accessibility scanner: that would have been a new dependency.
