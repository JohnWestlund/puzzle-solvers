#!/usr/bin/env python3
"""Build the web page into dist/web/: ``python tools/build_web.py``.

Needs only the standard library. The first run downloads Pyodide (pinned by
version and SHA-256) into .cache/web/; later runs work offline. The result is
a folder of static files that any web server can serve from any path, and the
same sources give the same bytes.

``--engine python-sat`` adds the python-sat wheel, a much faster solver. Read
docs/WEB.md first: it contains Lingeling, whose licence does not permit this.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "web"

PYODIDE_VERSION = "314.0.8"
PYODIDE = (f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE_VERSION}.tgz",
           "9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb")
PYSAT = ("https://files.pythonhosted.org/packages/46/3b/ef947338e247a8559e45af8a6953af3584a4f98"
         "d7f28aa058d3c9a288c7f/python_sat-1.9.dev27-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
         "839eb452b1793d37fa70292297cfec7b8783d04e1bc5ccf06428e4a83b98a0cb")

PAGE = ("index.html", "style.css", "app.js", "grid.js", "examples.js", "juice.js", "worker.js", "icon.svg")
RUNTIME = ("pyodide.mjs", "pyodide.asm.mjs")

# Parts of Python's library the page never imports. Leaving them out makes the
# download smaller; tests/web/ runs the page in three browser engines without them.
UNUSED = (
    "_pyrepl/", "curses/", "dbm/", "email/mime/", "idlelib/", "multiprocessing/",
    "pydoc_data/", "tkinter/", "turtledemo/", "unittest/", "venv/", "wsgiref/", "xml/",
    "xmlrpc/", "doctest.py", "ftplib.py", "imaplib.py", "mailbox.py", "optparse.py",
    "pdb.py", "pickletools.py", "poplib.py", "pydoc.py", "smtplib.py", "tarfile.py",
    "turtle.py", "webbrowser.py",
    # text encodings for East Asian and old code pages; the page only uses UTF-8
    "encodings/big5", "encodings/cp0", "encodings/cp1", "encodings/cp2", "encodings/cp5",
    "encodings/cp6", "encodings/cp7", "encodings/cp8", "encodings/cp9", "encodings/euc_",
    "encodings/gb", "encodings/iso", "encodings/koi8", "encodings/mac_", "encodings/shift_",
)
# Left out as well when the page ships no wheel: nothing in the page imports
# these, but Pyodide's wheel loader needs some of them.
UNUSED_WITHOUT_WHEELS = (
    "_aix_support.py", "_android_support.py", "_apple_support.py", "_ios_support.py",
    "_markupbase.py", "_osx_support.py", "_pydatetime.py", "_pyio.py", "argparse.py",
    "asyncio/proactor_events.py", "asyncio/windows_events.py", "bdb.py", "cProfile.py",
    "calendar.py", "cmd.py", "code.py", "compileall.py", "concurrent/futures/process.py",
    "configparser.py", "csv.py", "ctypes/", "difflib.py", "email/", "filecmp.py",
    "fileinput.py", "fractions.py", "getpass.py", "gettext.py", "html/", "http/",
    "ipaddress.py", "logging/config.py", "logging/handlers.py", "mimetypes.py",
    "modulefinder.py", "netrc.py", "pickle.py", "platform.py", "plistlib.py", "pprint.py",
    "profile.py", "pstats.py", "py_compile.py", "pyclbr.py", "pyodide/console.py",
    "runpy.py", "sched.py", "secrets.py", "shelve.py", "shlex.py", "socketserver.py",
    "sqlite3/", "statistics.py", "stringprep.py", "symtable.py", "tabnanny.py", "timeit.py",
    "tomllib/", "trace.py", "tracemalloc.py", "urllib/", "uuid.py", "wave.py", "zipapp.py",
    "zoneinfo/",
)

LICENCES = (
    ("gpl-3.0.txt", "This page and the puzzle solver (puzzlesolvers), GNU GPL version 3. "
                    "The files you downloaded are its source."),
    ("pyodide.txt", "Pyodide and hiwire, Mozilla Public License 2.0."),
    ("error-stack-parser.txt", "error-stack-parser and stackframe, inside Pyodide, MIT."),
    ("cpython.txt", "CPython 3.14 and the software inside it (expat, libffi, zlib, libmpdec, "
                    "mimalloc and others)."),
    ("hacl.txt", "HACL*, MIT."),
    ("bzip2.txt", "bzip2."),
    ("xz.txt", "liblzma (XZ Utils)."),
    ("sqlite.txt", "SQLite, public domain."),
    ("zstd.txt", "Zstandard."),
    ("emscripten.txt", "Emscripten runtime, musl and LLVM's C++ libraries."),
)
PYSAT_LICENCE = ("python-sat.txt", "python-sat and the SAT solvers compiled into it, "
                                   "including Lingeling (research and evaluation use only).")


def fetch(url: str, sha256: str) -> bytes:
    """A pinned download, kept in .cache/web/."""
    path = CACHE / url.rsplit("/", 1)[1]
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
        return path.read_bytes()
    print(f"Downloading {url}")
    with urllib.request.urlopen(url, timeout=300) as response:
        data = response.read()
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        raise SystemExit(f"{url}\n  expected sha256 {sha256}\n  but got        {found}")
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def make_zip(files: list[tuple[str, bytes]], compress: bool = True) -> bytes:
    """A zip that depends only on the names and contents, in the order given."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data, compresslevel=9)
    return out.getvalue()


