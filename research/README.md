# Kurs source-feasibility milestone

Start with [findings and pilot recommendation](FEASIBILITY.md), then the [35-bank inventory](SOURCE_INVENTORY.md), [branch evidence](BRANCH_DATA.md), [data contract](DATA_CONTRACT.md) and [next milestone](NEXT_MILESTONE.md). The project brief remains the baseline.

This directory contains isolated feasibility utilities, not an application/backend. No deployment, paid infrastructure, Telegram bot, user messaging or Odat integration was created.

## Reproduce locally

Python 3.12 was used with Beautiful Soup 4.12.3. Use a project virtual environment and `pip install -r research/requirements.txt` if needed; the research run used the existing installation and installed nothing globally.

```powershell
py -3 -m unittest discover -s research -p 'test_*.py' -v
py -3 research/run_checks.py
py -3 research/build_inventory.py
py -3 research/branches.py
# Live network operation: one GET per source; choose a NEW cycle ID.
py -3 research/probe.py cycle-next
# Replay saved captures and verify evidence hashes (offline).
py -3 research/summarize.py
```

In this Windows sandbox the Python launcher could not find its installation without escalation. Offline checks ran successfully using `C:\Users\j.minavarov\AppData\Local\Programs\Python\Python312\python.exe`; network probes used approved elevated `py -3`. A sandbox connection failure was not counted as a bank outage.

## Evidence layout

- `evidence/discovery/*.body`: actual captured public responses. Matching `.meta.json` records exact URL, redirect destination, UTC start/retrieval times, HTTP status/Date, SHA-256 and errors. `.text.txt` is a derived reading aid and not a complete DOM/JSON representation.
- `evidence/cycles/cycle-*`: independent bounded live captures, derived `normalized.json`, and parse/validation report. Raw bodies are immutable; the capture utility refuses overwrite. A successful capture alone is not a parse success.
- `registry.json`: all CBU-listed legal names/licence strings/sites. `homepage-survey.json`: discovery outcomes and links. `source-inventory.json`: reviewed complete coverage matrix. Search-only evidence is labelled explicitly in findings, never substituted into normalized samples.
- `branch-samples.json`: source-derived branch/office records, not synthetic fixtures. Source URLs/timestamps travel with each record. `branch-summary.json`: coverage, exclusions and pagination.
- `test_feasibility.py`: clearly labelled synthetic arithmetic/adversarial tests and separate captured-source replay tests. Synthetic cases use `example.invalid` and IDs beginning `synthetic`.

`discover.py` / `batch.py` are one-off survey helpers; they refuse to overwrite existing captures through `fetch.py`. Repeated production crawling is not authorized by these utilities. Review source terms and robots before adding sources. `normalize.py` is pure and performs no I/O. `probe.py` selects only office-rate products and exposes no server.
