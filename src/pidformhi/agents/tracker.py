"""Tracker agent: computes week-over-week diffs between snapshots."""

from __future__ import annotations

import logging

from ..models import CompetitorDiff, ServiceDiff, ServicePrice, Snapshot

logger = logging.getLogger("pidformhi.tracker")


def _key(s: ServicePrice) -> tuple[str, str, str]:
    return (s.category, s.service_name.strip().lower(), (s.sqft_tier or "").lower())


def _representative_price(s: ServicePrice) -> float | None:
    if s.base_price is not None:
        return s.base_price
    if s.price_min is not None and s.price_max is not None:
        return (s.price_min + s.price_max) / 2
    return s.price_min or s.price_max


def diff_snapshots(
    previous: Snapshot | None, current: Snapshot
) -> CompetitorDiff:
    prev_map = {_key(s): s for s in (previous.pricing.services if previous else [])}
    curr_map = {_key(s): s for s in current.pricing.services}

    service_diffs: list[ServiceDiff] = []
    for key in sorted(set(prev_map) | set(curr_map)):
        prev = prev_map.get(key)
        curr = curr_map.get(key)
        if prev and not curr:
            service_diffs.append(
                ServiceDiff(
                    service_name=prev.service_name,
                    category=prev.category,
                    previous=prev,
                    current=None,
                    change_type="removed",
                )
            )
            continue
        if curr and not prev:
            service_diffs.append(
                ServiceDiff(
                    service_name=curr.service_name,
                    category=curr.category,
                    previous=None,
                    current=curr,
                    change_type="added",
                )
            )
            continue
        assert prev and curr
        prev_price = _representative_price(prev)
        curr_price = _representative_price(curr)
        if prev_price is None or curr_price is None:
            change = (
                "unchanged"
                if prev.model_dump() == curr.model_dump()
                else "changed"
            )
            pct = None
        elif abs(curr_price - prev_price) < 0.01:
            change = "unchanged"
            pct = 0.0
        elif curr_price > prev_price:
            change = "increased"
            pct = (curr_price - prev_price) / prev_price * 100 if prev_price else None
        else:
            change = "decreased"
            pct = (curr_price - prev_price) / prev_price * 100 if prev_price else None
        service_diffs.append(
            ServiceDiff(
                service_name=curr.service_name,
                category=curr.category,
                previous=prev,
                current=curr,
                change_type=change,
                pct_change=pct,
            )
        )

    return CompetitorDiff(
        competitor=current.competitor,
        previous_captured_at=previous.captured_at if previous else None,
        current_captured_at=current.captured_at,
        service_diffs=service_diffs,
    )
