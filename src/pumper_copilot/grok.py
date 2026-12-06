"""xAI Grok API engine.

Uses the Responses API (https://api.x.ai/v1/responses) with a JSON schema so
Grok returns a gauge sheet that always matches the expected structure.

The API key is read from the XAI_API_KEY environment variable. It is never
printed, logged, or written to any output file.
"""

from __future__ import annotations

import json
import os

import requests

from .sheet import Row, fmt_num

API_URL = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1").rstrip("/") + "/responses"
DEFAULT_MODEL = os.environ.get("PUMPER_COPILOT_MODEL", "grok-4.3")
TIMEOUT = 120


class GrokError(RuntimeError):
    pass


def have_key() -> bool:
    return bool(os.environ.get("XAI_API_KEY"))


def _nullable(t: str) -> dict:
    return {"type": [t, "null"]}


GAUGE_SCHEMA = {
    "type": "object",
    "properties": {
        "days": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                    "lease": {"type": "string"},
                    "tanks": {"type": "array", "items": {
                        "type": "object",
                        "properties": {
                            "tank": {"type": "string", "description": "T1, T2 ... for oil; WT, WT2 ... for water"},
                            "kind": {"type": "string", "enum": ["oil", "water"]},
                            "feet": {"type": "integer", "minimum": 0, "maximum": 60},
                            "inches": {"type": "number", "minimum": 0, "exclusiveMaximum": 12},
                        },
                        "required": ["tank", "kind", "feet", "inches"],
                    }},
                    "pressures": {"type": "array", "items": {
                        "type": "object",
                        "properties": {
                            "well": _nullable("string"),
                            "kind": {"type": "string", "enum": ["casing", "tubing"]},
                            "psi": {"type": "number", "minimum": 0},
                        },
                        "required": ["well", "kind", "psi"],
                    }},
                    "wells_down": {"type": "array", "items": {
                        "type": "object",
                        "properties": {"well": {"type": "string"}, "note": {"type": "string"}},
                        "required": ["well", "note"],
                    }},
                    "run_tickets": {"type": "array", "items": {
                        "type": "object",
                        "properties": {
                            "tank": _nullable("string"),
                            "kind": {"type": "string", "enum": ["oil", "water"]},
                            "ticket": _nullable("string"),
                            "barrels": _nullable("number"),
                        },
                        "required": ["tank", "kind", "ticket", "barrels"],
                    }},
                    "issues": {"type": "array", "items": {
                        "type": "object",
                        "properties": {"well": _nullable("string"), "note": {"type": "string"}},
                        "required": ["well", "note"],
                    }},
                },
                "required": ["date", "lease", "tanks", "pressures", "wells_down", "run_tickets", "issues"],
            },
        }
    },
    "required": ["days"],
}

PARSE_INSTRUCTIONS = """You convert an oilfield pumper's daily notes into a structured gauge sheet.
Rules:
- Only record what the notes say. Never invent readings, tickets, wells or dates.
- Tank gauges: split into whole feet and inches (inches may be fractional, e.g. "9-6 1/2" = 9 ft 6.5 in;
  "12ft 3in", "12' 3\\"", "12-3" all mean 12 ft 3 in). Oil tanks are T1, T2...; water tanks are WT, WT2...
- "csg"/"casing" and "tbg"/"tubing" are pressures in psi. Attach a well number only if the note gives one.
- "ran", "ticket", "tkt", "hauled", "sold" describe run tickets. Keep ticket numbers as written.
- A well reported down/off/dead/shut in goes in wells_down with the reason if given.
- Everything else (equipment problems, leaks, gates, fences, belts, a well back on) goes in issues,
  in the pumper's words, lightly cleaned up.
- Dates: use YYYY-MM-DD. If a date has no year use {year}. If the notes give no date use "{day}".
- If the notes give no lease name use "{lease}".
"""


def _post(payload: dict) -> dict:
    key = os.environ.get("XAI_API_KEY")
    if not key:
        raise GrokError("XAI_API_KEY is not set")
    try:
        resp = requests.post(API_URL, json=payload, timeout=TIMEOUT,
                             headers={"Authorization": f"Bearer {key}",
                                      "Content-Type": "application/json"})
    except requests.RequestException as exc:  # message never contains the key
        raise GrokError(f"request to xAI failed: {type(exc).__name__}") from None
    if resp.status_code != 200:
        detail = resp.text[:300].replace(key, "***")
        raise GrokError(f"xAI API returned HTTP {resp.status_code}: {detail}")
    return resp.json()


def _output_text(data: dict) -> str:
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    for item in data.get("output", []):
        if item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("type") == "output_text":
                    return c.get("text", "")
    raise GrokError("xAI response had no output text")


def days_to_rows(days: list[dict]) -> list[Row]:
    rows: list[Row] = []
    for d in days:
        base = dict(date=d.get("date", ""), lease=d.get("lease", ""))
        for t in d.get("tanks", []):
            ft, inch = int(t["feet"]), float(t["inches"])
            extra, inch = divmod(inch, 12)
            rows.append(Row(**base, record="tank", tank=t["tank"], kind=t["kind"],
                            feet=fmt_num(ft + extra), inches=fmt_num(round(inch, 4)), unit="ft-in"))
        for p in d.get("pressures", []):
            rows.append(Row(**base, record="pressure", well=p.get("well") or "", kind=p["kind"],
                            value=fmt_num(p["psi"]), unit="psi"))
        for w in d.get("wells_down", []):
            rows.append(Row(**base, record="well_down", well=w["well"], note=w.get("note", "")))
        for r in d.get("run_tickets", []):
            bbl = r.get("barrels")
            rows.append(Row(**base, record="run_ticket", tank=r.get("tank") or "", kind=r["kind"],
                            ticket=r.get("ticket") or "", value=fmt_num(bbl) if bbl is not None else "",
                            unit="bbl" if bbl is not None else ""))
        for i in d.get("issues", []):
            rows.append(Row(**base, record="issue", well=i.get("well") or "", note=i["note"]))
    return rows


def parse_with_grok(notes: str, lease: str = "", day: str = "", year: int = 0,
                    model: str | None = None) -> list[Row]:
    instructions = PARSE_INSTRUCTIONS.format(year=year, day=day or "unknown", lease=lease or "unknown")
    payload = {
        "model": model or DEFAULT_MODEL,
        "input": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": notes},
        ],
        "text": {"format": {"type": "json_schema", "name": "gauge_sheet",
                            "schema": GAUGE_SCHEMA, "strict": True}},
        "store": False,
    }
    text = _output_text(_post(payload))
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise GrokError("xAI response was not valid JSON") from None
    return days_to_rows(data.get("days", []))


SUMMARY_INSTRUCTIONS = """You write a short plain-English note for a small oil operator's office about a
lease reconciliation. Use ONLY the exceptions given. Do not add numbers, causes or facts that are not in
the data; where a cause is unknown, say what to check (for example "confirm whether a run ticket is
missing" or "check the SCADA level sensor"). Group by priority, highest first. Under 200 words.
Plain text with short bullet points, no tables."""


def summarize_with_grok(exceptions_csv: str, model: str | None = None) -> str:
    payload = {
        "model": model or DEFAULT_MODEL,
        "input": [
            {"role": "system", "content": SUMMARY_INSTRUCTIONS},
            {"role": "user", "content": exceptions_csv},
        ],
        "store": False,
    }
    return _output_text(_post(payload)).strip()
