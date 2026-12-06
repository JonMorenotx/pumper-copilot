import json

import pytest

from pumper_copilot import grok
from pumper_copilot.cli import main

FAKE_KEY = "xai-test-not-a-real-key-123"

GROK_JSON = {"days": [{
    "date": "2026-12-01", "lease": "Example Lease A",
    "tanks": [{"tank": "T1", "kind": "oil", "feet": 12, "inches": 3},
              {"tank": "WT", "kind": "water", "feet": 4, "inches": 0}],
    "pressures": [{"well": None, "kind": "casing", "psi": 120}],
    "wells_down": [{"well": "3", "note": "down"}],
    "run_tickets": [{"tank": "T2", "kind": "oil", "ticket": "40117", "barrels": 110}],
    "issues": [{"well": None, "note": "pump jack belt"}],
}]}


class FakeResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def ok_body(obj):
    return {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(obj)}]}]}


def test_parse_with_grok_maps_schema_to_rows(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", FAKE_KEY)
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, payload=json, headers=headers)
        return FakeResp(200, ok_body(GROK_JSON))

    monkeypatch.setattr(grok.requests, "post", fake_post)
    rows = grok.parse_with_grok("T1 12ft 3in ...", year=2026)
    assert sent["url"].endswith("/responses")
    assert sent["payload"]["text"]["format"]["type"] == "json_schema"
    assert sent["headers"]["Authorization"] == f"Bearer {FAKE_KEY}"
    assert [r.record for r in rows] == ["tank", "tank", "pressure", "well_down", "run_ticket", "issue"]
    assert (rows[0].feet, rows[0].inches) == ("12", "3")
    assert rows[4].value == "110" and rows[4].ticket == "40117"


def test_api_error_never_echoes_key(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(grok.requests, "post",
                        lambda *a, **k: FakeResp(401, {"error": f"bad key {FAKE_KEY}"}))
    with pytest.raises(grok.GrokError) as exc:
        grok.parse_with_grok("T1 1-1")
    assert FAKE_KEY not in str(exc.value)


def test_auto_engine_falls_back_and_hides_key(monkeypatch, examples, capsys):
    monkeypatch.setenv("XAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(grok.requests, "post",
                        lambda *a, **k: FakeResp(500, {"error": f"boom {FAKE_KEY}"}))
    assert main(["parse", str(examples / "daily_notes.txt"), "--year", "2026"]) == 0
    out = capsys.readouterr()
    assert "falling back" in out.err
    assert FAKE_KEY not in out.err + out.out
    assert "Example Lease A" in out.out
