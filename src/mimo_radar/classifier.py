"""Two-stage MiMo classifier: fast pre-filter, reasoning escalation."""
from __future__ import annotations

import json
import logging
from typing import Any

from .config import FilterConfig, MimoConfig
from .mimo_client import MimoClient, MimoError
from .models import ActionType, Classification, Item, ProcessedItem, Verdict

log = logging.getLogger(__name__)

# Plain-text patterns we trust without spending a model token on.
_OBVIOUS_PHISH_PATTERNS = (
    "wallet drainer",
    "set approval for all",
    "permit2 sign",
    "claim airdrop now",  # too generic, often phish
)

_SYSTEM_PROMPT = """You are a crypto-airdrop and NFT-mint risk classifier.
Given a news/blog/post item, return a strict JSON object describing whether
this represents a real, actionable airdrop or mint window for an end user.

Return ONLY a JSON object with these fields:
- verdict: "hit" | "skip" | "needs_review"
- confidence: float 0..1
- action_type: "free_mint" | "paid_mint" | "airdrop_retroactive" |
   "airdrop_points" | "airdrop_quest" | "presale" | "phishing" | "news" |
   "unknown"
- summary: <= 200 chars, plain English
- risk_flags: list of short tags (e.g. ["kyc_required", "permit2", "fake_domain"])
- risk_score: float 0..1 where 1 = drainer/phish
- chain: ethereum|base|arbitrum|optimism|polygon|solana|other or null
- contract_address: 0x... if obvious, else null
- deadline_iso: ISO8601 if a deadline is mentioned, else null

Be conservative. If the item is just news ("X raised Y") classify as
verdict=skip, action_type=news. Never invent contract addresses.
"""


def _build_user_prompt(item: Item) -> str:
    return (
        f"SOURCE: {item.source}\n"
        f"URL: {item.url}\n"
        f"TITLE: {item.title}\n"
        f"BODY:\n{item.body[:3000]}\n"
        f"\nReturn the JSON object now."
    )


def _quick_phish_check(item: Item) -> Classification | None:
    text = f"{item.title}\n{item.body}".lower()
    if any(p in text for p in _OBVIOUS_PHISH_PATTERNS):
        return Classification(
            verdict=Verdict.SKIP,
            confidence=0.99,
            action_type=ActionType.PHISHING,
            summary="Static pattern matched a known drainer signature.",
            risk_flags=["static_phish_pattern"],
            risk_score=1.0,
            used_model="prefilter",
            tokens_used=0,
        )
    return None


async def classify(
    client: MimoClient,
    cfg: MimoConfig,
    flt: FilterConfig,
    item: Item,
) -> ProcessedItem:
    pre = _quick_phish_check(item)
    if pre is not None:
        return ProcessedItem(item=item, classification=pre)

    # Stage 1: fast model
    fast = await _classify_one(client, cfg.fast_model, item, thinking_budget=None)

    if fast.confidence >= 0.85 or fast.verdict == Verdict.SKIP:
        return ProcessedItem(item=item, classification=fast)

    # Stage 2: reasoning escalation
    log.debug("escalating item %s to %s (fast confidence=%.2f)", item.fingerprint(),
              cfg.reasoning_model, fast.confidence)
    deep = await _classify_one(
        client, cfg.reasoning_model, item, thinking_budget=cfg.thinking_budget
    )
    deep.tokens_used += fast.tokens_used  # bill the user for both calls
    return ProcessedItem(item=item, classification=deep)


async def _classify_one(
    client: MimoClient,
    model: str,
    item: Item,
    thinking_budget: int | None,
) -> Classification:
    resp = await client.chat(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(item)},
        ],
        temperature=0.0,
        max_tokens=600,
        thinking_budget=thinking_budget,
        response_format={"type": "json_object"},
    )
    try:
        data = MimoClient.extract_json(resp)
    except (MimoError, json.JSONDecodeError):
        # Model misbehaved — treat as needs-review so user can inspect.
        return Classification(
            verdict=Verdict.NEEDS_REVIEW,
            confidence=0.0,
            action_type=ActionType.UNKNOWN,
            summary="MiMo returned malformed JSON; manual review.",
            risk_score=0.5,
            used_model=model,
            tokens_used=MimoClient.tokens_used(resp),
        )

    return Classification(
        verdict=_coerce_verdict(data.get("verdict")),
        confidence=float(data.get("confidence", 0.0)),
        action_type=_coerce_action(data.get("action_type")),
        summary=str(data.get("summary", ""))[:240],
        risk_flags=list(data.get("risk_flags", [])),
        risk_score=float(data.get("risk_score", 0.0)),
        chain=data.get("chain"),
        contract_address=data.get("contract_address"),
        deadline_iso=data.get("deadline_iso"),
        reasoning=str(data.get("reasoning", ""))[:600] or None,
        used_model=model,
        tokens_used=MimoClient.tokens_used(resp),
    )


def _coerce_verdict(v: Any) -> Verdict:
    try:
        return Verdict(v)
    except (ValueError, TypeError):
        return Verdict.NEEDS_REVIEW


def _coerce_action(a: Any) -> ActionType:
    try:
        return ActionType(a)
    except (ValueError, TypeError):
        return ActionType.UNKNOWN
