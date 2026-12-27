#!/usr/bin/env python3
from __future__ import annotations

# Fake effects recorder for the backend evidence tests (sos_effects.py).
# The test repo commits effects.sh (which runs this file) and fx.json next to
# it, so each commit can play other effects:
#
#   {"list": ["AC-01 주문 만들기", ...],
#    "scenarios": {"AC-01 주문 만들기": {"out": {...} | "raw": "<text>",
#                  "rc": 0, "sleep": 0, "spans": {...} | "<text>"}}}
#
# In "out", the string "@NOW" becomes a new ISO time, "@UUID" a new UUID, and
# {"@shuffle": [..]} the list in a new random order, on every call: two runs of
# one commit never print the same bytes. "spans" is written to
# $SOS_EFFECTS_SPANS (a dict as JSON, a string as it is). An unknown scenario
# exits 4. Every call appends a JSON line (args, cwd, SOS_EFFECTS_* env) to
# $FX_LOG when it is set.

import datetime
import json
import os
import random
import sys
import time
import uuid
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))


def fill(v: Any) -> Any:
    if v == "@NOW":
        return datetime.datetime.now(datetime.timezone.utc).isoformat()
    if v == "@UUID":
        return str(uuid.uuid4())
    if isinstance(v, dict):
        if set(v) == {"@shuffle"}:
            items = [fill(x) for x in v["@shuffle"]]
            random.shuffle(items)
            return items
        return {k: fill(x) for k, x in v.items()}
    if isinstance(v, list):
        return [fill(x) for x in v]
    return v


def main(argv: list[str]) -> int:
    with open(os.path.join(HERE, "fx.json"), encoding="utf-8") as f:
        data = json.load(f)
    log = os.environ.get("FX_LOG")
    if log:
        env = {k: v for k, v in os.environ.items() if k.startswith("SOS_EFFECTS_")}
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"args": argv, "cwd": os.getcwd(), "env": env}) + "\n")
    if argv == ["--list"]:
        print("\n".join(data.get("list", [])))
        return 0
    sc = data.get("scenarios", {}).get(argv[0]) if argv else None
    if sc is None:
        print(f"unknown scenario: {argv}", file=sys.stderr)
        return 4
    if sc.get("sleep"):
        time.sleep(sc["sleep"])
    spans, target = sc.get("spans"), os.environ.get("SOS_EFFECTS_SPANS")
    if spans is not None and target:
        with open(target, "w", encoding="utf-8") as f:
            f.write(spans if isinstance(spans, str) else json.dumps(spans))
    print("log line on stderr", file=sys.stderr)
    if "raw" in sc:
        sys.stdout.write(sc["raw"])
    else:
        print(json.dumps(fill(sc["out"]), ensure_ascii=False))
    return int(sc.get("rc", 0))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
