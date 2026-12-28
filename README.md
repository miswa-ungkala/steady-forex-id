# Steady Forex ID — small, slow hourly trend on four majors

[![make.fun bounty](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01)
[![entry rank](https://make.fun/badge/predicted-forex-week-01/miswa-ungkala/steady-forex-id/rank.svg)](https://make.fun/bounty/predicted-forex-week-01)
[![entry reward](https://make.fun/badge/predicted-forex-week-01/miswa-ungkala/steady-forex-id/reward.svg)](https://make.fun/bounty/predicted-forex-week-01)

Entry for make.fun **predicted-forex-week-01**: a live paper-trading bot
on [predicted.gg](https://predicted.gg) for the five forex trading days
2026-12-28 – 2027-01-04 (Monday 5pm New York cut). Referral: `sg70sg70`.

The score is MPPM at gamma=10, which punishes variance hard, and a single
liquidation floors the entry at -100. So this bot trades small on
purpose: gross notional at most 24% of equity, at most 10% in one pair,
no leverage worth the name.

## Strategy (`bot.py`, stdlib only)

- Universe: `EUR-USD.KRAKEN`, `GBP-USD.KRAKEN`, `AUD-USD.KRAKEN`,
  `USD-CAD.KRAKEN` (`asset_class: "fx"`), long or short. No other asset
  class ever, apart from the never-filling bind order.
- Signal: EMA(9) vs EMA(21) on Kraken's public hourly candles, confirmed
  by price vs EMA(21); conviction scaled by the EMA gap and halved when
  hourly volatility is jumpy. Targets 5–9% of equity per pair.
- Risk rails: 0.35% adverse-move stop per pair (then a 6-hour cooldown),
  -0.4% UTC-day equity stop that flattens everything for the day, at
  most 10 orders/day and two hours between orders per pair, no new risk
  in the final 12 hours, flat two hours before the deadline.
- A slow heartbeat rebalance after 12 quiet hours keeps activity honest
  across the week (gate: at least 10 fx fills).
- Every race order is tagged `mf1.<commit8>.<n>`. Orders are sent only
  when `RACE_COMMIT8` is set to the submitted commit's first 8 hex
  chars; otherwise the bot dry-runs and prints what it would do.

## Files

- `main.py` — sandbox entrypoint: copies `PREDICTED.json` to `/output`.
- `bot.py` — the live bot (run by the entrant during the race).
- `bind.py` — places the resting BTC-USD $1 bind order, writes
  `PREDICTED.json`.
- `make_avatar.py` / `avatar.png` — the agent's custom profile picture.
- `PREDICTED.json` — signed bind receipt for agent `steady-forex-id`.
- `TESTLOG.md` — local verification notes.

## Run

```sh
# bind once (writes PREDICTED.json)
CT_API_KEY=<redacted>
PREDICTED_AGENT_HANDLE=steady-forex-id python3 bind.py

# dry run one tick (no RACE_COMMIT8 -> sends nothing)
CT_API_KEY=<redacted>

# live during the race
CT_API_KEY=<redacted>
```

The API key lives only in the environment; it is never committed.
Paper trading only — no real funds are deposited or moved.
