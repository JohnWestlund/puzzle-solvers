#!/usr/bin/env python3
"""After an upload: does the published folder serve this release, whole?

    python tools/check_release.py https://example.org/puzzles/

Fetches every file of the page and compares it with what is in ``dist/web``, the
way the service worker will: a page has to name its release, and everything else
has to be byte for byte the same (a ``.gz`` file may arrive unpacked). Anything
listed as wrong keeps visitors from getting this release offline.
"""

from __future__ import annotations

import argparse
import gzip
import re
import sys
import urllib.request
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist" / "web"


def check(url: str, folder: Path = DIST) -> list[str]:
    """The files that are not this release's, each with what is wrong."""
    worker = (folder / "sw.js").read_text(encoding="utf-8")
    version = re.search(r'VERSION = "([0-9a-f]+)"', worker).group(1)
    wrong = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        name = path.relative_to(folder).as_posix()
        mine = path.read_bytes()
        request = urllib.request.Request(url.rstrip("/") + "/" + name,
                                         headers={"Cache-Control": "no-cache"})
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                theirs = reply.read()
                packed = reply.headers.get("Content-Encoding") == "gzip"
        except OSError as error:
            wrong.append(f"{name}: {error}")
            continue
        if packed:
            theirs = gzip.decompress(theirs)
        if name.endswith(".html"):
            if version.encode() not in theirs:
                wrong.append(f"{name}: a page of another release")
        elif theirs != mine and not (name.endswith(".gz") and theirs == gzip.decompress(mine)):
            wrong.append(f"{name}: differs from this build")
    return wrong


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url", help="the folder the page is served from")
    args = ap.parse_args(argv)
    if not (DIST / "sw.js").is_file():
        ap.error("build the page first: python tools/build_web.py")
    wrong = check(args.url)
    for line in wrong:
        print(line)
    print(f"{len(wrong)} file(s) wrong" if wrong else "every file is this release's")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
