"""Pipeline orchestrator: fetch → extract → snapshot → diff → report."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

from anthropic import AsyncAnthropic

from .agents.extractor import Extractor
from .agents.fetcher import Fetcher
from .agents.reporter import build_report
from .agents.tracker import diff_snapshots
from .config import Settings
from .db import SnapshotStore
from .models import Competitor, CompetitorDiff, Snapshot


logger = logging.getLogger("pidformhi.pipeline")


def load_competitors(seed_path: Path) -> list[Competitor]:
    data = json.loads(seed_path.read_text())
    return [Competitor.model_validate(row) for row in data]


def _hash_sources(urls: list[str], combined_text: str) -> str:
    h = hashlib.sha256()
    h.update("\n".join(sorted(urls)).encode())
    h.update(b"\x00")
    h.update(combined_text.encode())
    return h.hexdigest()


async def run_pipeline(settings: Settings, dry_run: bool = False) -> Path | None:
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set; populate .env from .env.example")

    competitors = load_competitors(settings.seed_path)
    logger.info("loaded %d competitors", len(competitors))

    store = SnapshotStore(settings.db_path)
    run_id = store.start_run()
    captured_at = datetime.utcnow()

    fetcher = Fetcher(timeout=settings.http_timeout, user_agent=settings.user_agent)
    fetch_results = await fetcher.fetch_many(competitors, settings.concurrency)

    client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    extractor = Extractor(client=client, model=settings.model)

    pairs = []
    errors: list[tuple[str, str]] = []
    for c, fr in zip(competitors, fetch_results):
        if fr.sources:
            pairs.append((c, fr))
        else:
            errors.append(
                (c.company_name, f"fetch failed: {'; '.join(fr.errors) or 'no sources'}")
            )

    extracted = await extractor.extract_many(pairs, settings.concurrency)

    snapshots: list[Snapshot] = []
    diffs: list[CompetitorDiff] = []
    succeeded = 0
    for (competitor, fr), (_, outcome) in zip(pairs, extracted):
        if isinstance(outcome, Exception):
            errors.append((competitor.company_name, f"extract failed: {outcome}"))
            continue
        urls = [s.url for s in fr.sources]
        snap = Snapshot(
            competitor=competitor.company_name,
            captured_at=captured_at,
            source_urls=urls,
            pricing=outcome,
            raw_hash=_hash_sources(urls, fr.combined_text),
        )
        previous = store.previous_snapshot(competitor.company_name, captured_at)
        if not dry_run:
            store.save_snapshot(snap)
        snapshots.append(snap)
        diffs.append(diff_snapshots(previous, snap))
        succeeded += 1

    report_path = None
    if snapshots:
        filename = f"pricing_report_{captured_at.strftime('%Y-%m-%d')}.pdf"
        report_path = build_report(
            snapshots=snapshots,
            diffs=diffs,
            errors=errors,
            output_path=settings.reports_dir / filename,
            report_date=captured_at,
        )

    if not dry_run:
        store.finish_run(
            run_id,
            attempted=len(competitors),
            succeeded=succeeded,
            report_path=str(report_path) if report_path else None,
        )

    logger.info(
        "pipeline done: %d/%d succeeded, %d errors, report=%s",
        succeeded,
        len(competitors),
        len(errors),
        report_path,
    )
    return report_path


def run(settings: Settings, dry_run: bool = False) -> Path | None:
    return asyncio.run(run_pipeline(settings, dry_run=dry_run))
