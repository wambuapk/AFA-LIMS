"""Build the standalone tour from public templates only. No database required."""

import base64
import os
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
os.environ["DJANGO_SETTINGS_MODULE"] = "edition.settings"
os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(48))
import django

django.setup()
from django.template.loader import render_to_string

from edition.views import preview_data


def asset(name):
    mime = {
        ".woff2": "font/woff2",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
    }[Path(name).suffix]
    return (
        f"data:{mime};base64,"
        + base64.b64encode((ROOT / "static" / name).read_bytes()).decode()
    )


def build(role_demo=False):
    html = render_to_string(
        "overview.html", {**preview_data(True), "role_demo": role_demo}
    )
    css = re.sub(
        r"url\(([\w.-]+)\)",
        lambda m: "url(" + asset(m[1]) + ")",
        (ROOT / "static/studio.css").read_text(),
    )
    html = html.replace(
        '<link rel="stylesheet" href="/static/studio.css">',
        "<style>" + css + "</style>",
    )
    html = html.replace(
        '<script src="/static/theme.js"></script>',
        "<script>\n" + (ROOT / "static/theme.js").read_text() + "\n</script>",
    )
    for script in ("studio", "explore"):
        html = html.replace(
            f'<script src="/static/{script}.js" defer></script>',
            "<script>\n" + (ROOT / f"static/{script}.js").read_text() + "\n</script>",
        )
    html = html.replace("/static/tubes.svg", asset("tubes.svg"))
    assert "/static/" not in html
    return (
        html
        + "\n<!--"
        + (ROOT / "static/LICENCES.txt").read_text().replace("--", "- -")
        + "-->\n"
    )


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(build())
