"""Classifier unit test — uses respx to stub the MiMo HTTP client."""
from datetime import datetime, timezone

import httpx
import pytest
import respx

from mimo_radar.classifier import classify
from mimo_radar.config import FilterConfig, MimoConfig
from mimo_radar.mimo_client import MimoClient
from mimo_radar.models import ActionType, Item, Verdict


def _item(title: str, body: str = "") -> Item:
    return Item(
        source="test",
        fetched_at=datetime.now(timezone.utc),
        title=title,
        body=body,
        url="https://example.com/post",
    )


def _ok_response(payload: dict, tokens: int = 100) -> httpx.Response:
    import json as _json

    return httpx.Response(
        200,
        json={
            "id": "x",
            "model": "mimo-flash",
            "choices": [
                {"index": 0, "message": {"role": "assistant", "content": _json.dumps(payload)},
                 "finish_reason": "stop"}
            ],
            "usage": {"total_tokens": tokens},
        },
    )


@pytest.mark.asyncio
@respx.mock
async def test_classifier_high_confidence_skips_reasoning():
    cfg = MimoConfig(api_key="dummy")
    flt = FilterConfig()
    route = respx.post("https://api.xiaomimimo.com/v1/chat/completions").mock(
        return_value=_ok_response(
            {
                "verdict": "hit",
                "confidence": 0.95,
                "action_type": "free_mint",
                "summary": "free mint live",
                "risk_flags": [],
                "risk_score": 0.05,
                "chain": "base",
                "contract_address": None,
                "deadline_iso": None,
            }
        )
    )
    async with MimoClient(api_key="dummy") as client:
        result = await classify(client, cfg, flt, _item("Free mint"))
    assert route.call_count == 1  # no escalation
    assert result.classification.verdict == Verdict.HIT
    assert result.classification.action_type == ActionType.FREE_MINT


@pytest.mark.asyncio
@respx.mock
async def test_classifier_escalates_on_low_confidence():
    cfg = MimoConfig(api_key="dummy", thinking_budget=1024)
    flt = FilterConfig()
    responses = iter(
        [
            _ok_response(
                {
                    "verdict": "needs_review",
                    "confidence": 0.4,
                    "action_type": "unknown",
                    "summary": "unclear",
                    "risk_flags": [],
                    "risk_score": 0.3,
                },
                tokens=80,
            ),
            _ok_response(
                {
                    "verdict": "hit",
                    "confidence": 0.88,
                    "action_type": "airdrop_retroactive",
                    "summary": "retro drop",
                    "risk_flags": [],
                    "risk_score": 0.1,
                    "chain": "ethereum",
                },
                tokens=200,
            ),
        ]
    )

    def _resp(_request):
        return next(responses)

    respx.post("https://api.xiaomimimo.com/v1/chat/completions").mock(side_effect=_resp)

    async with MimoClient(api_key="dummy") as client:
        result = await classify(client, cfg, flt, _item("Maybe airdrop?"))
    assert result.classification.verdict == Verdict.HIT
    assert result.classification.action_type == ActionType.AIRDROP_RETROACTIVE
    # Tokens summed across both calls
    assert result.classification.tokens_used == 280


@pytest.mark.asyncio
@respx.mock
async def test_static_phish_prefilter_short_circuits():
    cfg = MimoConfig(api_key="dummy")
    flt = FilterConfig()
    route = respx.post("https://api.xiaomimimo.com/v1/chat/completions")
    async with MimoClient(api_key="dummy") as client:
        result = await classify(
            client,
            cfg,
            flt,
            _item("Free mint!", body="please sign Permit2 sign to claim"),
        )
    assert route.call_count == 0
    assert result.classification.action_type == ActionType.PHISHING
    assert result.classification.tokens_used == 0
