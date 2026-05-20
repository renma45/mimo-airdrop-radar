"""End-to-end runner: ingest → classify → notify."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

from .classifier import classify
from .config import AppConfig
from .ingest import dedupe, ingest
from .mimo_client import MimoClient
from .models import Item, ProcessedItem, Verdict
from .notify import notify_telegram

log = logging.getLogger(__name__)


@dataclass
class RunReport:
    sources: int
    items: int
    hits: int
    needs_review: int
    skips: int
    tokens_used: int
    elapsed_seconds: float
    notified: int


async def run_once(cfg: AppConfig) -> RunReport:
    t0 = time.monotonic()

    items = await ingest(cfg.sources)
    items = dedupe(items)
    log.info("ingested %d unique items from %d sources", len(items), len(cfg.sources))

    processed: list[ProcessedItem] = []
    async with MimoClient(
        api_key=cfg.mimo.api_key,
        base_url=cfg.mimo.base_url,
        timeout=cfg.mimo.timeout_seconds,
    ) as client:
        # Bound concurrency so we don't slam the MiMo API on first run.
        sem = asyncio.Semaphore(8)

        async def _classify(item: Item) -> ProcessedItem:
            async with sem:
                return await classify(client, cfg.mimo, cfg.filter, item)

        processed = await asyncio.gather(*[_classify(i) for i in items])

    # Apply min_confidence floor: low-confidence hits drop to needs_review.
    filtered: list[ProcessedItem] = []
    for p in processed:
        c = p.classification
        if c.verdict == Verdict.HIT and c.confidence < cfg.filter.min_confidence:
            c.verdict = Verdict.NEEDS_REVIEW
        if c.chain and c.chain in cfg.filter.exclude_chains:
            continue
        filtered.append(p)

    hits = sum(1 for p in filtered if p.classification.verdict == Verdict.HIT)
    review = sum(1 for p in filtered if p.classification.verdict == Verdict.NEEDS_REVIEW)
    skips = sum(1 for p in filtered if p.classification.verdict == Verdict.SKIP)
    tokens = sum(p.classification.tokens_used for p in filtered)

    notified = 0
    if cfg.notify.telegram is not None:
        notified = await notify_telegram(cfg.notify.telegram, filtered)

    return RunReport(
        sources=len(cfg.sources),
        items=len(filtered),
        hits=hits,
        needs_review=review,
        skips=skips,
        tokens_used=tokens,
        elapsed_seconds=time.monotonic() - t0,
        notified=notified,
    )
