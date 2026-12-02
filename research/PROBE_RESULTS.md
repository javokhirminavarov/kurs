# Actual probe results

Observation window: **2026-12-01T14:33:42.398235+00:00 to 2026-12-01T14:45:52.389072+00:00 UTC** (730.0 seconds). Tashkent local time is UTC+5. 3 bounded cycles; no scheduled daemon or source-limit bypass.

| Cycle | Start UTC | End UTC | HTTP / parsing | Normalization |
|---|---|---|---|---|
| cycle-1 | 2026-12-01T14:33:42.398235+00:00 | 2026-12-01T14:33:46.123623+00:00 | 4/4 HTTP 200; 4/4 parsed | 94 records; 89 valid; 5 quarantined |
| cycle-2 | 2026-12-01T14:39:43.091753+00:00 | 2026-12-01T14:39:46.981942+00:00 | 4/4 HTTP 200; 4/4 parsed | 94 records; 89 valid; 5 quarantined |
| cycle-3 | 2026-12-01T14:45:48.234468+00:00 | 2026-12-01T14:45:52.389072+00:00 | 4/4 HTTP 200; 4/4 parsed | 94 records; 89 valid; 5 quarantined |

Total: 282 observation records (repeated observations, not unique quotes), 267 numerically valid. Every cycle includes 20 commercial observations and 74 CBU references. All source rate values and supplied source times were unchanged across the cycles: True. No bank update interval can be inferred from that.

Five quarantines per cycle: Infin RUB/JPY and OFB RUB/JPY exceed the proposed 25% spread-review threshold; Kapital CNY has no commercial sides. These are validation outcomes, not HTTP or parse failures. No malformed/non-positive or inverted-buy/sell pilot value was observed; those paths are covered by synthetic tests.

Representative exact normalized examples:

| Source | Currency | Buy UZS/unit | Sell UZS/unit | Source time | Status |
|---|---|---|---|---|---|
| infinbank | USD | 12000.00 | 12080.00 | not supplied | valid |
| infinbank | EUR | 12500.00 | 14000.00 | not supplied | valid |
| infinbank | RUB | 90.00 | 150.00 | not supplied | quarantine |
| ofb | USD | 12000 | 12085 | 01.12.2026 | valid |
| ofb | EUR | 12700 | 13600 | 01.12.2026 | valid |
| ofb | RUB | 100 | 147 | 01.12.2026 | quarantine |
| kapitalbank | RUB | 116 | 142 | 2026-12-01T19:30:00 | valid |
| kapitalbank | USD | 11965 | 12055 | 2026-12-01T19:30:00 | valid |
| kapitalbank | EUR | 12580 | 13140 | 2026-12-01T19:30:00 | valid |

Evidence integrity: 97 successful response bodies matched their captured SHA-256 and byte count. Raw files were not changed. Derived normalized files were replayed with the final parser, including the OFB quote-date extraction added after cycle 1.

The probe deliberately does not publish executable offers: commercial records retain `comparison_approved=false`, `expires_at=null`; inferred nominal bases are explicit. Invalid values never become zero. No production freshness, retry scheduler, service SLA or long-running monitoring is implemented.

Meaningful checks: `python -m unittest discover -s research -p "test_*.py" -v` exercises synthetic arithmetic/edge cases, all captured cycles, CBU non-unit nominal and branch identifier/coordinate checks. See the saved final test output. Discovery failures/limitations (including Garant homepage timeout, redirect stubs and client-rendered empty tables) are recorded in the complete inventory; they are not counted as successful data collection.

Files: [machine-readable results](probe-results.json), [cycle 1](evidence/cycles/cycle-1/normalized.json), [cycle 2](evidence/cycles/cycle-2/normalized.json), [cycle 3](evidence/cycles/cycle-3/normalized.json).
