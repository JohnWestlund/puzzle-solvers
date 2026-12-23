"""tools/check_release.py, against a small folder served from this machine."""

import functools
import gzip
import http.server
import shutil
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from check_release import check  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def test_finds_what_differs_and_lets_a_page_be_added_to(tmp_path):
    build, host = tmp_path / "build", tmp_path / "host"
    build.mkdir()
    (build / "sw.js").write_text('const VERSION = "0123abcd";')
    (build / "index.html").write_text('<meta name="release" content="0123abcd">')
    (build / "app.js").write_text("one();")
    (build / "data.gz").write_bytes(gzip.compress(b"data", mtime=0))
    shutil.copytree(build, host)
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(host)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        assert check(url, build) == []
        (host / "index.html").write_text(
            (build / "index.html").read_text() + "<!-- added by the host -->")
        (host / "data.gz").write_bytes(b"data")               # unpacked on the way
        assert check(url, build) == []
        (host / "app.js").write_text("one()")                  # minified
        (host / "index.html").write_text('<meta name="release" content="9999">')
        (host / "data.gz").unlink()
        assert [line.split(":")[0] for line in check(url, build)] == [
            "app.js", "data.gz", "index.html"]
    finally:
        server.shutdown()
        server.server_close()
