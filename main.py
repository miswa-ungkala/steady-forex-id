"""Sandbox entrypoint for Steady Forex ID (predicted-forex-week-01).

The make.fun sandbox is offline and secret-free: all it scores from here
is the bind receipt, so this copies PREDICTED.json from the repository
root (/bot) to /output/PREDICTED.json, byte for byte, and nothing else.
The live paper-trading bot is bot.py, run by the entrant during the race.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    source = bot_dir / "PREDICTED.json"
    if not source.is_file():
        print(f"missing bind receipt: {source}", file=sys.stderr)
        return 1
    try:
        json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"bind receipt is not valid JSON: {exc}", file=sys.stderr)
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output_dir / "PREDICTED.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
