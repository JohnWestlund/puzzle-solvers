#!/usr/bin/env python3
"""After an upload: will the published folder be stored as this release?

    python tools/check_release.py https://example.org/puzzles/

Asks for every file the service worker stores, the way a browser does, and
compares it with what is in ``dist/web``. A line without "note:" keeps visitors
from getting this release (or from running it). A "note:" line is a page the
host has changed: a first visit sees the host's copy, later ones the page's own.
It only reads. Brotli-compressed replies are not asked for, so not checked.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist" / "web"


class _Redirects(urllib.request.HTTPRedirectHandler):
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302   # before 3.11


def fetch(url: str, encoding: str) -> tuple[bytes, object, str]:
    """The body as a browser would see it, the reply's headers, and its address."""
    request = urllib.request.Request(url, headers={
        "Accept-Encoding": encoding, "Cache-Control": "no-cache",
        "User-Agent": "release-check"})
    with urllib.request.build_opener(_Redirects).open(request, timeout=60) as reply:
        body = reply.read()
        if reply.headers.get("Content-Encoding") in ("gzip", "x-gzip"):
            body = gzip.decompress(body)
        return body, reply.headers, reply.geturl()


def _table(worker: str, name: str) -> dict:
    start = worker.index(f"const {name} = ") + len(f"const {name} = ")
    return json.JSONDecoder().raw_decode(worker, start)[0]


def check(url: str, folder: Path = DIST) -> list[str]:
    """One line for everything that is not this release's."""
    worker = (folder / "sw.js").read_text(encoding="utf-8")
    base = url.rstrip("/") + "/"
    wrong: list[str] = []

    def ask(name: str, encoding: str) -> tuple[bytes, object, str] | None:
        try:
            return fetch(base + name, encoding)
        except Exception as error:          # whatever it is, a browser gets no file
            line = f"{name or './'}: {error}"
            if line not in wrong:
                wrong.append(line)
            return None

    reply = ask("sw.js", "gzip")           # browsers are strict about this one
    if reply:
        body, headers, address = reply
        if body != worker.encode():
            wrong.append("sw.js: differs from this build (another release, or cut short)")
        elif "javascript" not in headers.get("Content-Type", ""):
            wrong.append("sw.js: not sent as JavaScript")
        elif address != base + "sw.js":
            wrong.append("sw.js: redirected, which browsers refuse for this file")
    for name, hashes in _table(worker, "FILES").items():
        for encoding in ("gzip", "identity"):   # a host may keep a copy of each
            reply = ask(name, encoding)
            if not reply:
                break
            body, headers, _ = reply
            digest = "sha256-" + base64.b64encode(hashlib.sha256(body).digest()).decode()
            if digest not in hashes.split():
                wrong.append(f"{name}: differs from this build")
            elif headers.get("Vary") == "*":
                wrong.append(f"{name}: sent with 'Vary: *', which cannot be stored")
            elif (name.endswith((".js", ".mjs"))
                  and "javascript" not in headers.get("Content-Type", "")):
                wrong.append(f"{name}: not sent as JavaScript")
            else:
                continue
            break
    for name, page in _table(worker, "PAGES").items():
        reply = ask(name, "gzip")
        if reply and b"</html>" not in reply[0]:
            wrong.append(f"{name or './'}: the page is cut short")
        elif reply and reply[0] != page.encode():
            wrong.append(f"note: {name or './'}: the host has changed this page")
    return wrong


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url", help="the folder the page is served from")
    args = ap.parse_args(argv)
    if not (DIST / "sw.js").is_file():
        ap.error("build the page first: python tools/build_web.py")
    lines = check(args.url)
    for line in lines:
        print(line)
    wrong = sum(not line.startswith("note:") for line in lines)
    print(f"{wrong} thing(s) wrong" if wrong else "this release can be stored")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
