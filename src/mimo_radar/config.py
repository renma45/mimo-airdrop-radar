"""Configuration loader. YAML + env var interpolation."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel, Field


class MimoConfig(BaseModel):
    api_key: str
    base_url: str = "https://api.xiaomimimo.com/v1"
    fast_model: str = "mimo-flash"
    reasoning_model: str = "mimo-reasoning-pro"
    thinking_budget: int = 2048
    timeout_seconds: float = 30.0


class SourceConfig(BaseModel):
    kind: str  # "rss" | "x_user" | "x_search"
    url: str | None = None
    handle: str | None = None
    query: str | None = None
    lookback: str = "4h"
    name: str | None = None


class FilterConfig(BaseModel):
    min_confidence: float = 0.55
    exclude_chains: list[str] = Field(default_factory=list)
    max_value_eth: float = 0.005


class TelegramConfig(BaseModel):
    bot_token: str
    chat_id: str


class DigestConfig(BaseModel):
    every: str = "6h"
    include_misses: bool = False


class NotifyConfig(BaseModel):
    telegram: TelegramConfig | None = None
    digest: DigestConfig = Field(default_factory=DigestConfig)


class OnchainConfig(BaseModel):
    alchemy_api_key: str | None = None


class AppConfig(BaseModel):
    mimo: MimoConfig
    sources: list[SourceConfig]
    filter: FilterConfig = Field(default_factory=FilterConfig)
    notify: NotifyConfig = Field(default_factory=NotifyConfig)
    onchain: OnchainConfig = Field(default_factory=OnchainConfig)


_ENV_RE = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)\}")


def _interpolate(obj: Any) -> Any:
    if isinstance(obj, str):
        return _ENV_RE.sub(lambda m: os.environ.get(m.group(1), m.group(0)), obj)
    if isinstance(obj, list):
        return [_interpolate(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _interpolate(v) for k, v in obj.items()}
    return obj


def load_config(path: str | Path) -> AppConfig:
    text = Path(path).read_text()
    data = yaml.safe_load(text)
    data = _interpolate(data)
    return AppConfig.model_validate(data)
