# Published branch map

The connected Xarita uses official directories, MapLibre and OpenFreeMap. The standalone demo is unchanged. No source-rate approvals or notification settings are changed by branch publication.

Initial evidence captured 3 December 2026: **336 staffed offices across eight banks**, with **283 published, geographically plausible coordinates** and **53 list-only records**. Of these, 188 explicitly publish exchange services. The other offices are labelled as exchange-service unconfirmed and appear after confirmed offices. ATMs, OFB's contradictory “Bankomat №24”, Ipoteka terminals, Anor merchants and unclassified locations are excluded.

Railway's first live refresh succeeded for seven directories; Kapitalbank returned HTTP 403. Its 90 branches are initialized from the checksummed official response captured successfully on 3 December, with that original retrieval timestamp. `branch_bootstrap` only imports this real evidence if no public Kapital baseline exists; it never overwrites a later refresh. Weekly attempts still record the HTTP failure and preserve the baseline. No access restriction is bypassed.

| Bank | Offices | Mapped | List only | Explicit exchange evidence |
|---|---:|---:|---:|---:|
| Kapitalbank | 90 | 90 | 0 | 90 |
| InfinBank | 34 | 0 | 34 | 34 |
| OFB | 25 | 25 | 0 | 0 |
| Ipoteka bank | 85 | 85 | 0 | 0 |
| Anorbank | 19 | 19 | 0 | 0 |
| BRB | 64 | 64 | 0 | 62 |
| Ipak Yo‘li | 17 | 0 | 17 | 0 |
| KDB Bank Uzbekistan | 2 | 0 | 2 | 2 |

Evidence and a 29-bank discovery inventory are in `evidence/branch-map/`. Parsers live in `kurs/branch_directories.py`. KDB embedded map viewport positions are deliberately not treated as branch coordinates. Missing hours/phones/services are not inferred. City matching uses published city fields or explicit city phrases in addresses; region names are not automatically treated as cities. Coordinate envelope checks catch reversed axes and implausible points, but do not verify entrances.

The remaining 21 banks are NBU, Xalq Banki, Asakabank, Agrobank, Turonbank, Mikrokreditbank, Aloqabank, ABB Davr, Poytaxt Bank, Open bank, APEXBank, Trastbank, Octobank, Asia Alliance Bank, Garant bank, Hayot Bank, Hamkorbank, Ziraat Bank, Tenge Bank, Universalbank and SQB. Some have captured directory pages requiring further parsing/feed resolution; others need directory discovery. No guessed office rows are published to fill these gaps.

## Runtime and refresh

`kursxabar-branches` runs `python -m kurs.branch_refresh` on Railway every Monday at **08:00 Asia/Tashkent** (`0 3 * * 1` UTC), separately from the unchanged daily rate job at 09:00 (`0 4 * * *`). No local service is needed. The job only updates branch identities/revisions, raw bodies and refresh attempts in Railway PostgreSQL. Source URLs, retrieval times, parser version and body hashes accompany revisions. Per-bank transactions and a refresh lock prevent partial publication and overlapping runs. Empty, malformed, incomplete-pagination and unexpectedly reduced results preserve previous records and record a failed attempt. Records absent from a later directory are conservatively retained with their original retrieval date until reconciliation.

## Tiles

Provider: [OpenFreeMap](https://openfreemap.org/), Positron vector style. Its published terms currently allow commercial usage without an account, key or request/view quota. There is **no SLA**; it is donation-supported. No plan or donation was purchased. Ordinary interactive tile access only; no bulk downloads or offline prefetch. Attribution to OpenFreeMap, OpenMapTiles and OpenStreetMap remains visible. Reviewed [quick start](https://openfreemap.org/quick_start/) and [terms](https://openfreemap.org/tos/) on 3 December 2026. `VITE_MAP_STYLE_URL` can replace the style at build time; a new provider's attribution and licence must be retained. No bank's embedded map key is reused.

Precise device location is requested only by Yaqinimda and kept in component memory for straight-line sorting. It is not sent to the API or stored. External directions use only the selected branch's published coordinates. Branch sheets show a current eligible bank-wide quote when available, with its original conditions, and explicitly distinguish it from a branch-specific executable quote.

## Checks

Offline source replay and coordinate/deduplication checks; frontend filter/marker/directions/distance unit tests; both frontend builds. GitHub Actions runs PostgreSQL integration, existing container regression, and mobile/desktop MapLibre browser checks using synthetic intercepted API responses and disposable resources. Browser checks cover marker/list sheet parity, denied geolocation, tile failure with list access, filters, directions and overflow. Production is inspected read-only, never used as a test-fixture target.
