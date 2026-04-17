"""Reporter agent: renders a weekly PDF strategic report."""

from __future__ import annotations

import logging
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)

from ..models import CompetitorDiff, ServicePrice, Snapshot

logger = logging.getLogger("pidformhi.reporter")


def _fmt_price(s: ServicePrice) -> str:
    if s.base_price is not None:
        return f"${s.base_price:,.0f}"
    if s.price_min is not None and s.price_max is not None:
        return f"${s.price_min:,.0f}–${s.price_max:,.0f}"
    if s.price_min is not None:
        return f"from ${s.price_min:,.0f}"
    if s.price_max is not None:
        return f"up to ${s.price_max:,.0f}"
    return "—"


def _rep_price(s: ServicePrice) -> float | None:
    if s.base_price is not None:
        return s.base_price
    if s.price_min is not None and s.price_max is not None:
        return (s.price_min + s.price_max) / 2
    return s.price_min or s.price_max


def build_report(
    snapshots: list[Snapshot],
    diffs: list[CompetitorDiff],
    errors: list[tuple[str, str]],
    output_path: Path,
    report_date: datetime | None = None,
) -> Path:
    report_date = report_date or datetime.utcnow()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=LETTER,
        title="Nashville Home Inspection Pricing Intelligence",
        author="Magnolia Home Inspection",
    )
    styles = getSampleStyleSheet()
    h1 = styles["Heading1"]
    h2 = styles["Heading2"]
    body = styles["BodyText"]
    small = ParagraphStyle(
        "small", parent=body, fontSize=8, textColor=colors.grey
    )

    story: list = [
        Paragraph("Nashville Home Inspection Pricing Intelligence", h1),
        Paragraph(
            f"Prepared for Magnolia Home Inspection &middot; "
            f"{report_date.strftime('%B %d, %Y')}",
            small,
        ),
        Spacer(1, 0.2 * inch),
    ]

    story.extend(_executive_summary(snapshots, diffs, errors, h2, body))
    story.append(PageBreak())
    story.extend(_category_benchmarks(snapshots, h2, body))
    story.append(PageBreak())
    story.extend(_change_section(diffs, h2, body, small))
    if errors:
        story.append(PageBreak())
        story.extend(_errors_section(errors, h2, body))

    doc.build(story)
    logger.info("report written: %s", output_path)
    return output_path


def _executive_summary(
    snapshots: list[Snapshot],
    diffs: list[CompetitorDiff],
    errors: list[tuple[str, str]],
    h2,
    body,
) -> Iterable:
    tracked = len(snapshots)
    with_pricing = sum(1 for s in snapshots if s.pricing.services)
    changed = sum(1 for d in diffs if d.has_changes)
    yield Paragraph("Executive Summary", h2)
    yield Paragraph(
        f"Tracked <b>{tracked}</b> competitors this week. "
        f"<b>{with_pricing}</b> publish at least one price. "
        f"<b>{changed}</b> show week-over-week changes. "
        f"<b>{len(errors)}</b> companies failed to process.",
        body,
    )
    yield Spacer(1, 0.1 * inch)

    standard_prices: list[tuple[str, float]] = []
    for snap in snapshots:
        for svc in snap.pricing.services:
            if svc.category == "standard_inspection":
                p = _rep_price(svc)
                if p is not None:
                    standard_prices.append((snap.competitor, p))
                    break
    if standard_prices:
        prices = [p for _, p in standard_prices]
        low = min(standard_prices, key=lambda x: x[1])
        high = max(standard_prices, key=lambda x: x[1])
        yield Paragraph(
            f"Standard inspection market (n={len(prices)}): "
            f"median <b>${statistics.median(prices):,.0f}</b>, "
            f"mean <b>${statistics.mean(prices):,.0f}</b>, "
            f"range <b>${low[1]:,.0f}</b> ({low[0]}) – "
            f"<b>${high[1]:,.0f}</b> ({high[0]}).",
            body,
        )


def _category_benchmarks(snapshots, h2, body):
    yield Paragraph("Category Benchmarks", h2)
    buckets: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for snap in snapshots:
        for svc in snap.pricing.services:
            p = _rep_price(svc)
            if p is not None:
                buckets[svc.category].append((snap.competitor, p))

    if not buckets:
        yield Paragraph("No priced services captured this week.", body)
        return

    header = ["Category", "N", "Median", "Mean", "Min", "Max"]
    rows = [header]
    for cat in sorted(buckets):
        entries = buckets[cat]
        prices = [p for _, p in entries]
        rows.append(
            [
                cat.replace("_", " "),
                str(len(prices)),
                f"${statistics.median(prices):,.0f}",
                f"${statistics.mean(prices):,.0f}",
                f"${min(prices):,.0f}",
                f"${max(prices):,.0f}",
            ]
        )
    t = Table(rows, hAlign="LEFT", colWidths=[1.7 * inch] + [0.8 * inch] * 5)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2E4A3B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    yield t


def _change_section(diffs, h2, body, small):
    yield Paragraph("Week-over-Week Changes", h2)
    changed = [d for d in diffs if d.has_changes]
    if not changed:
        yield Paragraph(
            "No pricing changes detected across tracked competitors.", body
        )
        return
    for d in changed:
        yield Paragraph(f"<b>{d.competitor}</b>", body)
        rows = [["Change", "Service", "Category", "Previous", "Current", "Δ"]]
        for sd in d.service_diffs:
            if sd.change_type == "unchanged":
                continue
            rows.append(
                [
                    sd.change_type,
                    sd.service_name,
                    sd.category.replace("_", " "),
                    _fmt_price(sd.previous) if sd.previous else "—",
                    _fmt_price(sd.current) if sd.current else "—",
                    f"{sd.pct_change:+.1f}%" if sd.pct_change is not None else "—",
                ]
            )
        t = Table(
            rows,
            hAlign="LEFT",
            colWidths=[0.8 * inch, 1.8 * inch, 1.2 * inch, 0.9 * inch, 0.9 * inch, 0.6 * inch],
        )
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7A3E2F")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        yield t
        yield Spacer(1, 0.1 * inch)


def _errors_section(errors, h2, body):
    yield Paragraph("Processing Errors", h2)
    yield Paragraph(
        "The following competitors could not be processed this run.", body
    )
    rows = [["Competitor", "Error"]] + [[c, e] for c, e in errors]
    t = Table(rows, hAlign="LEFT", colWidths=[2.0 * inch, 4.5 * inch])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#555555")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    yield t
