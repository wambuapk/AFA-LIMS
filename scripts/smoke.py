"""Read-only smoke and cache checks on isolated preview and staging listeners."""

from gzip import decompress
from http.client import HTTPConnection


def get(port, path, **headers):
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        assert "noindex" in response.getheader("X-Robots-Tag", ""), (port, path)
        return response.status, response.headers, response.read()
    finally:
        connection.close()


for port in (3000, 9030):
    assert get(port, "/robots.txt")[2] == b"User-agent: *\nDisallow: /\n"
    assert get(port, "/sitemap.xml")[0] == 404
    assert get(port, "/missing/")[0] == 404
    assert get(port, "/media/")[0] == 404
status, h, packed = get(3000, "/", **{"Accept-Encoding": "gzip"})
assert status == 200 and h["Content-Encoding"] == "gzip"
html = decompress(packed)
assert b"Laboratory overview" in html and b"Authenticator code" not in html
assert b'rel="icon"' in html and b"application/ld+json" not in html
assert get(3000, "/", **{"If-None-Match": h["ETag"]})[0] == 304
for route in (
    "/sign-in/",
    "/home/",
    "/work/",
    "/worksheets/0/evidence/",
    "/reports/",
    "/intake/register/",
):
    assert get(3000, route)[0] == 404
assert get(9030, "/health/ready/")[2] == b"ready\n"
assert b"Authenticator code" in get(9030, "/sign-in/")[2]
for route in (
    "/home/",
    "/work/",
    "/worksheets/0/evidence/",
    "/reports/",
    "/intake/register/",
    "/account/",
    "/quality/",
):
    status, headers, _ = get(9030, route)
    assert (
        status == 302
        and headers["Location"] == "/sign-in/"
        and "no-store" in headers["Cache-Control"]
    )
print("Readiness, authentication, preview isolation, robots and cache headers passed")
