from datetime import datetime, timedelta
from pathlib import Path

from pricing_intelligence_dashboard.db import SnapshotStore
from pricing_intelligence_dashboard.models import ExtractedPricing, ServicePrice, Snapshot


def _make_snap(when, hash_="abc", price=400.0):
    return Snapshot(
        competitor="Acme",
        captured_at=when,
        source_urls=["https://acme.test/"],
        pricing=ExtractedPricing(
            company_name="Acme",
            services=[
                ServicePrice(
                    service_name="Standard",
                    category="standard_inspection",
                    base_price=price,
                )
            ],
            source_url="https://acme.test/",
            confidence="high",
        ),
        raw_hash=hash_,
    )


def test_save_and_retrieve_latest(tmp_path: Path):
    store = SnapshotStore(tmp_path / "db.sqlite")
    t1 = datetime(2026, 1, 1)
    t2 = datetime(2026, 1, 8)
    assert store.save_snapshot(_make_snap(t1, hash_="h1", price=400))
    assert store.save_snapshot(_make_snap(t2, hash_="h2", price=420))
    latest = store.latest_snapshot("Acme")
    assert latest is not None
    assert latest.captured_at == t2
    assert latest.pricing.services[0].base_price == 420


def test_duplicate_hash_rejected(tmp_path: Path):
    store = SnapshotStore(tmp_path / "db.sqlite")
    snap = _make_snap(datetime(2026, 1, 1), hash_="same")
    assert store.save_snapshot(snap) is True
    # Same competitor + same hash = duplicate; different timestamp still rejected.
    dup = _make_snap(datetime(2026, 1, 2), hash_="same")
    assert store.save_snapshot(dup) is False


def test_previous_snapshot(tmp_path: Path):
    store = SnapshotStore(tmp_path / "db.sqlite")
    t1 = datetime(2026, 1, 1)
    t2 = datetime(2026, 1, 8)
    store.save_snapshot(_make_snap(t1, hash_="h1"))
    store.save_snapshot(_make_snap(t2, hash_="h2"))
    prev = store.previous_snapshot("Acme", t2)
    assert prev is not None and prev.captured_at == t1
    assert store.previous_snapshot("Acme", t1) is None


def test_run_lifecycle(tmp_path: Path):
    store = SnapshotStore(tmp_path / "db.sqlite")
    rid = store.start_run()
    assert rid > 0
    store.finish_run(rid, attempted=10, succeeded=8, report_path="/tmp/x.pdf")
