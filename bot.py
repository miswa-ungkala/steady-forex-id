"""Steady Forex ID -- a small, slow trend bot for predicted-forex-week-01.

Paper trading only, on predicted.gg. Four Kraken-listed majors
(EUR-USD, GBP-USD, AUD-USD, USD-CAD, asset_class "fx"), long or short,
sized so gross notional stays under 24% of equity and one pair under 10%.
The score is MPPM at gamma=10 over five forex days: variance is punished
hard and one liquidation floors the entry at -100, so this bot trades
small, rarely, and never with leverage worth the name.

Signal: EMA(9) vs EMA(21) on Kraken's public hourly candles, confirmed by
price vs EMA(21); conviction scaled by the EMA gap and halved when hourly
realised volatility is jumpy. Risk rails:
  * per-pair stop: flatten after a 0.35% adverse move from entry, then
    cool that pair down for six hours;
  * day stop: flatten everything at -0.4% equity on the UTC day;
  * churn caps: at most 10 orders a day, two hours between orders per
    pair (stops/flattens exempt), minimum rebalance 0.6% of equity, with
    a 12-hour heartbeat rebalance so a calm week still earns its fills
    (gate: at least 10 fx fills);
  * deadline: no new risk in the last 12 hours, flat two hours before
    the race ends (2027-01-04T22:00Z, the Monday 5pm New York cut).

Orders carry client_order_id "mf1.<commit8>.<n>" and are only sent when
RACE_COMMIT8 is set to the submitted commit's first 8 hex chars. Without
it (or with DRY_RUN=1) the bot reads prices/account and prints what it
would do, but sends nothing. The API key comes from CT_API_KEY in the
environment and is never written to disk or into this repository.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

API_BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KRAKEN_OHLC = "https://api.kraken.com/0/public/OHLC"
USER_AGENT = "steady-forex-id/1.0"
# predicted.gg symbol -> Kraken pair name for the public candle feed.
PAIRS = {
    "EUR-USD.KRAKEN": "EURUSD",
    "GBP-USD.KRAKEN": "GBPUSD",
    "AUD-USD.KRAKEN": "AUDUSD",
    "USD-CAD.KRAKEN": "USDCAD",
}
RACE_END = datetime(2027, 1, 4, 22, 0, tzinfo=timezone.utc)
FLATTEN_AT = RACE_END - timedelta(hours=2)
NO_NEW_RISK_AFTER = RACE_END - timedelta(hours=12)

MAX_GROSS_FRAC = 0.24
MAX_PAIR_FRAC = 0.10
STRONG_FRAC = 0.09
MEDIUM_FRAC = 0.05
STOP_MOVE = 0.0035
DAY_LOSS_FRAC = 0.004
MIN_TRADE_FRAC = 0.006
HEARTBEAT_MIN_FRAC = 0.003
MAX_ORDERS_PER_DAY = 10
PAIR_COOLDOWN_SEC = 2 * 60 * 60
STOP_COOLDOWN_SEC = 6 * 60 * 60
HEARTBEAT_AFTER_SEC = 12 * 60 * 60
COMMIT8_RE = re.compile(r"^[0-9a-f]{8}$")


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {msg}", flush=True)


def http_json(url: str, payload: Any = None, api_key: str = "",
              timeout: float = 30) -> Any:
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = Request(url, data=data, headers=headers,
                  method="POST" if payload is not None else "GET")
    try:
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except HTTPError as exc:
        raise RuntimeError(
            f"HTTP {exc.code} {url}: {exc.read().decode(errors='replace')[:300]}") from exc


def ema(values: list[float], span: int) -> float:
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


@dataclass
class Market:
    symbol: str
    price: float
    signal: int            # -1 short, 0 flat, +1 long
    strength: float        # 0..1 after volatility scaling


def read_market(symbol: str) -> Market | None:
    """Price + hourly EMA trend for one pair from Kraken's public feed."""
    url = f"{KRAKEN_OHLC}?pair={PAIRS[symbol]}&interval=60"
    doc = http_json(url, timeout=15)
    if doc.get("error"):
        raise RuntimeError(f"kraken {symbol}: {doc['error']}")
    series = next(v for k, v in doc["result"].items() if k != "last")
    closes = [float(c[4]) for c in series if float(c[4]) > 0]
    if len(closes) < 40:
        return None
    closes = closes[-120:]
    price = closes[-1]
    fast, slow = ema(closes, 9), ema(closes, 21)
    gap = (fast - slow) / slow
    rets = [math.log(b / a) for a, b in zip(closes[-25:], closes[-24:])]
    mean = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets))
    # Hourly FX: a gap under 0.04% is noise; full strength near 0.25%.
    strength = min(1.0, max(0.0, (abs(gap) - 0.0004) / 0.0021))
    if vol > 0.0012:                     # jumpy tape: halve conviction
        strength *= 0.5
    signal = 0
    if gap > 0.0004 and price > slow:
        signal = 1
    elif gap < -0.0004 and price < slow:
        signal = -1
    return Market(symbol, price, signal, strength)


