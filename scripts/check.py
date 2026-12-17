#!/usr/bin/env python3
"""NetPulse চালু হওয়ার পর সব ঠিকমতো কাজ করছে কিনা যাচাই করে।  ব্যবহার: sudo bash scripts/check.sh"""
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import VLANS, load_env  # noqa: E402

G, Y, R, N = "\033[32m", "\033[33m", "\033[31m", "\033[0m"
problems = 0


def ok(m):
    print(f"   {G}✓{N} {m}")


def bad(m, hint=""):
    global problems
    problems += 1
    print(f"   {R}✗{N} {m}")
    if hint:
        print(f"       → {hint}")


def sh(*args, timeout=30):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def exec_in(service, *cmd):
    return sh("docker", "compose", "exec", "-T", service, *cmd)


def default_gw(service):
    rc, out = exec_in(service, "cat", "/proc/net/route")
    if rc != 0:
        return None
    for line in out.splitlines()[1:]:
        f = line.split()
        if len(f) > 2 and f[1] == "00000000":
            h = f[2]
            return ".".join(str(int(h[i:i + 2], 16)) for i in (6, 4, 2, 0))
    return ""


def bb_probe(service, module, target):
    rc, out = exec_in(service, "wget", "-q", "-T", "10", "-O-",
                      f"http://127.0.0.1:9115/probe?module={module}&target={target}")
    if rc != 0:
        return None, None
    succ = dur = None
    for line in out.splitlines():
        if line.startswith("probe_success "):
            succ = line.split()[1] == "1"
        if line.startswith('probe_icmp_duration_seconds{phase="rtt"}'):
            dur = float(line.split()[1]) * 1000
    return succ, dur


