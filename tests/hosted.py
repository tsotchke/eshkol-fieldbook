"""Exercise the self-contained Eshkol page beneath a site prefix or on live Pages."""
import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import threading
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from browser import exercise


@contextmanager
def serve(document, path):
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(document)))
            self.end_headers()
            self.wfile.write(document)

    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{path}"
        finally:
            server.shutdown()
            thread.join()


def check(browser, url, document, out):
    for width in (1280, 390):
        exercise(browser, url, out, f"hosted{width}", width, False, document=document)
    for suffix in ("-project.fieldbook.json", "-project-result.json", "-updated.fieldbook.json",
                   "-compare.esk", "-pass.esk", "-review.esk"):
        assert (out/("hosted1280"+suffix)).read_bytes() == (out/("hosted390"+suffix)).read_bytes()
    print("PASS", url, "source and export parity", hashlib.sha256(document).hexdigest())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("build", type=Path)
    parser.add_argument("--url", help="Run against an already published HTTPS copy.")
    parser.add_argument("--prefix", default="/eshkol-fieldbook/")
    args = parser.parse_args()
    if args.url and urlparse(args.url).scheme != "https":
        parser.error("The published URL must use HTTPS")
    if not args.prefix.startswith("/") or not args.prefix.endswith("/"):
        parser.error("The site path must start and end with a slash")
    doc = (args.build/"Fieldbook.html").read_bytes()
    out = args.build/("live-tests" if args.url else "hosted-tests")
    out.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=None if os.environ.get("FIELDBOOK_CHROMIUM") else "chrome",
            headless=True, timeout=180000, args=["--disable-background-networking"])
        try:
            if args.url:
                check(browser, args.url, doc, out)
            else:
                with serve(doc, args.prefix) as url:
                    check(browser, url, doc, out)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
