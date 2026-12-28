"""Serve only the self-contained tour behind the owner-only Cloud HTTP preview."""

import gzip
import hashlib
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
lock = Lock()
current = None
page = compressed = b""

WATCH = """
<script>
(() => {
  let dirty = false;
  let checking = false;
  const revision = "REVISION";
  document.addEventListener("input", () => { dirty = true; });
  async function check() {
    if (document.hidden || checking || document.querySelector("#newVersion")) return;
    checking = true;
    try {
      const res = await fetch("/revision", {cache:"no-store", redirect:"error"});
      if (!res.ok) return;
      const next = await res.text();
      if (!/^[a-f0-9]{32}$/.test(next) || next === revision) return;
      if (!dirty && !document.querySelector("dialog[open], input:focus, textarea:focus, select:focus")) {
        location.reload();
        return;
      }
      const button = document.createElement("button");
      button.id = "newVersion";
      button.className = "primary";
      button.style.cssText = "position:fixed;bottom:18px;right:16px;z-index:20;white-space:normal;max-width:90vw";
      button.textContent = "View update and clear preview entries";
      button.onclick = () => location.reload();
      document.body.append(button);
    } catch { /* Keep the current view while the Cloud computer reconnects. */ }
    finally { checking = false; }
  }
  document.addEventListener("visibilitychange", check);
  setInterval(check, 4000);
})();
</script>
"""


def snapshot(role_demo=False):
    global current, page, compressed
    with lock:
        files = [
            *ROOT.glob("*.py"),
            *ROOT.glob("scripts/*.py"),
            *ROOT.glob("templates/*.html"),
            ROOT.parent / "templates/notices.html",
            *ROOT.glob("static/*"),
        ]
        metadata = [
            (str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in sorted(files)
        ]
        version = hashlib.sha256(repr((metadata, role_demo)).encode()).hexdigest()[:32]
        if version != current:
            # A fresh renderer also picks up changed Python context and templates.
            html = subprocess.check_output(
                [
                    sys.executable,
                    "-c",
                    f"from build import build; print(build({role_demo!r}))",
                ],
                cwd=ROOT / "scripts",
                text=True,
                timeout=30,
            )
            html = html.replace("connect-src 'none'", "connect-src 'self'", 1)
            page = html.replace(
                "</body>", WATCH.replace("REVISION", version) + "</body>", 1
            ).encode()
            compressed = gzip.compress(page, compresslevel=6, mtime=0)
            current = version
        return current.encode(), page, compressed


class Tour(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    server_version = "LIMS"
    sys_version = ""
    timeout = 12

    def end_headers(self):
        self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive, nosnippet")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        heading = "Page unavailable" if code == 404 else "Preview unavailable"
        body = f"""<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{heading} · AFA LIMS</title><style>body{{font:1rem/1.6 system-ui;margin:10% auto;max-width:32rem;padding:1rem;color:#123d30}}a{{color:#096343}}</style></head>
        <body><main><b>AFA LIMS · {code}</b><h1>{heading}</h1><p>Check the address or try again in a moment.</p>
        <a href="/">Return to the laboratory overview</a></main></body></html>"""
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body.encode())

    def do_GET(self):
        route = urlsplit(self.path).path
        zipped = False
        tag = None
        if route == "/robots.txt":
            data, kind = b"User-agent: *\nDisallow: /\n", "text/plain"
        elif route in ("/", "/revision"):
            try:
                revision, document, packed = snapshot()
            except (OSError, subprocess.SubprocessError):
                self.send_error(503)
                return
            if route == "/revision":
                data, kind = revision, "text/plain"
            else:
                tag = 'W/"' + revision.decode() + '"'
                zipped = "gzip" in [
                    v.strip()
                    for v in self.headers.get("Accept-Encoding", "").split(",")
                ]
                data, kind = (packed if zipped else document), "text/html"
        else:
            self.send_error(404)
            return
        cached = bool(tag and self.headers.get("If-None-Match") == tag)
        self.send_response(304 if cached else 200)
        if tag:
            self.send_header("ETag", tag)
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Cache-Control", "private, no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        if not cached:
            if zipped:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command == "GET" and not cached:
            self.wfile.write(data)

    do_HEAD = do_GET


if __name__ == "__main__":
    snapshot()
    ThreadingHTTPServer(("0.0.0.0", 3000), Tour).serve_forever()
