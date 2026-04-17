from datetime import datetime, timedelta

from pricing_intelligence_dashboard.agents.tracker import diff_snapshots
from pricing_intelligence_dashboard.models import ExtractedPricing, ServicePrice, Snapshot


def _snap(services, when):
    return Snapshot(
        competitor="Acme",
        captured_at=when,
        source_urls=["https://acme.test/"],
        pricing=ExtractedPricing(
            company_name="Acme",
            services=services,
            source_url="https://acme.test/",
            confidence="high",
        ),
        raw_hash="h",
    )


def test_added_service_flagged():
    now = datetime.utcnow()
    prev = _snap([], now - timedelta(days=7))
    curr = _snap(
        [ServicePrice(service_name="Standard", category="standard_inspection", base_price=400)],
        now,
    )
    diff = diff_snapshots(prev, curr)
    assert len(diff.service_diffs) == 1
    assert diff.service_diffs[0].change_type == "added"
    assert diff.has_changes


def test_price_increase_computes_pct():
    now = datetime.utcnow()
    prev = _snap(
        [ServicePrice(service_name="Standard", category="standard_inspection", base_price=400)],
        now - timedelta(days=7),
    )
    curr = _snap(
        [ServicePrice(service_name="Standard", category="standard_inspection", base_price=440)],
        now,
    )
    diff = diff_snapshots(prev, curr)
    sd = diff.service_diffs[0]
    assert sd.change_type == "increased"
    assert sd.pct_change == 10.0


def test_unchanged_price_not_flagged():
    now = datetime.utcnow()
    svc = ServicePrice(service_name="Standard", category="standard_inspection", base_price=400)
    prev = _snap([svc], now - timedelta(days=7))
    curr = _snap([svc.model_copy()], now)
    diff = diff_snapshots(prev, curr)
    assert diff.service_diffs[0].change_type == "unchanged"
    assert not diff.has_changes


def test_removed_service_flagged():
    now = datetime.utcnow()
    prev = _snap(
        [ServicePrice(service_name="Radon", category="radon_testing", base_price=150)],
        now - timedelta(days=7),
    )
    curr = _snap([], now)
    diff = diff_snapshots(prev, curr)
    assert diff.service_diffs[0].change_type == "removed"


def test_range_price_uses_midpoint():
    now = datetime.utcnow()
    prev = _snap(
        [
            ServicePrice(
                service_name="Standard",
                category="standard_inspection",
                price_min=400,
                price_max=500,
            )
        ],
        now - timedelta(days=7),
    )
    curr = _snap(
        [
            ServicePrice(
                service_name="Standard",
                category="standard_inspection",
                price_min=500,
                price_max=600,
            )
        ],
        now,
    )
    diff = diff_snapshots(prev, curr)
    sd = diff.service_diffs[0]
    assert sd.change_type == "increased"
    assert sd.pct_change is not None and sd.pct_change > 0
