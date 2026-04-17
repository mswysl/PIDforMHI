"""Pydantic schemas for competitor pricing data."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, HttpUrl


ServiceCategory = Literal[
    "standard_inspection",
    "pre_listing_inspection",
    "new_construction",
    "radon_testing",
    "mold_testing",
    "termite_wdo",
    "sewer_scope",
    "pool_spa",
    "thermal_imaging",
    "well_water",
    "other",
]


class ServicePrice(BaseModel):
    """One priced service line item."""

    service_name: str
    category: ServiceCategory = "other"
    base_price: Optional[float] = Field(
        default=None,
        description="Flat price if the competitor lists a single number.",
    )
    price_min: Optional[float] = None
    price_max: Optional[float] = None
    unit: Optional[str] = Field(
        default=None,
        description="e.g. 'per sq ft', 'flat', 'starting at'.",
    )
    sqft_tier: Optional[str] = Field(
        default=None,
        description="Square footage tier if pricing is tiered (e.g. '2000-2500').",
    )
    notes: Optional[str] = None


class ExtractedPricing(BaseModel):
    """Structured output returned by the Claude extractor agent."""

    company_name: str
    services: list[ServicePrice] = Field(default_factory=list)
    source_url: str
    confidence: Literal["high", "medium", "low"] = "medium"
    notes: Optional[str] = Field(
        default=None,
        description="Free-text observations: bundles, promos, coverage zones, etc.",
    )


class Competitor(BaseModel):
    """Seed record for a Nashville-area inspector to track."""

    company_name: str
    website: HttpUrl
    pricing_pages: list[HttpUrl] = Field(
        default_factory=list,
        description="Explicit pricing/service URLs to fetch. If empty, the home page is used.",
    )
    pdf_urls: list[HttpUrl] = Field(default_factory=list)
    notes: Optional[str] = None


class Snapshot(BaseModel):
    """A weekly capture for one competitor."""

    competitor: str
    captured_at: datetime
    source_urls: list[str]
    pricing: ExtractedPricing
    raw_hash: str = Field(description="Stable hash of concatenated source content.")


class ServiceDiff(BaseModel):
    service_name: str
    category: ServiceCategory
    previous: Optional[ServicePrice] = None
    current: Optional[ServicePrice] = None
    change_type: Literal["added", "removed", "increased", "decreased", "changed", "unchanged"]
    pct_change: Optional[float] = None


class CompetitorDiff(BaseModel):
    competitor: str
    previous_captured_at: Optional[datetime]
    current_captured_at: datetime
    service_diffs: list[ServiceDiff] = Field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return any(d.change_type != "unchanged" for d in self.service_diffs)
