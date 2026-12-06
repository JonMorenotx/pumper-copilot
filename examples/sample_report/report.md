# Example Lease A, Dec 1-5 2026 (synthetic)

**5 exceptions**: 2 high, 2 medium, 1 low.

## Exceptions

| Severity | Date | Lease | Tank | Check | Detail |
|---|---|---|---|---|---|
| high | 2026-12-04 | Example Lease A | T1 | run_ticket_gap | level fell 35.0 bbl with no run ticket logged |
| high | 2026-12-05 | Example Lease A | WT | impossible_jump | rose 97.4 bbl in one day (limit 75); check gauge or tank id |
| medium | 2026-12-03 | Example Lease A | T2 | level_mismatch | pumper 120 in vs SCADA 124 in, off -4 in (~4.7 bbl) |
| medium | 2026-12-05 | Example Lease A | T1 | prod_mismatch | gauges + tickets imply 3.5 bbl; SCADA reports 9.0 bbl |
| low | 2026-12-05 | Example Lease A | WT | missing_scada | pumper gauged 112 in; no SCADA reading |

## Field notes from the pumper

| Date | Lease | Type | Well | Note |
|---|---|---|---|---|
| 2026-12-01 | Example Lease A | well down | 3 | down |
| 2026-12-01 | Example Lease A | issue | - | pump jack belt squealing |
| 2026-12-03 | Example Lease A | issue | 3 | well 3 back on |
| 2026-12-03 | Example Lease A | issue | - | gate latch broke on east side |
| 2026-12-05 | Example Lease A | issue | - | small leak at heater treater dump valve |

## Daily tank detail

| Date | Lease | Tank | Gauge (in) | Gauge (bbl) | SCADA (in) | Tickets (bbl) | Implied prod (bbl) | SCADA prod (bbl) |
|---|---|---|---|---|---|---|---|---|
| 2026-12-01 | Example Lease A | T1 | 72 | 83.9 | 72 | 0 | - | - |
| 2026-12-02 | Example Lease A | T1 | 75 | 87.4 | 75 | 0 | 3.5 | 3.5 |
| 2026-12-03 | Example Lease A | T1 | 78 | 90.9 | 78 | 0 | 3.5 | 3.5 |
| 2026-12-04 | Example Lease A | T1 | 48 | 56 | 48 | 0 | -35 | 0 |
| 2026-12-05 | Example Lease A | T1 | 51 | 59.5 | 51 | 0 | 3.5 | 9 |
| 2026-12-01 | Example Lease A | T2 | 114 | 132.9 | 114 | 0 | - | - |
| 2026-12-02 | Example Lease A | T2 | 117 | 136.4 | 117 | 0 | 3.5 | 3.5 |
| 2026-12-03 | Example Lease A | T2 | 120 | 139.9 | 124 | 0 | 3.5 | 3.5 |
| 2026-12-04 | Example Lease A | T2 | 28.5 | 33.2 | 28.5 | 110 | 3.3 | 3.4 |
| 2026-12-05 | Example Lease A | T2 | 31.5 | 36.7 | 31.5 | 0 | 3.5 | 3.5 |
| 2026-12-01 | Example Lease A | WT | 48 | 80.6 | 48 | 0 | - | - |
| 2026-12-02 | Example Lease A | WT | 50 | 83.9 | 50 | 0 | 3.4 | - |
| 2026-12-03 | Example Lease A | WT | 52 | 87.3 | 52.5 | 0 | 3.4 | - |
| 2026-12-04 | Example Lease A | WT | 54 | 90.7 | 54 | 0 | 3.4 | - |
| 2026-12-05 | Example Lease A | WT | 112 | 188 | - | 0 | 97.4 | - |

_Barrels come from the strap tables in tanks.csv. Example strap tables are idealized and are not valid for real tanks._
