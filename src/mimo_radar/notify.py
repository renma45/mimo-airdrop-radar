"""Telegram notifier — sends compact action cards for hits."""
from __future__ import annotations

import logging

import httpx

from .config import TelegramConfig
from .models import ActionType, ProcessedItem, Verdict

log = logging.getLogger(__name__)

_EMOJI = {
    ActionType.FREE_MINT: "🟢",
    ActionType.PAID_MINT: "🟡",
    ActionType.AIRDROP_RETROACTIVE: "🪂",
    ActionType.AIRDROP_POINTS: "🎯",
    ActionType.AIRDROP_QUEST: "🧭",
    ActionType.PRESALE: "🔵",
    ActionType.PHISHING: "🚨",
    ActionType.NEWS: "📰",
    ActionType.UNKNOWN: "❓",
}


def format_card(p: ProcessedItem) -> str:
    c = p.classification
    emoji = _EMOJI.get(c.action_type, "•")
    risk_bar = "low" if c.risk_score < 0.3 else "medium" if c.risk_score < 0.7 else "high"
    chain_line = f"chain: {c.chain}\n" if c.chain else ""
    deadline_line = f"deadline: {c.deadline_iso}\n" if c.deadline_iso else ""
    flags_line = (
        f"flags: {', '.join(c.risk_flags)}\n" if c.risk_flags else ""
    )
    contract_line = (
        f"contract: `{c.contract_address}`\n" if c.contract_address else ""
    )
    reasoning = f"\n_reasoning:_ {c.reasoning}" if c.reasoning else ""

    return (
        f"{emoji} *{c.action_type.value}* — confidence {c.confidence:.0%}\n"
        f"*{p.item.title}*\n"
        f"{c.summary}\n\n"
        f"{chain_line}{contract_line}{deadline_line}{flags_line}"
        f"risk: {risk_bar} ({c.risk_score:.2f})\n"
        f"[open]({p.item.url})  ·  via {p.item.source}"
        f"{reasoning}"
    )


async def notify_telegram(cfg: TelegramConfig, processed: list[ProcessedItem]) -> int:
    """Send each HIT (and high-risk skips) as a card. Returns count sent."""
    if not cfg.bot_token or not cfg.chat_id:
        log.warning("telegram not configured; skipping")
        return 0

    sent = 0
    async with httpx.AsyncClient(timeout=15) as client:
        for p in processed:
            c = p.classification
            should_send = (
                c.verdict == Verdict.HIT
                or (c.verdict == Verdict.SKIP and c.action_type == ActionType.PHISHING and c.risk_score >= 0.85)
                or c.verdict == Verdict.NEEDS_REVIEW
            )
            if not should_send:
                continue
            msg = format_card(p)
            r = await client.post(
                f"https://api.telegram.org/bot{cfg.bot_token}/sendMessage",
                json={
                    "chat_id": cfg.chat_id,
                    "text": msg,
                    "parse_mode": "Markdown",
                    "disable_web_page_preview": False,
                },
            )
            if r.status_code == 200:
                sent += 1
            else:
                log.warning("telegram send failed: %s %s", r.status_code, r.text[:200])
    return sent
