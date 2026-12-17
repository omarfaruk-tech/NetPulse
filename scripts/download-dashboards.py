#!/usr/bin/env python3
"""grafana.com থেকে UniFi (unpoller) আর MikroTik (mktxp)-এর তৈরি dashboard নামায়।

কোনোটা না নামলে শুধু সতর্ক করে, setup থামায় না — NetPulse-এর নিজের dashboard এগুলো ছাড়াই চলে।
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "grafana/dashboards/community"
DASHBOARDS = {
    11314: "unpoller-uap",       # Access Points
    11315: "unpoller-clients",   # Clients
    11312: "unpoller-usw",       # Switches
    11313: "unpoller-usg",       # Gateway
    22143: "unpoller-sites",     # Sites
    13679: "mktxp-mikrotik",     # MikroTik
}
DS_PLACEHOLDER = re.compile(r"\$\{DS_[A-Z0-9_]+\}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ok = 0
    for gid, name in DASHBOARDS.items():
        url = f"https://grafana.com/api/dashboards/{gid}/revisions/latest/download"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "netpulse"}), timeout=30) as r:
                text = r.read().decode("utf-8")
            text = DS_PLACEHOLDER.sub("prometheus", text)
            data = json.loads(text)
            data.pop("__inputs", None)
            data.pop("__requires", None)
            data["id"] = None
            data["uid"] = f"np-{name}"[:40]
            (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            ok += 1
            print(f"   ✓ {name} (grafana.com #{gid})")
        except Exception as e:  # noqa: BLE001 — best effort
            print(f"   ! {name} (#{gid}) নামানো গেল না: {e}")
    print(f"   {ok}/{len(DASHBOARDS)}টা community dashboard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
