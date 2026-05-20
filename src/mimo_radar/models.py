"""Pydantic models for items, verdicts, and config."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class ActionType(str, Enum):
    FREE_MINT = "free_mint"
    PAID_MINT = "paid_mint"
    AIRDROP_RETROACTIVE = "airdrop_retroactive"
    AIRDROP_POINTS = "airdrop_points"
    AIRDROP_QUEST = "airdrop_quest"
    PRESALE = "presale"
    PHISHING = "phishing"
    NEWS = "news"
    UNKNOWN = "unknown"


class Verdict(str, Enum):
    HIT = "hit"
    SKIP = "skip"
    NEEDS_REVIEW = "needs_review"


class Item(BaseModel):
    """A normalized inbound item from any source."""

    source: str
    fetched_at: datetime
    title: str
    body: str = ""
    url: HttpUrl
    chain_hint: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    def fingerprint(self) -> str:
        """Stable id for dedup across runs."""
        import hashlib

        return hashlib.sha1(f"{self.source}|{self.url}".encode()).hexdigest()[:16]


class Classification(BaseModel):
    """The structured verdict MiMo returns for an item."""

    verdict: Verdict
    confidence: float = Field(ge=0.0, le=1.0)
    action_type: ActionType
    summary: str
    risk_flags: list[str] = Field(default_factory=list)
    risk_score: float = Field(ge=0.0, le=1.0)
    chain: str | None = None
    contract_address: str | None = None
    deadline_iso: str | None = None
    reasoning: str | None = None
    used_model: str = ""
    tokens_used: int = 0


class ProcessedItem(BaseModel):
    """An item plus its classification, ready for notify."""

    item: Item
    classification: Classification
