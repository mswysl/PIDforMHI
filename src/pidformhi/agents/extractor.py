"""Extractor agent: uses Claude to convert fetched content into structured pricing."""

from __future__ import annotations

import asyncio
import logging
from typing import Iterable

from anthropic import AsyncAnthropic

from ..models import Competitor, ExtractedPricing
from .fetcher import FetchResult

logger = logging.getLogger("pidformhi.extractor")


EXTRACTION_SYSTEM_PROMPT = """You are a pricing analyst helping a Nashville home
inspection firm understand its competitors. You will receive raw text scraped
from one competitor's website (and any PDFs they publish). Your job is to
extract a clean, structured list of priced services.

Rules:
1. Only include services the competitor explicitly lists prices for (flat fees,
   ranges, tiers, or "starting at"). Never invent or estimate numbers.
2. Map each service to one of these categories (choose the best fit, use
   "other" only when nothing matches):
   standard_inspection, pre_listing_inspection, new_construction,
   radon_testing, mold_testing, termite_wdo, sewer_scope, pool_spa,
   thermal_imaging, well_water, other.
3. If prices are tiered by square footage, emit one ServicePrice per tier and
   fill `sqft_tier` (e.g. "2000-2500"). Use `unit` for units like "per sq ft"
   or "starting at".
4. If the site lists a bundle or combo, capture it as a single service with
   `notes` describing what's included.
5. Set `confidence`:
   - "high" if prices are clearly listed with unambiguous service names.
   - "medium" if you had to infer a service name or category.
   - "low" if pricing text is vague, behind a quote form, or largely missing.
6. Use `notes` on the top-level `ExtractedPricing` for coverage area, promos,
   trip fees, and anything strategically interesting that isn't a per-service
   price.
7. If nothing priced is visible, return an empty `services` list and set
   confidence to "low" with a note explaining what you saw instead (e.g.
   "pricing hidden behind 'Get a Quote' form").
8. Never output commentary outside the structured schema.
""".strip()


class Extractor:
    def __init__(
        self,
        client: AsyncAnthropic,
        model: str = "claude-opus-4-7",
        max_tokens: int = 4096,
        max_input_chars: int = 80_000,
    ):
        self.client = client
        self.model = model
        self.max_tokens = max_tokens
        self.max_input_chars = max_input_chars

    async def extract(
        self, competitor: Competitor, fetch: FetchResult
    ) -> ExtractedPricing:
        if not fetch.sources:
            return ExtractedPricing(
                company_name=competitor.company_name,
                services=[],
                source_url=str(competitor.website),
                confidence="low",
                notes=f"no sources fetched; errors: {'; '.join(fetch.errors) or 'unknown'}",
            )

        raw = fetch.combined_text
        if len(raw) > self.max_input_chars:
            raw = raw[: self.max_input_chars] + "\n\n[TRUNCATED]"

        user_prompt = (
            f"Competitor: {competitor.company_name}\n"
            f"Primary website: {competitor.website}\n"
            f"Source pages fetched: {len(fetch.sources)}\n\n"
            f"=== SOURCE TEXT ===\n{raw}"
        )

        response = await self.client.messages.parse(
            model=self.model,
            max_tokens=self.max_tokens,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            system=[
                {
                    "type": "text",
                    "text": EXTRACTION_SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_prompt}],
            response_format=ExtractedPricing,
        )
        parsed: ExtractedPricing = response.parsed
        parsed.company_name = competitor.company_name
        if not parsed.source_url:
            parsed.source_url = str(competitor.website)
        return parsed

    async def extract_many(
        self,
        pairs: Iterable[tuple[Competitor, FetchResult]],
        concurrency: int,
    ) -> list[tuple[Competitor, ExtractedPricing | Exception]]:
        sem = asyncio.Semaphore(concurrency)

        async def _one(
            c: Competitor, f: FetchResult
        ) -> tuple[Competitor, ExtractedPricing | Exception]:
            async with sem:
                try:
                    result = await self.extract(c, f)
                    logger.info(
                        "extracted %s: %d services (confidence=%s)",
                        c.company_name,
                        len(result.services),
                        result.confidence,
                    )
                    return c, result
                except Exception as e:
                    logger.exception("extractor failed on %s", c.company_name)
                    return c, e

        return await asyncio.gather(*(_one(c, f) for c, f in pairs))
