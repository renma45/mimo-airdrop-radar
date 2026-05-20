"""Smoke test for the package import + dataclass roundtrips."""
from datetime import datetime, timezone

from mimo_radar import __version__
from mimo_radar.models import ActionType, Classification, Item, ProcessedItem, Verdict


def test_version():
    assert __version__ == "0.1.0"


def test_item_fingerprint_stable():
    a = Item(
        source="x", fetched_at=datetime.now(timezone.utc),
        title="hi", url="https://example.com/a",
    )
    b = Item(
        source="x", fetched_at=datetime.now(timezone.utc),
        title="hi (different fetched_at)", url="https://example.com/a",
    )
    c = Item(
        source="x", fetched_at=datetime.now(timezone.utc),
        title="hi", url="https://example.com/b",
    )
    assert a.fingerprint() == b.fingerprint()
    assert a.fingerprint() != c.fingerprint()


def test_processed_roundtrip():
    p = ProcessedItem(
        item=Item(
            source="rss",
            fetched_at=datetime.now(timezone.utc),
            title="V0 Punks free mint live",
            url="https://v0punks.xyz/mint",
        ),
        classification=Classification(
            verdict=Verdict.HIT,
            confidence=0.92,
            action_type=ActionType.FREE_MINT,
            summary="Free mint, 1 per wallet, FCFS",
            risk_flags=[],
            risk_score=0.05,
            chain="ethereum",
            used_model="mimo-flash",
            tokens_used=420,
        ),
    )
    j = p.model_dump_json()
    p2 = ProcessedItem.model_validate_json(j)
    assert p2.classification.verdict == Verdict.HIT
    assert p2.classification.action_type == ActionType.FREE_MINT