def library() -> bytes:
    sources = sorted((ROOT / "puzzlesolvers").glob("*.py"))
    return make_zip([(f"puzzlesolvers/{p.name}", p.read_bytes()) for p in sources])


def trimmed_stdlib(data: bytes, unused: tuple) -> bytes:
    """Python's library without the unused parts, stored uncompressed: gzip does
    better on the whole than zip does file by file."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return make_zip([(name, archive.read(name)) for name in archive.namelist()
                         if not name.startswith(unused)], compress=False)


def squeeze(data: bytes) -> bytes:
    packed = bytearray(gzip.compress(data, compresslevel=9, mtime=0))
    packed[9] = 255          # "made on": Pythons differ, and the bytes must not
    return bytes(packed)


def licence_index(entries) -> bytes:
    items = "\n".join(f'  <li><a href="{name}">{name}</a>: {about}</li>' for name, about in entries)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="theme-color" content="#1a2331">
<title>Licences</title>
<link rel="icon" href="../icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../style.css">
</head>
<body>
<header>
<h1>Licences</h1>
<p><a href="../index.html">Back to the puzzle solver</a></p>
</header>
<main class="doc">
<section>
<p>What this page is made of, with the licence text of each part.</p>
<ul>
{items}
</ul>
</section>
</main>
</body>
</html>
""".encode()


def integrity(name: str, data: bytes) -> str:
    """What the service worker will accept as this file. A ``.gz`` file may
    arrive unpacked, from a server that says it is only compressed in transit."""
    forms = [data] + ([gzip.decompress(data)] if name.endswith(".gz") else [])
    return " ".join("sha256-" + base64.b64encode(hashlib.sha256(form).digest()).decode()
                    for form in forms)


def files_for(engine: str) -> dict[str, bytes]:
    """Every file of the built page, by its path inside the folder."""
    web = ROOT / "web"
    out = {name: (web / name).read_bytes() for name in PAGE}
    out["py/puzzlesolvers.zip"] = library()

    with tarfile.open(fileobj=io.BytesIO(fetch(*PYODIDE)), mode="r:gz") as package:
        def member(name: str) -> bytes:
            return package.extractfile(f"package/{name}").read()

        for name in RUNTIME:
            out[f"vendor/pyodide/{name}"] = member(name)
        out["vendor/pyodide/python_stdlib.zip.gz"] = squeeze(
            trimmed_stdlib(member("python_stdlib.zip"),
                           UNUSED if engine == "python-sat" else UNUSED + UNUSED_WITHOUT_WHEELS))
        out["vendor/pyodide/pyodide.asm.wasm.gz"] = squeeze(member("pyodide.asm.wasm"))
        lock = json.loads(member("pyodide-lock.json"))
    lock["packages"] = {}                       # the page installs nothing by name
    out["vendor/pyodide/pyodide-lock.json"] = json.dumps(lock, separators=(",", ":")).encode()

    wheels, licences = [], list(LICENCES)
    if engine == "python-sat":
        wheel = "vendor/" + PYSAT[0].rsplit("/", 1)[1]
        out[wheel] = fetch(*PYSAT)
        wheels.append(wheel)
        licences.append(PYSAT_LICENCE)
    out["config.json"] = json.dumps({"engine": engine, "wheels": wheels,
                                     "pyodide": PYODIDE_VERSION}).encode()

    for name, _ in licences:
        source = ROOT / "LICENSE" if name == "gpl-3.0.txt" else web / "licences" / name
        out[f"licences/{name}"] = source.read_bytes()
    out["licences/index.html"] = licence_index(licences)

    # The service worker: a new version whenever any file changes.
    digest = hashlib.sha256()
    for name in sorted(out):
        digest.update(f"{name}\0{len(out[name])}\0".encode() + out[name])
    worker = (web / "sw.js").read_text(encoding="utf-8")
    digest.update(worker.encode())
    version = digest.hexdigest()[:16]
    # The pages go inside the worker, which never fetches them: what a visitor is
    # shown offline cannot be a half-uploaded or altered copy.
    pages = {name: out[name].decode() for name in out if name.endswith(".html")}
    listed = {name: integrity(name, out[name]) for name in sorted(out) if name not in pages}
    pages[""] = pages["index.html"]                 # the folder's own address
    pages["licences/"] = pages["licences/index.html"]
    out["sw.js"] = (worker.replace('"__VERSION__"', json.dumps(version))
                    .replace("__FILES__", json.dumps(listed, indent=1))
                    .replace("__PAGES__", json.dumps(pages))).encode()
    return out


def build(folder: Path, engine: str = "builtin") -> dict[str, bytes]:
    """Write a clean copy of the page to ``folder``."""
    files = files_for(engine)
    if folder.exists() and any(folder.iterdir()):
        if not (folder / "config.json").is_file() or not (folder / "sw.js").is_file():
            raise SystemExit(f"{folder} is not empty and is not an earlier build; "
                             "remove it yourself or choose another folder")
        shutil.rmtree(folder)
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--engine", choices=("builtin", "python-sat"), default="builtin",
                    help="the SAT solver the page uses (default: builtin)")
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "web")
    args = ap.parse_args(argv)
    files = build(args.out, args.engine)
    total = sum(map(len, files.values()))
    print(f"Built {args.out}: {len(files)} files, {total / 1e6:.1f} MB")
    if args.engine == "python-sat":
        print("warning: this build ships Lingeling, whose licence allows research and "
              "evaluation use only. See docs/WEB.md before putting it online.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
