# pumper-copilot

**Turn a pumper's messy daily notes into a clean gauge sheet, convert gauges to barrels, and catch the problems the office usually finds weeks later: missing run tickets, gauges that don't match SCADA, and readings that can't be right.**

A Python command-line tool for pumpers, small operators and lease bookkeepers. It reads notes with the [xAI Grok API](https://docs.x.ai) and has an offline parser, so it still runs with no API key and no signal.

[![tests](https://github.com/JonMorenotx/pumper-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/JonMorenotx/pumper-copilot/actions/workflows/ci.yml)
![license](https://img.shields.io/badge/license-MIT-blue)

> All data in this repo is synthetic. "Example Lease A" and every number are made up.

Companions: [water-haul-copilot](https://github.com/JonMorenotx/water-haul-copilot) forecasts water-tank hauls and checks tickets against disposal receipts. [run-ticket-copilot](https://github.com/JonMorenotx/run-ticket-copilot) checks crude oil run tickets against tank gauges and a purchaser run statement.

## The problem

On a lot of small leases the day still goes like this. The pumper writes gauges in a tally book or texts them ("T1 12ft 3in, T2 9-6, csg 120, #3 down"). Somebody in the office types them into a spreadsheet. Weeks later the numbers get checked against SCADA and the purchaser's run tickets. By then nobody remembers why a tank dropped 35 bbl on a Tuesday with no ticket.

Commercial pumper apps solve this for operators who pay for them. I couldn't find an open-source tool that does the whole loop from notes to gauge sheet to barrels to reconciliation. The closest open projects I found are Texas RRC data scrapers and a general tank-volume calculator. pumper-copilot fills that gap.

## What it does

| Command | What it does |
|---|---|
| `parse` | Turns free-text notes into a structured gauge sheet CSV covering tank gauges, casing and tubing pressures, wells down, run tickets and other issues. It uses Grok with a strict JSON schema when `XAI_API_KEY` is set, and a deterministic offline parser otherwise. Text it can't understand is kept as an `issue` row, never dropped. |
| `barrels` | Converts feet and inches to barrels using a strap table. Use your tank's real strap CSV; the four bundled tables are labeled examples. |
| `reconcile` | Compares the gauge sheet with a SCADA export and writes `report.md` and `exceptions.csv`. It checks for level mismatches, missing readings, impossible jumps, drops with no run ticket, tickets that don't match the drop, and production that disagrees with SCADA. `--grok-summary` adds a short plain-English note for the office. |
| `straps` | Lists the bundled example strap tables. |

## 5-minute quickstart

```bash
git clone https://github.com/JonMorenotx/pumper-copilot.git
cd pumper-copilot
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 1. notes -> gauge sheet (offline parser, no key needed)
pumper-copilot parse examples/daily_notes.txt --engine regex --year 2026 -o sheet.csv

# 2. one gauge -> barrels
pumper-copilot barrels 9 6 --strap 210

# 3. gauge sheet vs SCADA -> exceptions report
pumper-copilot reconcile sheet.csv examples/scada_export.csv --tanks examples/tanks.csv --out-dir report
```

To use Grok, get a key at [console.x.ai](https://console.x.ai) and set it in your shell. Don't put it in a file you commit; `.env` is already in `.gitignore`.

```bash
export XAI_API_KEY=...            # never printed or logged by this tool
pumper-copilot parse examples/messy_notes.txt -o sheet.csv          # auto: Grok if a key is set
pumper-copilot reconcile sheet.csv scada.csv --tanks tanks.csv --grok-summary
```

The default model is `grok-4.3`. Override it with `--model` or the `PUMPER_COPILOT_MODEL` env var.

## Example: Grok reading real-world shorthand

Input (`examples/messy_notes.txt`):

```text
dec 6 example lease b - top oil tank 1 at twelve foot three, #2 sitting 9 and a half... 9-6 1/2 i mean. water 4 ft even
csg on the 2 well 135, tubing 40. #3 still down waiting on rig, pumping unit belt on #1 is glazed need new one
trucker pulled 150 bbl off tank 1 ticket 55210
```

Output from a live run of `pumper-copilot parse examples/messy_notes.txt --engine grok --year 2026` (grok-4.3, Dec 6 2026):

```csv
date,lease,record,tank,well,kind,feet,inches,value,unit,ticket,note
2026-12-06,example lease b,tank,T1,,oil,12,3,,ft-in,,
2026-12-06,example lease b,tank,T2,,oil,9,6.5,,ft-in,,
2026-12-06,example lease b,tank,WT,,water,4,0,,ft-in,,
2026-12-06,example lease b,pressure,,2,casing,,,135,psi,,
2026-12-06,example lease b,pressure,,2,tubing,,,40,psi,,
2026-12-06,example lease b,well_down,,3,,,,,,,still down waiting on rig
2026-12-06,example lease b,run_ticket,T1,,oil,,,150,bbl,55210,
2026-12-06,example lease b,issue,,1,,,,,,,pumping unit belt on #1 is glazed need new one
```

The offline parser handles standard shorthand (`T1 12ft 3in`, `9-6 1/2`, `WT 4-2`, `csg 118`, `ran T2 ticket 40117 110 bbl`). On notes this loose it keeps most lines as `issue` rows so a person can review them. That's the gap Grok closes.

## Example: reconciliation report

`pumper-copilot reconcile` on the synthetic Example Lease A data (`examples/sample_report/report.md`):

| Severity | Date | Lease | Tank | Check | Detail |
|---|---|---|---|---|---|
| high | 2026-12-04 | Example Lease A | T1 | run_ticket_gap | level fell 35.0 bbl with no run ticket logged |
| high | 2026-12-05 | Example Lease A | WT | impossible_jump | rose 97.4 bbl in one day (limit 75); check gauge or tank id |
| medium | 2026-12-03 | Example Lease A | T2 | level_mismatch | pumper 120 in vs SCADA 124 in, off -4 in (~4.7 bbl) |
| medium | 2026-12-05 | Example Lease A | T1 | prod_mismatch | gauges + tickets imply 3.5 bbl; SCADA reports 9.0 bbl |
| low | 2026-12-05 | Example Lease A | WT | missing_scada | pumper gauged 112 in; no SCADA reading |

With `--grok-summary`, a live run added this note to the top of the report:

```text
Lease Reconciliation - Example Lease A

High priority:
- T1: confirm whether a run ticket is missing
- WT: check gauge or tank id

Medium priority:
- T2: pumper reading differs from SCADA
- T1: gauges plus tickets differ from SCADA production

Low priority:
- WT: check the SCADA level sensor
```

The summary prompt tells Grok to use only the exceptions table and never add numbers or causes. It's labeled AI-generated in the report, so check it against the table.

## File formats

**Gauge sheet** (`parse` output): `date,lease,record,tank,well,kind,feet,inches,value,unit,ticket,note`. `record` is one of `tank`, `pressure`, `well_down`, `run_ticket`, `issue`.

**SCADA export**: `date,lease,tank,level_in[,prod_bbl]`. Map your system's export columns to these. `level_in` is total inches; `prod_bbl` is optional.

**tanks.csv**: `lease,tank,strap`. `strap` is `210`, `300`, `400`, `500` (the examples) or a path to your own `inches,barrels` CSV.

**Tolerances** (all flags on `reconcile`): `--tol-in 1` (inches), `--drop-tol 5` (bbl), `--max-rise 75` (bbl per tank per day), `--prod-tol 2` (bbl) or `--prod-tol-pct 10`, whichever is larger. The defaults are starting points, not industry standards. Set them for your tanks and production.

## Strap tables: read this

Barrels per inch depends on the tank. The bundled tables are **examples** computed for ideal flat-bottom vertical cylinders:

| File | Size | bbl/in |
|---|---|---|
| example_210bbl_10ft_x_15ft | 10 ft ID x 15 ft | 1.1657 |
| example_300bbl_12ft_x_15ft | 12 ft ID x 15 ft | 1.6786 |
| example_400bbl_12ft_x_20ft | 12 ft ID x 20 ft | 1.6786 |
| example_500bbl_12ft_x_25ft | 12 ft ID x 25 ft | 1.6786 |

Real tanks have cone or dish bottoms, internal deadwood, tilt and shell thickness, and all of these change the numbers. Use the strap table for each actual tank (from the tank strapping or your purchaser) before relying on barrels for anything that matters, such as sales, royalties or regulatory reports.

## Running the tests

```bash
pytest -q
```

The tests run without an API key and never call the real API. Grok calls are mocked, including checks that the key never appears in errors or output. CI runs them on Python 3.9, 3.11 and 3.13.

## Roadmap

- Photo of a tally-book page to gauge sheet (Grok image input)
- Shared tanks: split production across the wells feeding one tank
- Water haul and disposal ticket reconciliation
- Monthly lease production rollup to help prepare (not file) state production reports
- A small offline-first phone page for entering gauges at the tank

Ideas and pull requests are welcome, especially SCADA export formats you'd like supported (with synthetic data only).

## Privacy and security

- Your notes are sent to xAI only when you use the Grok engine or `--grok-summary`. Requests set `store: false`. Use `--engine regex` to keep everything local.
- `XAI_API_KEY` is read from the environment and never printed, logged or written to output files.
- Don't commit real lease data to a public fork.

## Disclaimer

pumper-copilot is an independent open-source project. It is **not affiliated with, endorsed by, or connected to** the Railroad Commission of Texas, any state regulator, xAI, or any SCADA, pumper-app or oilfield software vendor. It is a bookkeeping aid, not a measurement standard. Always verify volumes against official run tickets and properly strapped tank tables. No warranty; see [LICENSE](LICENSE).
