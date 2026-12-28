"""Bind the Steady Forex ID agent to this make.fun entry by receipt.

Computes the deterministic nonce
  mf1: + base32(sha256("makefun predicted bind v1\\n<slug>\\n<account>\\n<agent>"))[:40]
(lowercase, unpadded RFC 4648), places one resting BTC-USD limit buy at $1
(qty 0.0001, gtc) carrying that nonce as client_order_id -- far below
touch, so it never fills and adds no out-of-class fill -- and writes
PREDICTED.json with {handle, order, receipt} beside this file.

Environment (never committed): CT_API_KEY, MAKEFUN_ACCOUNT_ID,
PREDICTED_AGENT_ID, PREDICTED_AGENT_HANDLE. Optional: COMPETITION_SLUG,
PREDICTED_API_URL, PREDICTED_OUT.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

USER_AGENT = "steady-forex-id/1.0"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    encoded = base64.b32encode(hashlib.sha256(preimage).digest()).decode()
    return "mf1:" + encoded.rstrip("=").lower()[:40]


def need(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"missing environment variable {name}")
    return value


def main() -> int:
    api_key = need("CT_API_KEY")
    account_id = need("MAKEFUN_ACCOUNT_ID")
    agent_id = need("PREDICTED_AGENT_ID")
    handle = need("PREDICTED_AGENT_HANDLE")
    slug = os.environ.get("COMPETITION_SLUG", "predicted-forex-week-01").strip()
    base = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
    out = Path(os.environ.get("PREDICTED_OUT",
                              Path(__file__).with_name("PREDICTED.json")))

    nonce = bind_nonce(slug, account_id, agent_id)
    order_request = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = Request(f"{base}/v1/orders", data=json.dumps(order_request).encode(),
                  method="POST",
                  headers={"Authorization": f"Bearer {api_key}",
                           "Content-Type": "application/json",
                           "User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=30) as resp:
            accepted = json.loads(resp.read().decode())
    except HTTPError as exc:
        print(f"bind order refused: HTTP {exc.code} "
              f"{exc.read().decode(errors='replace')[:300]}", file=sys.stderr)
        return 1
    order, receipt = accepted.get("order"), accepted.get("receipt")
    if not isinstance(order, dict) or not isinstance(receipt, dict):
        print(f"unexpected response shape: {list(accepted)}", file=sys.stderr)
        return 1
    if order.get("client_order_id") != nonce:
        print("receipt nonce mismatch, not writing PREDICTED.json", file=sys.stderr)
        return 1
    out.write_text(json.dumps({"handle": handle, "order": order,
                               "receipt": receipt}, indent=2) + "\n")
    print(f"bound @{handle} nonce={nonce} order={receipt.get('order_id')} "
          f"status={order.get('status')} filled={order.get('filled_qty')} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