def usd_per_unit(symbol: str, price: float) -> float:
    """Dollar value of one unit of base currency at the pair price."""
    return 1.0 if symbol.startswith("USD-") else price


@dataclass
class State:
    seq: int = 0
    day: str = ""
    day_start_equity: float = 0.0
    halted_day: str = ""
    orders_today: int = 0
    last_order_at: dict[str, float] = field(default_factory=dict)
    last_any_order_at: float = 0.0
    cooldown_until: dict[str, float] = field(default_factory=dict)
    entry_price: dict[str, float] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "State":
        if path.exists():
            try:
                raw = json.loads(path.read_text())
                return cls(**{k: raw[k] for k in cls.__dataclass_fields__ if k in raw})
            except (ValueError, TypeError):
                log("state file unreadable, starting fresh")
        return cls(seq=int(time.time()))

    def save(self, path: Path) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.__dict__, indent=2))
        tmp.replace(path)


class Bot:
    def __init__(self) -> None:
        self.api_key = os.environ.get("CT_API_KEY", "").strip()
        commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
        self.commit8 = commit8 if COMMIT8_RE.match(commit8) else ""
        self.live = bool(self.api_key and self.commit8
                         and os.environ.get("DRY_RUN", "") != "1")
        self.state_path = Path(os.environ.get(
            "BOT_STATE", Path(__file__).with_name("bot-state.json")))
        self.state = State.load(self.state_path)

    def account(self) -> tuple[float, dict[str, float]]:
        if not self.api_key:
            return 100_000.0, {}
        acct = http_json(f"{API_BASE}/v1/account", api_key=self.api_key)
        equity = float(acct.get("equity") or 0)
        pos_doc = http_json(f"{API_BASE}/v1/positions", api_key=self.api_key)
        positions = {str(i["symbol"]): float(i.get("qty") or 0)
                     for i in pos_doc.get("items", [])}
        return equity, positions

    def place(self, symbol: str, side: str, qty: float, notional: float,
              equity: float, why: str) -> bool:
        if qty <= 0 or notional <= 0:
            return False
        if notional > 0.24 * equity:      # venue cap: one order <= 25% equity
            qty *= (0.24 * equity) / notional
            notional = 0.24 * equity
        qty_text = f"{qty:.4f}".rstrip("0").rstrip(".")
        self.state.seq += 1
        tag = f"mf1.{self.commit8}.{self.state.seq}" if self.commit8 else "(dry)"
        desc = f"{side} {qty_text} {symbol} (~${notional:,.0f}) {why} id={tag}"
        if not self.live:
            log(f"DRY would {desc}")
            return False
        order = {"client_order_id": tag, "symbol": symbol, "asset_class": "fx",
                 "side": side, "type": "market", "qty": qty_text,
                 "time_in_force": "gtc"}
        try:
            resp = http_json(f"{API_BASE}/v1/orders", order, api_key=self.api_key)
        except (RuntimeError, OSError) as exc:
            log(f"order refused {desc}: {exc}")
            return False
        status = (resp.get("order") or {}).get("status", "accepted")
        log(f"{desc} -> {status}")
        now = time.time()
        self.state.orders_today += 1
        self.state.last_order_at[symbol] = now
        self.state.last_any_order_at = now
        return True

    def move_to(self, market: Market, current_qty: float,
                target_notional: float, equity: float, why: str) -> bool:
        unit = usd_per_unit(market.symbol, market.price)
        target_qty = target_notional / unit
        delta = target_qty - current_qty
        if abs(delta * unit) < HEARTBEAT_MIN_FRAC * equity:
            return False
        side = "buy" if delta > 0 else "sell"
        if self.place(market.symbol, side, abs(delta), abs(delta * unit),
                      equity, why):
            if abs(target_qty) < 1e-9:
                self.state.entry_price.pop(market.symbol, None)
            else:
                self.state.entry_price[market.symbol] = market.price
            return True
        return False

    def tick(self) -> None:
        now = datetime.now(timezone.utc)
        equity, positions = self.account()
        if equity <= 0:
            log("equity unavailable, skipping tick")
            return
        today = now.date().isoformat()
        if self.state.day != today:
            self.state.day, self.state.day_start_equity = today, equity
            self.state.orders_today = 0
        markets: dict[str, Market] = {}
        for symbol in PAIRS:
            try:
                m = read_market(symbol)
            except (RuntimeError, OSError, ValueError, KeyError,
                    StopIteration) as exc:
                log(f"{symbol} price read failed: {exc}")
                m = None
            if m:
                markets[symbol] = m
        held = {s: q for s, q in positions.items() if abs(q) > 1e-12}
        log(f"equity=${equity:,.2f} live={self.live} held={held or 'flat'} " +
            " ".join(f"{s.split('.')[0]} sig={m.signal:+d} str={m.strength:.2f} "
                     f"px={m.price:.5f}" for s, m in markets.items()))

        flatten_reason = ""
        if now >= FLATTEN_AT:
            flatten_reason = "deadline flatten"
        elif self.state.halted_day == today:
            flatten_reason = "day-loss halt"
        elif equity <= self.state.day_start_equity * (1 - DAY_LOSS_FRAC):
            flatten_reason = f"day loss -{DAY_LOSS_FRAC:.1%} hit"
            self.state.halted_day = today
        if flatten_reason:
            for symbol, qty in held.items():
                m = markets.get(symbol)
                if m:
                    self.move_to(m, qty, 0.0, equity, flatten_reason)
            self.state.save(self.state_path)
            return

        stopped: set[str] = set()
        for symbol, qty in held.items():
            m = markets.get(symbol)
            entry = self.state.entry_price.get(symbol)
            if not m:
                continue
            if not entry:
                self.state.entry_price[symbol] = m.price
                continue
            adverse = (entry - m.price) / entry if qty > 0 \
                else (m.price - entry) / entry
            if adverse >= STOP_MOVE:
                if self.move_to(m, qty, 0.0, equity,
                                f"stop {adverse:.2%} adverse"):
                    self.state.cooldown_until[symbol] = \
                        time.time() + STOP_COOLDOWN_SEC
                    stopped.add(symbol)

        if now >= NO_NEW_RISK_AFTER:
            log("inside final 12h: holding only, no new risk")
            self.state.save(self.state_path)
            return

        targets: dict[str, float] = {}
        for symbol, m in markets.items():
            if symbol in stopped or \
                    time.time() < self.state.cooldown_until.get(symbol, 0):
                targets[symbol] = 0.0
            elif m.signal == 0 or m.strength <= 0:
                targets[symbol] = 0.0
            else:
                frac = MEDIUM_FRAC + (STRONG_FRAC - MEDIUM_FRAC) * m.strength
                targets[symbol] = m.signal * min(frac, MAX_PAIR_FRAC) * equity
        gross = sum(abs(v) for v in targets.values())
        cap = MAX_GROSS_FRAC * equity
        if gross > cap:
            targets = {s: v * cap / gross for s, v in targets.items()}

        heartbeat = (time.time() - self.state.last_any_order_at
                     > HEARTBEAT_AFTER_SEC and self.state.last_any_order_at > 0)
        for symbol, m in markets.items():
            if self.state.orders_today >= MAX_ORDERS_PER_DAY:
                log("daily order cap reached")
                break
            unit = usd_per_unit(symbol, m.price)
            current_notional = positions.get(symbol, 0.0) * unit
            delta = targets[symbol] - current_notional
            closing = abs(targets[symbol]) < 1e-9 and abs(current_notional) > 0
            flipping = current_notional * targets[symbol] < 0
            min_trade = (HEARTBEAT_MIN_FRAC if heartbeat
                         else MIN_TRADE_FRAC) * equity
            if not (closing or flipping) and abs(delta) < min_trade:
                continue
            last = self.state.last_order_at.get(symbol, 0)
            if not closing and time.time() - last < PAIR_COOLDOWN_SEC:
                continue
            why = "heartbeat rebalance" if heartbeat and \
                abs(delta) < MIN_TRADE_FRAC * equity \
                else f"target ${targets[symbol]:,.0f}"
            self.move_to(m, positions.get(symbol, 0.0), targets[symbol],
                         equity, why)
        self.state.save(self.state_path)


def main() -> int:
    bot = Bot()
    poll = max(120, int(os.environ.get("POLL_INTERVAL_SEC", "600")))
    log(f"Steady Forex ID starting: live={bot.live} "
        f"commit8={bot.commit8 or 'unset (dry run)'} poll={poll}s")
    while True:
        try:
            bot.tick()
        except Exception as exc:  # keep the loop alive through venue hiccups
            log(f"tick error: {exc}")
        if os.environ.get("ONCE") == "1" or datetime.now(timezone.utc) >= RACE_END:
            return 0
        time.sleep(poll)


if __name__ == "__main__":
    sys.exit(main())