def main():
    env = load_env(ROOT / ".env")

    print("\n-- container")
    rc, out = sh("docker", "compose", "ps", "--format", "json")
    rows = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("["):
            rows += json.loads(line)
        elif line.startswith("{"):
            rows.append(json.loads(line))
    if not rows:
        bad("কোনো container চলছে না", "sudo docker compose up -d")
    for r in rows:
        st = r.get("State", "?")
        (ok if st == "running" else bad)(f"{r.get('Service')}: {st}")

    print("\n-- প্রতিটা VLAN probe (default gateway আর ping)")
    for key, label, friendly in VLANS:
        if env.get(f"{key}_ENABLED", "yes").lower() not in ("yes", "true", "1", "on"):
            continue
        svc = f"probe-{label}"
        want = env.get(f"{key}_GATEWAY", "")
        gw = default_gw(svc)
        if gw is None:
            bad(f"{friendly}: {svc} container-এ ঢোকা গেল না")
            continue
        if gw != want:
            bad(f"{friendly}: default gateway {gw or 'নেই'}, হওয়ার কথা {want}",
                "Docker internal network-এর গঠন দেখুন (docker compose config)")
            continue
        succ, ms = bb_probe(svc, "icmp", want)
        if succ:
            ok(f"{friendly}: gateway {want} পর্যন্ত ping {ms:.1f} ms")
        else:
            vlan = env.get(f"{key}_VLAN", "")
            bad(f"{friendly}: gateway {want}-এ ping যাচ্ছে না",
                f"UniFi switch port-এ {'native' if vlan == 'untagged' else 'VLAN ' + vlan + ' tagged'} আছে কিনা, "
                f"আর Proxmox vmbr1 VLAN-aware কিনা দেখুন (bridge vlan show)")
            continue
        succ, ms = bb_probe(svc, "icmp", "1.1.1.1")
        if succ:
            ok(f"{friendly}: internet (1.1.1.1) {ms:.1f} ms")
        else:
            bad(f"{friendly}: internet-এ ping যাচ্ছে না", "UniFi firewall-এ এই VLAN থেকে ICMP আটকানো কিনা দেখুন")

    print("\n-- Prometheus target")
    try:
        with urllib.request.urlopen("http://127.0.0.1:9090/api/v1/targets?state=active", timeout=10) as r:
            data = json.load(r)["data"]["activeTargets"]
    except Exception as e:  # noqa: BLE001
        bad(f"Prometheus-এ পৌঁছানো গেল না: {e}")
        data = []
    by_job = {}
    for t in data:
        j = t["labels"].get("job", "?")
        up, pending, tot, errs = by_job.get(j, (0, 0, 0, []))
        if t["health"] == "up":
            up += 1
        elif t["health"] == "unknown":
            pending += 1
        else:
            errs = errs + [f"{t['labels'].get('instance')}: {(t.get('lastError') or '?')[:120]}"]
        by_job[j] = (up, pending, tot + 1, errs)
    for j, (up, pending, tot, errs) in sorted(by_job.items()):
        if errs:
            bad(f"{j}: {up}/{tot} কাজ করছে", "; ".join(errs[:2]))
        elif pending:
            print(f"   {Y}…{N} {j}: {up}/{tot} — বাকি {pending}টা এখনও প্রথমবার মাপা হয়নি; ১ মিনিট পরে আবার চালান")
        else:
            ok(f"{j}: {up}/{tot}")

    print("\n-- আসল তথ্য আসছে কিনা")
    for title, q, hint in (
        ("UniFi: Wi-Fi client", "count(unpoller_client_radio_signal_db)", "unpoller চলছে কিন্তু client নেই — API key দেখুন"),
        ("UniFi: AP radio", "count(unpoller_device_radio_channel_utilization_total_ratio)", "unpoller AP-এর তথ্য পাচ্ছে না"),
        ("MikroTik: ISP লাইন", "count(mktxp_interface_rx_byte_total{name=~\".+\"})", "mktxp interface পাচ্ছে না — API user দেখুন"),
        ("MikroTik: Netwatch", 'count(mktxp_netwatch_status{name=~"netpulse-.*"})', "README ধাপ ৩খ-এর Netwatch বসানো হয়নি"),
    ):
        try:
            url = "http://127.0.0.1:9090/api/v1/query?query=" + urllib.parse.quote(q)
            with urllib.request.urlopen(url, timeout=10) as r:
                res = json.load(r)["data"]["result"]
            n = int(float(res[0]["value"][1])) if res else 0
        except Exception:  # noqa: BLE001
            n = 0
        if n:
            ok(f"{title}: {n}টা")
        else:
            print(f"   {Y}…{N} {title}: এখনও নেই — {hint} (চালু হওয়ার পর ১–২ মিনিট লাগতে পারে)")

    print("\n-- UniFi আর MikroTik সংযোগ")
    for svc, words, hint in (
        ("unpoller", ("401", "403", "unauthorized", "connection refused", "no route", "timeout", "error"),
         "UNIFI_USER/PASS ঠিক কিনা, আর user-টা 'Restrict to Local Access Only' কিনা দেখুন"),
        ("mktxp", ("error", "failed", "refused", "timed out", "cannot"),
         "MikroTik-এ API চালু কিনা, user-এর group-এ api+read আছে কিনা, address-এ এই VM-এর IP আছে কিনা দেখুন"),
    ):
        rc, out = sh("docker", "compose", "logs", "--since", "3m", "--no-log-prefix", svc)
        hits = [l for l in out.splitlines()
                if "[info]" not in l.lower() and " info " not in l.lower()
                and any(w in l.lower() for w in words)]
        if hits:
            bad(f"{svc} log-এ সমস্যা: {hits[-1][:160]}", hint)
        else:
            ok(f"{svc}: log-এ কোনো error নেই")

    print()
    if problems:
        print(f"   {R}{problems}টা সমস্যা পাওয়া গেছে।{N} উপরের → চিহ্নের পরামর্শ দেখুন।")
        return 1
    print(f"   {G}সব ঠিক আছে।{N}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
