"""Source ingestion: pulls items from configured sources into a normalized stream."""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import datetime, timezone

import feedparser  # type: ignore[import-untyped]
import httpx
from pydantic import HttpUrl

from .config import SourceConfig
from .models import Item


async def ingest(sources: list[SourceConfig]) -> list[Item]:
    """Fetch items from all configured sources concurrently."""
    coros = [_ingest_one(s) for s in sources]
    results = await asyncio.gather(*coros, return_exceptions=True)
    items: list[Item] = []
    for r in results:
        if isinstance(r, BaseException):
            # Soft-fail per source; one bad RSS shouldn't kill the run.
            continue
        items.extend(r)
    return items


async def _ingest_one(s: SourceConfig) -> list[Item]:
    if s.kind == "rss":
        return await _ingest_rss(s)
    if s.kind in ("x_user", "x_search"):
        return await _ingest_x_stub(s)
    return []


async def _ingest_rss(s: SourceConfig) -> list[Item]:
    if not s.url:
        return []
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(s.url)
        r.raise_for_status()
    parsed = feedparser.parse(r.text)
    items: list[Item] = []
    name = s.name or parsed.feed.get("title", s.url)
    for entry in parsed.entries[:50]:
        title = entry.get("title", "").strip()
        link = entry.get("link", "").strip()
        if not title or not link:
            continue
        body = entry.get("summary", "") or entry.get("description", "")
        items.append(
            Item(
                source=name,
                fetched_at=datetime.now(timezone.utc),
                title=title,
                body=body[:4000],
                url=HttpUrl(link),
                raw={"id": entry.get("id"), "published": entry.get("published")},
            )
        )
    return items


async def _ingest_x_stub(s: SourceConfig) -> list[Item]:
    """X/Twitter ingestion placeholder.

    The free X API tier is too restrictive to be useful here. In production
    we use the `xurl` skill (residential auth) or a paid scraping endpoint.
    For the open-source release this is left as a stub so the rest of the
    pipeline is exercisable end-to-end without auth.
    """
    return []


def dedupe(items: Iterable[Item]) -> list[Item]:
    seen: set[str] = set()
    out: list[Item] = []
    for it in items:
        fp = it.fingerprint()
        if fp in seen:
            continue
        seen.add(fp)
        out.append(it)
    return out
