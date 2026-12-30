# guitar-reports

Interactive, offline-ready Guitar Song Analyst HTML reports deployed via GitHub Pages (`https://wuheqinli083-cmd.github.io/guitar-reports/`).

## Architecture

Each published report (`*.html` at repo root) is 100% self-contained (zero external CDN dependencies) and generated from a single-source template + per-song JSON data:

- `src/report-template.html` — shared workbench CSS, HTML shell, SVG Fretboard/Mini-TAB renderer, Web Audio engine, and slide-deck JS.
- `src/index-template.html` — catalog landing page template.
- `data/catalog.json` — song & fixture manifest.
- `data/<slug>/{facts,analysis}.json` — extracted musical facts and analysis data.
- `scripts/build.py` — compiles standalone HTML reports and `index.html` into the repository root.
- `scripts/verify_reports.py` — automated build freshness, HTML standard, JSON cross-reference, SVG geometry, `node --check`, and headless Node runtime smoke suite.

## Local Build & Verification

```bash
python3 scripts/build.py
python3 scripts/verify_reports.py
```
