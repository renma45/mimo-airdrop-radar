# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-05-20

### Added
- Initial public release
- MiMo OpenAI-compatible client with `thinking_budget` support
- RSS ingestion (`feedparser`) with concurrent fetch
- Two-stage classifier: `mimo-flash` → `mimo-reasoning-pro` escalation on low confidence
- Static phishing pre-filter (zero token cost)
- Telegram card notifier with per-action emoji + risk band
- `mimo-radar scan` (one-shot) and `mimo-radar watch` (loop) CLI
- Pydantic-validated YAML config with `${ENV}` interpolation
- pytest suite with `respx` HTTP stubs (no live API needed)
- GitHub Actions CI on Python 3.10/3.11/3.12

### Pending
- Discord notifier
- X/Twitter ingestion via `xurl`
- Wallet eligibility check (sign-free, address-only)
- Self-hosted dashboard
