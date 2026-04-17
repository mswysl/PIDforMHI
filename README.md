# Pricing Intelligence Dashboard

**For Magnolia Home Inspection.**

A lean, agent-driven Python pipeline that pulls competitor pricing from
~25 Nashville-area home inspection companies, normalizes it into a
structured database, captures weekly snapshots with week-over-week
change detection, and emits a strategic PDF report.

The pipeline is designed for solo, weekly use by the owner: one
command, one PDF.

## Architecture

```
seed list ─▶ Fetcher ─▶ Extractor (Claude) ─▶ SQLite snapshots ─▶ Tracker (diffs) ─▶ Reporter (PDF)
```

| Module                        | Role                                                          |
| ----------------------------- | ------------------------------------------------------------- |
| `agents/fetcher.py`           | Async HTML + PDF retrieval; auto-discovers pricing pages.     |
| `agents/extractor.py`         | Claude (Opus 4.7) structured extraction with prompt caching.  |
| `agents/tracker.py`           | Compares current snapshot to most recent prior; flags deltas. |
| `agents/reporter.py`          | ReportLab PDF: exec summary, category benchmarks, changes.    |
| `db.py`                       | SQLite snapshot store, dedupes by content hash.               |
| `pipeline.py`                 | Orchestrates the full weekly run.                             |
| `cli.py`                      | `pid run` entry point.                                        |

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
# edit .env and set ANTHROPIC_API_KEY
```

## Usage

```bash
pid info               # show resolved configuration
pid run                # full weekly pipeline
pid run --dry-run      # fetch + extract + report, do not persist snapshots
pid -v run             # verbose logging
```

Outputs land in:

- `data/pid.db` — snapshot history (SQLite)
- `reports/pricing_report_YYYY-MM-DD.pdf` — weekly strategic report

## Configuration

All knobs live in environment variables (loaded from `.env` at startup):

| Var                 | Default                         | Notes                                |
| ------------------- | ------------------------------- | ------------------------------------ |
| `ANTHROPIC_API_KEY` | —                               | Required.                            |
| `PID_MODEL`         | `claude-opus-4-7`               | Override only if you have a reason.  |
| `PID_DB_PATH`       | `data/pid.db`                   | SQLite file path.                    |
| `PID_REPORTS_DIR`   | `reports/`                      | PDF output directory.                |
| `PID_CONCURRENCY`   | `5`                             | Parallel fetch + extract slots.      |
| `PID_HTTP_TIMEOUT`  | `30`                            | Seconds.                             |
| `PID_SEED_PATH`     | bundled `competitors_seed.json` | Override to use your own list.       |

## Editing the competitor list

The seed list lives at
`src/pricing_intelligence_dashboard/data/competitors_seed.json`. Each entry:

```json
{
  "company_name": "...",
  "website": "https://...",
  "pricing_pages": ["https://.../pricing"],
  "pdf_urls": ["https://.../rate-sheet.pdf"],
  "notes": "optional"
}
```

If `pricing_pages` is empty, the fetcher pulls the home page and
auto-discovers obvious pricing/services links.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## Scope

**In scope (MVP):** Must-Haves + Should-Haves from SPEC-1 — competitor
pricing extraction, weekly snapshots, change detection, automated PDF
reports, modular agents, LLM-assisted extraction, CLI.

**Out of scope:** real-time scraping, multi-city scaling, full
autonomy, dashboard UI, geo viz, Slack alerts.
