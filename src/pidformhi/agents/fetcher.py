"""Fetcher agent: retrieves HTML and PDF content from competitor sites."""

from __future__ import annotations

import asyncio
import io
import logging
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from ..models import Competitor

logger = logging.getLogger("pidformhi.fetcher")


PRICING_HINT_KEYWORDS = (
    "pricing",
    "price",
    "fees",
    "rates",
    "cost",
    "services",
    "inspection-services",
    "schedule",
)


@dataclass
class FetchedSource:
    url: str
    content_type: str
    text: str


@dataclass
class FetchResult:
    competitor: str
    sources: list[FetchedSource] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def combined_text(self) -> str:
        return "\n\n---\n\n".join(
            f"[SOURCE: {s.url}]\n{s.text}" for s in self.sources
        )


class Fetcher:
    def __init__(self, timeout: float, user_agent: str, max_pages_per_site: int = 4):
        self.timeout = timeout
        self.user_agent = user_agent
        self.max_pages_per_site = max_pages_per_site

    async def fetch_competitor(self, competitor: Competitor) -> FetchResult:
        result = FetchResult(competitor=competitor.company_name)
        headers = {"User-Agent": self.user_agent, "Accept": "*/*"}
        async with httpx.AsyncClient(
            timeout=self.timeout, headers=headers, follow_redirects=True
        ) as client:
            explicit = [str(u) for u in competitor.pricing_pages]
            pdfs = [str(u) for u in competitor.pdf_urls]
            discovered: list[str] = []
            if not explicit and not pdfs:
                try:
                    home_html, home_url = await self._get_text(
                        client, str(competitor.website)
                    )
                    result.sources.append(
                        FetchedSource(
                            url=home_url,
                            content_type="text/html",
                            text=_html_to_text(home_html),
                        )
                    )
                    discovered = _discover_pricing_links(
                        home_html, home_url, self.max_pages_per_site
                    )
                except Exception as e:
                    result.errors.append(f"home fetch failed: {e}")

            for url in list(explicit) + discovered:
                try:
                    html, final_url = await self._get_text(client, url)
                    result.sources.append(
                        FetchedSource(
                            url=final_url,
                            content_type="text/html",
                            text=_html_to_text(html),
                        )
                    )
                except Exception as e:
                    result.errors.append(f"{url}: {e}")

            for url in pdfs:
                try:
                    data = await self._get_bytes(client, url)
                    result.sources.append(
                        FetchedSource(
                            url=url,
                            content_type="application/pdf",
                            text=_pdf_to_text(data),
                        )
                    )
                except Exception as e:
                    result.errors.append(f"{url}: {e}")

        logger.info(
            "fetched %s: %d sources, %d errors",
            competitor.company_name,
            len(result.sources),
            len(result.errors),
        )
        return result

    async def fetch_many(
        self, competitors: Iterable[Competitor], concurrency: int
    ) -> list[FetchResult]:
        sem = asyncio.Semaphore(concurrency)

        async def _one(c: Competitor) -> FetchResult:
            async with sem:
                try:
                    return await self.fetch_competitor(c)
                except Exception as e:
                    logger.exception("fetcher crashed on %s", c.company_name)
                    return FetchResult(
                        competitor=c.company_name, errors=[f"fatal: {e}"]
                    )

        return await asyncio.gather(*(_one(c) for c in competitors))

    async def _get_text(
        self, client: httpx.AsyncClient, url: str
    ) -> tuple[str, str]:
        r = await client.get(url)
        r.raise_for_status()
        return r.text, str(r.url)

    async def _get_bytes(self, client: httpx.AsyncClient, url: str) -> bytes:
        r = await client.get(url)
        r.raise_for_status()
        return r.content


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "svg"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def _pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(p.strip() for p in parts if p.strip())


def _discover_pricing_links(html: str, base_url: str, limit: int) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    base_host = urlparse(base_url).netloc
    found: list[str] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = (a.get_text() or "").lower()
        lower_href = href.lower()
        if not any(k in lower_href or k in text for k in PRICING_HINT_KEYWORDS):
            continue
        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if parsed.netloc and parsed.netloc != base_host:
            continue
        clean = absolute.split("#", 1)[0]
        if clean in seen or clean == base_url:
            continue
        seen.add(clean)
        found.append(clean)
        if len(found) >= limit:
            break
    return found
