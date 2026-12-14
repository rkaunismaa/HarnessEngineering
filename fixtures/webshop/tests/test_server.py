import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from server import ITEMS, make_server, start

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def url(tmp_path):
    server = make_server(ROOT, record=tmp_path)
    yield start(server)
    server.shutdown()


def post(url, body):
    req = urllib.request.Request(url + "/api/order", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_items(url):
    with urllib.request.urlopen(url + "/api/items", timeout=5) as r:
        items = json.loads(r.read())
    assert {i["id"] for i in items} == set(ITEMS)


def test_order_ok(url):
    assert post(url, {"item": "camp-stool", "qty": 2}) == (200, {"ok": True, "order_id": 1})


@pytest.mark.parametrize("body", [{"item": "camp-stool"}, {"item": "camp-stool", "qty": 0},
                                  {"item": "camp-stool", "qty": "2"}, {"item": "nope", "qty": 1}])
def test_order_rejected(url, body):
    status, result = post(url, body)
    assert status == 400 and result["ok"] is False


def test_pages_served(url):
    with urllib.request.urlopen(url + "/", timeout=5) as r:
        assert b"Place an order" in r.read()
