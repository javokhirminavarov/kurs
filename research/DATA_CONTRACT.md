# Proposed data contract and comparison rules

Recommendations below are not a production schema or approved bank feed contract. Executable feasibility logic is in `normalize.py`; representative captured records are under `evidence/cycles/`. No research observation is enabled for public ranking (`comparison_approved=false`).

## Quote observation

| Field | Meaning |
|---|---|
| `bank_id`, `source_id`, `kind` | Stable internal bank/source IDs; `commercial` or `reference`. CBU has no commercial bank ID. Preserve official licence separately. |
| `currency`, `quote_currency` | ISO foreign currency; quote currency is UZS. Unknown/misspelled codes require review. |
| `original` | Original buy, sell, reference and nominal strings/nulls. Preserve zeros, missing markers and bad values as evidence. |
| `effective_nominal`, `nominal_basis` | Divisor used, and explicit versus inferred basis. Never silently substitute a nominal. Infin/Kapital one-unit convention remains an assumption pending confirmation; original nominal stays null. Kapital `scale` is preserved separately, never used as the divisor. |
| `buy_uzs_per_unit`, `sell_uzs_per_unit` | Independently nullable exact decimal strings, original value / nominal. Invalid values yield null plus a validation issue, never zero. |
| `reference_uzs_per_unit` | CBU reference only; commercial sides remain null. |
| `definition`, `applicability` | Product and geographic scope. Pilot: published retail exchange-office product / bank publication, not verified prices at every branch. Future geographically scoped sources need scope IDs and an explicit branch/region mapping. |
| `source_time`, `source_time_precision`, `source_timezone` | Original effective date/time and its precision; timezone null when not supplied. A date is not a midnight update instant. Store future resolved `effective_at` separately with timezone provenance. |
| `retrieved_at` | UTC completion time of successful HTTP retrieval. HTTP Date and page-footer update are not rate source time. |
| `validation` | Valid or quarantine, with machine-readable reasons. Numeric validity does not establish product comparability or reuse permission. |
| `snapshot_id`, `expires_at`, `comparison_approved` | Immutable comparison batch, eligibility boundary and explicit product/unit/permission approval gate. Captured probe batches are research snapshots, not simultaneous bank updates. |
| `source_url`, raw-capture hash | Provenance and replay evidence; parser version should be added to production observations. |

Production additions: observation ID, adapter version, retrieval start/end, success/failure record, original body hash, independently nullable sides, bank/source disabled reason, source unit approval, exact amount range if published, fees/conditions if applicable, rate publication time distinct from effective time, date-only applicability and expiry policy version. Use PostgreSQL `NUMERIC` with a reviewed precision/scale rather than floating point. Return decimal strings to clients; preserve original values even if a normalized field cannot be represented exactly. The probe traps inexact division; production must specify precision explicitly before supporting other nominal patterns.

## Comparison semantics — confirmed requirements

- `Sotaman`: user sells foreign currency; bank **buying** rate; highest eligible rate wins.
- `Sotib olaman`: user buys foreign currency; bank **selling** rate; lowest eligible rate wins.
- Estimated total UZS = foreign amount × normalized UZS per unit. No transport cost, cross-currency route or execution guarantee is implied.
- Each request uses one currency, product, geography, amount and immutable snapshot. Reject mixed snapshot IDs. Deterministically break ties by bank ID while displaying equal rates as tied.
- Exclude reference records, missing chosen side, invalid/quarantined quotes, unapproved definitions, unknown expiry, expired quotes (`as_of >= expires_at`), future-effective quotes and future retrievals. Missing buy can coexist with usable sell, and vice versa.
- Do not combine office, ATM, app, business, remittance, card or amount-tiered offers into one ranking. There is still only one planned comparison UI; its initial product is published retail exchange-office rates. Do not add channel tabs.
- Snapshot publication must atomically freeze included observations, validity and policy version. It can include successful quotes of different ages within TTL; expose each age and coverage. One failed source does not require hiding the others. Never carry a failed/empty source's old quote past its TTL.
- Preserve a server snapshot ID across calculator/map/alerts. Return it with the amount and direction so a client cannot show an earlier calculation for a later input. Expiry checks use a fixed `as_of` for each calculation; clients must refetch or mark quotes stale at expiry.

Synthetic tested example: 100.25 USD × 12,000 UZS/USD = **1,203,000 UZS**. Synthetic nominal example: 123.45 UZS per 10 foreign units becomes 12.345 UZS/unit. These are tests, not observed offers. Display rounding (proposed two UZS decimal places, half-up) must happen only after exact multiplication; execution rounding/fees remain unverified.

## Proposed freshness policy — defaults to validate in a longer pilot

| Source | Initial polling | Retrieval expiry | Effective-date/time guard |
|---|---|---|---|
| Kapitalbank | 5 minutes | 15 minutes after last successful parse | Preserve `lastUpdate` without offset; propose Asia/Tashkent only after confirmation. Reject known future time; suspend if effective date is not current local date until rollover/holiday rules are agreed. |
| OFB | 10 minutes | 30 minutes | Date-only quote label; current local date required initially. Footer timestamp is not used. |
| InfinBank | 10 minutes | 20 minutes | Quote time absent. Label **checked at**, not **updated at**. Successful checks cannot prove that the bank itself refreshed data. Prefer bank-supplied timestamp/feed before launch. |
| CBU reference | 60 minutes | Separate reference state, 6-hour retrieval-health threshold | Keep latest effective reference date visible; weekends/holidays can retain an older official date. Never put CBU into an offer ranking or call reference age commercial staleness. |
| Branches | Weekly plus change detection before pilot | Review after 30 days; mark outdated schedule/location state | Holiday notices are exceptions to ordinary weekly hours. Do not promise open-now without exception handling. |

These intervals are proposed, not measured bank update frequencies or permitted API quotas. The short probes establish HTTP/parse feasibility only. Respect stricter source terms, `Retry-After`, and future agreements; use jitter, one in-flight request per source, exponential backoff after errors, conditional requests only where validators exist, and suspend on authentication/challenges. On failures retain history and last-known quotes as labelled stale, never eligible winners. Track last attempt, last HTTP success, last parse success, last changed values and source effective time separately.

Validation defaults: reject malformed/missing nominal, non-positive values and reversed buy/sell. Flag a spread over 25% of sell for review, preserving both sides. This deliberately conservative research threshold flags common-looking RUB/JPY spreads; it does **not** prove erroneous data. Review captured values with banks before adopting per-currency/source thresholds. Add change-outlier checks after a baseline exists; no historical volatility was measured here.
