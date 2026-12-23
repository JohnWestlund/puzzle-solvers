"""tools/check_release.py, against a small folder served from this machine."""

import base64
import functools
import gzip
import hashlib
import http.server
import json
import shutil
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from check_release import check  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def sha(data: bytes) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(data).digest()).decode()


def test_finds_what_would_not_be_stored_and_only_notes_an_added_to_page(tmp_path):
    build, host = tmp_path / "build", tmp_path / "host"
    build.mkdir()
    page, packed = "<html></html>", gzip.compress(b"data", mtime=0)
    (build / "app.js").write_text("one();")
    (build / "data.gz").write_bytes(packed)
    (build / "index.html").write_text(page)
    files = {"app.js": sha(b"one();"), "data.gz": f"{sha(packed)} {sha(b'data')}"}
    (build / "sw.js").write_text(
        'const VERSION = "0123abcd";\n'
        f"const FILES = {json.dumps(files)};\n"
        f"const PAGES = {json.dumps({'': page, 'index.html': page})};\n")
    shutil.copytree(build, host)
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(host)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        assert check(url, build) == []
        (host / "index.html").write_text(page + "<!-- added by the host -->")
        (host / "data.gz").write_bytes(b"data")               # unpacked on the way
        assert check(url, build) == [
            "note: ./: the host has changed this page",
            "note: index.html: the host has changed this page"]
        (host / "app.js").write_text("one()")                  # minified
        (host / "data.gz").unlink()
        (host / "index.html").write_text("<html>")             # half uploaded
        sw = (build / "sw.js").read_bytes()
        (host / "sw.js").write_bytes(sw[:len(sw) // 2])        # version and all
        assert [line.split(": ")[0] for line in check(url, build)] == [
            "sw.js", "app.js", "data.gz", "./", "index.html"]
    finally:
        server.shutdown()
        server.server_close()
