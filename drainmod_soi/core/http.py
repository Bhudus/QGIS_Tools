"""Tiny HTTP helper.  Uses urllib by default; the QGIS plugin replaces
`post_json` and `get_bytes` with QgsBlockingNetworkRequest versions so that
QGIS proxy and SSL settings are respected."""
import json
import urllib.request

TIMEOUT = 60


def _urllib_post_json(url, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json",
                                 "User-Agent": "drainmod-soi-builder"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read().decode("utf-8")
    return json.loads(body) if body.strip() else {}


def _urllib_get_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": "drainmod-soi-builder"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


post_json = _urllib_post_json
get_bytes = _urllib_get_bytes


def get_json(url):
    body = get_bytes(url).decode("utf-8", "replace")
    return json.loads(body) if body.strip() else {}


def set_post_json(func):
    global post_json
    post_json = func


def set_get_bytes(func):
    global get_bytes
    get_bytes = func
