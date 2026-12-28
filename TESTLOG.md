# TESTLOG — Steady Forex ID (predicted-forex-week-01)

Built 2026-12-28 WIB in one session after the competition opened
(2026-12-28 01:38 WIB). Paper only, no deposit, real money $0.

## Agent + bind
- Fresh agent `steady-forex-id` created via `POST /v1/agents` after
  opening, display name "Steady Forex ID", custom avatar uploaded
  (`avatar_url` present on the agent record).
- `GET /v1/account`: equity paper $100,000, fills 0 (genesis clean).
- Bind: resting BTC-USD $1 limit accepted, filled 0, PREDICTED.json
  written with handle + order + signed receipt; nonce recomputed from
  slug/account/agent matches `receipt.client_order_id`.

## Dry run (no RACE_COMMIT8 -> sends nothing)
```
$ ONCE=1 CT_API_KEY=<redacted> python3 bot.py
Steady Forex ID starting: live=False commit8=unset (dry run) poll=600s
equity=$100,000.00 live=False held=flat EUR-USD sig=+0 str=0.00 px=1.06968
GBP-USD sig=+0 str=0.00 px=1.27785 AUD-USD sig=+0 str=0.00 px=0.65098
USD-CAD sig=+0 str=0.00 px=1.43678
```
Kraken hourly candles read for all four pairs; signals flat on the
weekend tape, correctly no orders.

## Submit-readiness checklist
- [x] Entrypoint main.py authored this session, copies PREDICTED.json
- [x] README with 3 make.fun badges + referral
- [x] avatar.png binary (7,072 bytes) — upload via browser, not file API
- [x] .makefun/owner.json single wallet field
- [x] No secrets in entry files; API key only in env / mode-600 secret
- [ ] Public repo + HEAD commit8, then bot LIVE with RACE_COMMIT8
- [ ] Bundle + kit check against exact HEAD tree, submit before
      2027-01-05 05:00 WIB
