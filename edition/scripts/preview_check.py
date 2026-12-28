"""Reproduce Cloud proxy routing against the local training server only."""

import os
import re
import socket
import sys
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from urllib.parse import urlencode

port = int(sys.argv[1])
preview = os.environ["LIMS_PREVIEW_HOST"]
origin = f"https://{preview}"
cookies = SimpleCookie()


def request(path, host, *, data=None, **headers):
    client = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        headers["Host"] = host
        if cookies:
            headers["Cookie"] = cookies.output(header="", sep=";").strip()
        if data:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        client.request("POST" if data else "GET", path, data, headers)
        response = client.getresponse()
        for cookie in response.headers.get_all("Set-Cookie", []):
            cookies.load(cookie)
        return response.status, response.headers.get("Location"), response.read()
    finally:
        client.close()


assert request("/demo/", "unrelated.invalid")[0] == 400
assert request("/demo/", preview)[0] == 200
assert request("/demo/", "relay.invalid", **{"X-Forwarded-Host": preview})[0] == 200
addresses = socket.gethostbyname_ex(socket.gethostname())[2]
for address in addresses:
    host = f"{address}:{port}"
    status, _, page = request("/demo/", host)
    assert status == 200 and b"Show demo credentials" in page


# Preserve the HTTPS browser origin through the internal HTTP hop.
def form(body):
    name, password = re.search(
        rb'data-address="(demo.director@afa.go.ke)" data-example="([^"]+)"', body
    ).groups()
    token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', body)[1]
    return urlencode(
        {"username": name, "password": password, "csrfmiddlewaretoken": token}
    )


data = form(page)
assert request("/demo/", host, data=data, Origin="https://unrelated.invalid")[0] == 403
assert request("/demo/", host, data=data, Origin=origin)[:2] == (302, "/demo/home/")
assert request("/demo/home/", host)[:2] == (302, "/demo/insights/")
status, _, page = request("/demo/insights/", host)
assert status == 200 and b"Management overview" in page
token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page)[1]
assert (
    request(
        "/demo/sign-out/",
        host,
        data=urlencode({"csrfmiddlewaretoken": token}),
        Origin=origin,
    )[0]
    == 302
)
print(
    "Preview host, container addresses, CSRF, director login, dashboard and logout passed"
)
