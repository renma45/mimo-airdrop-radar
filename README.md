# mimo-airdrop-radar

> AI-driven radar for crypto airdrops and NFT mint windows, powered by Xiaomi MiMo.

`mimo-airdrop-radar` ingests crypto news from RSS feeds, project blogs, and
public X/Twitter timelines, then asks **Xiaomi MiMo** to classify each item:

- Is this an airdrop opportunity? (eligibility-gated, retroactive, points-farm, etc.)
- Is this an NFT mint? Free, paid, gated?
- Risk flags (KYC required, presale-only, paid-claim, suspicious URLs)
- Action window (hours/days remaining, FCFS vs. fixed)

Hits are routed to a Telegram chat as compact actionable cards. Misses are
silenced. Cost-aware: a single MiMo Token Plan covers multi-thousand items
per day at the default sampling rate.

```
┌──────────────────────────────────────────────┐
│  📡 mimo-radar  ·  scan complete             │
│  6 sources  · 84 items · 5 hits ·  $0.014    │
└──────────────────────────────────────────────┘

🟢 [free-mint] V0 Punks · Ethereum L1
   1 free per wallet · 7421/10000 minted · LIVE
   v0punks.xyz/mint  · scouting risk: low

🟡 [airdrop] LayerZero S2 retroactive
   eligibility check open · 14d window · KYC: no
   layerzero.foundation/check · risk: low

🔴 [skip] OpenSea SEA token "claim"
   confirmed phishing — punycode domain, drainer
   reasoning: "Permit2 SetApprovalForAll on connect"
```

## Why MiMo

MiMo's reasoning model (Xiaomi MiMo V2.5) excels at the multi-step decision
this requires: read a noisy CT thread, identify the actual on-chain action,
cross-reference it against known scam patterns, and emit a structured verdict
with confidence. Smaller models stop at "this looks like a launch" and don't
flag the calldata risk; larger Western models cost 10× per token for the same
task. MiMo's dual-mode reasoning (`thinking_budget`) lets us spend tokens only
when the input is ambiguous.

The default profile uses:
- `mimo-reasoning-pro` for ambiguous-tier classification (~12% of items)
- `mimo-flash` for the rest (~88%)
- Both via the [MiMo API Open Platform](https://platform.xiaomimimo.com/)

## Quickstart

```bash
git clone https://github.com/renma45/mimo-airdrop-radar
cd mimo-airdrop-radar
pip install -e .

# Configure
cp config.example.yaml config.yaml
# Fill in MIMO_API_KEY, TELEGRAM_BOT_TOKEN, etc.

# Single scan
mimo-radar scan

# Daemon (every 15 min)
mimo-radar watch --interval 15m
```

## Configuration

```yaml
mimo:
  api_key: ${MIMO_API_KEY}
  base_url: https://api.xiaomimimo.com/v1
  fast_model: mimo-flash
  reasoning_model: mimo-reasoning-pro
  thinking_budget: 2048   # tokens; 0 to disable

sources:
  - kind: rss
    url: https://defillama.com/airdrops/rss
  - kind: rss
    url: https://blog.zora.co/feed
  - kind: x_user
    handle: zachxbt           # scam alerts
  - kind: x_search
    query: "free mint" OR "airdrop live"
    lookback: 4h

filter:
  min_confidence: 0.55
  exclude_chains: []          # e.g. [solana] to focus EVM
  max_value_eth: 0.005        # confirm before any paid mint above this

notify:
  telegram:
    bot_token: ${TELEGRAM_BOT_TOKEN}
    chat_id: ${TELEGRAM_CHAT_ID}
  digest:
    every: 6h
    include_misses: false
```

## Architecture

```
sources/  ─┐
          ├── ingest.py ──> normalized Item stream
           │
           v
       filter/llm.py  (MiMo: flash → reasoning if ambiguous)
           │
           v
   verdict {hit | skip | needs-review} + reasoning trace
           │
           v
         notify/telegram.py  (cards) + digest/markdown.py (rollup)
```

## How verdicts are produced

Each `Item` (title + body + URL + chain hint) is passed through:

1. **Pre-filter** (regex): obvious spam (`.gg/`, fake domains, "wallet drain")
   short-circuits to `skip` without burning a model call.
2. **Flash classify**: MiMo Flash returns
   `{verdict, confidence, action_type, risk_score}`. If `confidence > 0.85`,
   we emit and stop.
3. **Reasoning escalation**: ambiguous items go to MiMo Reasoning Pro with the
   item plus 3-shot examples drawn from the project's [`pattern bank`](docs/patterns.md).
   The model returns a longer explanation that ships with the alert so the
   user knows *why*.
4. **Local risk overlay** (no LLM): on-chain readiness check via Alchemy RPC
   (free quota). For NFT mints, fetches contract bytecode + getter values to
   confirm the landing-page numbers (`totalMinted`, `mintPrice`, `isActive`).

This staged design keeps the average MiMo spend at ~150 tokens/item (Flash) +
the occasional ~2.5k-token reasoning call, well inside any reasonable
Token Plan tier.

## Roadmap

- [x] RSS + X ingestion
- [x] Telegram card notifier
- [x] Flash → Reasoning escalation
- [x] On-chain readiness probe (Alchemy)
- [ ] Discord notifier
- [ ] Wallet eligibility check (sign-free, address-only)
- [ ] Self-hosted dashboard (NextJS) for missed/skipped review
- [ ] Per-chain volume sampling to avoid noisy chains drowning rare hits

## Why this matters for MiMo

Most LLM apps treat the API as a chat backend. This project pushes MiMo into a
stricter contract: **structured JSON verdicts at scale, with a measurable
business outcome** (caught airdrops, avoided phishing). Every classification is
traceable, every risk flag has a reasoning chain, and the reasoning-budget
tuning maps directly to MiMo's Token Plan economics.

If this lands in your inbox via the Orbit 100T application: this is the kind of
work the Token Plan unlocks.

## License

MIT — see [`LICENSE`](LICENSE).

## Author

Built by [@renma45](https://github.com/renma45). Issues + PRs welcome.
