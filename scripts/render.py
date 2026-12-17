#!/usr/bin/env python3
"""NetPulse: .env পড়ে সব config ফাইল বানায়।

শুধু Python standard library ব্যবহার করে, তাই VM-এ বাড়তি কিছু install করতে হয় না।
setup.sh এটা চালায়; হাতে চালাতে চাইলে:  python3 scripts/render.py
"""
import ipaddress
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAFE_SECRET = re.compile(r"^[A-Za-z0-9._@+=:-]*$")
ERRORS = []

# (key, label used in metrics, friendly name)
VLANS = [
    ("ITDEV", "it-devices", "IT Devices"),
    ("IT", "it", "IT Network"),
    ("DEV", "dev", "Development"),
    ("GUEST", "guest", "Guest"),
]


def load_env(path):
    env = {}
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            ERRORS.append(f".env line {n}: '=' নেই")
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        env[k.strip()] = v
    return env


def need(env, key):
    v = env.get(key, "").strip()
    if not v:
        ERRORS.append(f"{key} খালি")
    return v


def secret(env, key, required=True):
    v = env.get(key, "")
    if required and not v:
        ERRORS.append(f"{key} খালি")
    if not SAFE_SECRET.match(v):
        ERRORS.append(f"{key}-এ অনুমোদিত নয় এমন অক্ষর আছে (শুধু A-Z a-z 0-9 . _ - @ + = :)")
    if v.startswith("ChangeMe"):
        ERRORS.append(f"{key} এখনও উদাহরণের মান — বদলান")
    return v


def ip(env, key, required=True):
    v = env.get(key, "").strip()
    if not v and not required:
        return ""
    try:
        ipaddress.ip_address(v)
    except ValueError:
        ERRORS.append(f"{key}='{v}' সঠিক IP না")
    return v


def csv(v):
    return [x.strip() for x in v.split(",") if x.strip()]


def yes(env, key, default="yes"):
    return env.get(key, default).strip().lower() in ("yes", "true", "1", "on")


def write(rel, text, mode=0o644):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    os.chmod(p, mode)


def fill(template_rel, mapping):
    text = (ROOT / template_rel).read_text(encoding="utf-8")
    for k, v in mapping.items():
        text = text.replace(f"@@{k}@@", str(v))
    left = re.findall(r"@@[A-Z_]+@@", text)
    if left:
        ERRORS.append(f"{template_rel}: পূরণ হয়নি {sorted(set(left))}")
    return text


def yaml_list(items, indent):
    pad = " " * indent
    return "".join(f"{pad}- {json.dumps(i)}\n" for i in items)


def main():
    env_path = ROOT / ".env"
    if not env_path.exists():
        sys.exit("✗ .env নেই।  cp .env.example .env  করে মান বসান।")
    env = load_env(env_path)

    host_ip = ip(env, "HOST_IP")
    trunk = need(env, "TRUNK_IF")
    if trunk == "auto":
        ERRORS.append("TRUNK_IF=auto — setup.sh দিয়ে চালান, অথবা interface-এর নাম দিন")
    secret(env, "GRAFANA_ADMIN_PASSWORD")
    unifi_url = need(env, "UNIFI_URL")
    api_key = secret(env, "UNIFI_API_KEY", required=False)
    unifi_user = secret(env, "UNIFI_USER", required=not api_key)
    unifi_pass = secret(env, "UNIFI_PASS", required=not api_key)
    mt_name = env.get("MIKROTIK_NAME", "MikroTik").strip() or "MikroTik"
    if not re.match(r"^[A-Za-z0-9_-]+$", mt_name):
        ERRORS.append("MIKROTIK_NAME-এ শুধু অক্ষর, সংখ্যা, - আর _ দিন")
    mt_host = ip(env, "MIKROTIK_HOST")
    mt_user = secret(env, "MIKROTIK_USER")
    mt_pass = secret(env, "MIKROTIK_PASS")
    wan_ifs = csv(need(env, "MIKROTIK_WAN_IF"))
    for w in wan_ifs:
        if not re.match(r"^[A-Za-z0-9_.-]+$", w):
            ERRORS.append(f"MIKROTIK_WAN_IF-এ '{w}' — space বা বিশেষ চিহ্ন দেবেন না")
    limits = csv(env.get("WAN_LIMIT_MBPS", ""))
    if len(limits) == 1 and len(wan_ifs) > 1:
        limits = limits * len(wan_ifs)
    if len(limits) != len(wan_ifs):
        ERRORS.append(f"WAN_LIMIT_MBPS-এ {len(wan_ifs)}টা মান দিন (MIKROTIK_WAN_IF-এর ক্রমে), কমা দিয়ে")
    try:
        limits = [int(x) for x in limits]
    except ValueError:
        ERRORS.append("WAN_LIMIT_MBPS-এ শুধু সংখ্যা দিন, যেমন 450,350")
        limits = [0] * len(wan_ifs)
    efg_wan = ip(env, "EFG_WAN_IP", required=False)
    isp_hop = ip(env, "ISP_HOP_IP", required=False)
    isp_dns = csv(env.get("ISP_DIRECT_DNS", "1.1.1.1"))
    http_targets = csv(env.get("HTTP_TARGETS", ""))
    tg_token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = env.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and not re.match(r"^\d+:[A-Za-z0-9_-]+$", tg_token):
        ERRORS.append("TELEGRAM_BOT_TOKEN দেখতে ঠিক নেই (format: 123456:ABC...)")
    if tg_token and not re.match(r"^-?\d+$", tg_chat):
        ERRORS.append("TELEGRAM_CHAT_ID সংখ্যা হতে হবে (group হলে শুরুতে - থাকে)")

    vlans = []
    used_ips = {}
    for key, label, friendly in VLANS:
        if not yes(env, f"{key}_ENABLED"):
            continue
        tag = env.get(f"{key}_VLAN", "").strip()
        if tag != "untagged" and not tag.isdigit():
            ERRORS.append(f"{key}_VLAN হবে 'untagged' বা একটা সংখ্যা")
        subnet = need(env, f"{key}_SUBNET")
        gw = ip(env, f"{key}_GATEWAY")
        probe_ip = ip(env, f"{key}_PROBE_IP")
        try:
            net = ipaddress.ip_network(subnet, strict=True)
            for k2, v2 in ((f"{key}_GATEWAY", gw), (f"{key}_PROBE_IP", probe_ip)):
                if v2 and ipaddress.ip_address(v2) not in net:
                    ERRORS.append(f"{k2}={v2} {subnet}-এর মধ্যে নেই")
        except ValueError:
            ERRORS.append(f"{key}_SUBNET='{subnet}' সঠিক না (যেমন 192.168.12.0/24)")
        if probe_ip in used_ips:
            ERRORS.append(f"{key}_PROBE_IP আর {used_ips[probe_ip]} একই IP")
        used_ips[probe_ip] = f"{key}_PROBE_IP"
        dns = csv(env.get(f"{key}_DNS", ""))
        for d in dns:
            try:
                ipaddress.ip_address(d)
            except ValueError:
                ERRORS.append(f"{key}_DNS-এ '{d}' সঠিক IP না")
        parent = trunk if tag == "untagged" else f"{trunk}.{tag}"
        if len(parent) > 15:
            ERRORS.append(f"interface নাম '{parent}' ১৫ অক্ষরের বেশি — Linux মানবে না")
        vlans.append(dict(key=key, label=label, friendly=friendly, tag=tag, subnet=subnet,
                          gw=gw, probe_ip=probe_ip, dns=dns, parent=parent,
                          mikrotik=yes(env, f"{key}_MIKROTIK"),
                          service=f"probe-{label}", net=f"vlan_{label.replace('-', '_')}"))

    unpoller_ip = ip(env, "UNPOLLER_IP")
    unpoller_vlan = next((v for v in vlans if v["key"] == "ITDEV"), None)
    if not unpoller_vlan:
        ERRORS.append("ITDEV_ENABLED=yes লাগবে — unpoller ঐ নেটওয়ার্ক দিয়ে EFG-এ ঢোকে")
    else:
        try:
            if ipaddress.ip_address(unpoller_ip) not in ipaddress.ip_network(unpoller_vlan["subnet"]):
                ERRORS.append("UNPOLLER_IP IT Devices subnet-এর মধ্যে নেই")
        except ValueError:
            pass
        if unpoller_ip in used_ips:
            ERRORS.append(f"UNPOLLER_IP আর {used_ips[unpoller_ip]} একই IP")

    if ERRORS:
        print("✗ .env-এ সমস্যা:")
        for e in ERRORS:
            print("   -", e)
        sys.exit(1)

    # ------------------------------------------------------------------ compose
    img = lambda k, d: env.get(k, d).strip() or d  # noqa: E731
    log = ("    logging:\n      driver: json-file\n      options:\n"
           "        max-size: \"10m\"\n        max-file: \"3\"\n")
    probe_common = (
        f"    image: {img('BLACKBOX_IMAGE', 'prom/blackbox-exporter:latest')}\n"
        "    user: \"0\"\n"
        "    cap_add: [NET_RAW]\n"
        "    command: [\"--config.file=/etc/blackbox/blackbox.yml\"]\n"
        "    volumes:\n      - ./blackbox/blackbox.yml:/etc/blackbox/blackbox.yml:ro\n"
        "    restart: unless-stopped\n" + log)

    c = ["# স্বয়ংক্রিয়ভাবে তৈরি — হাতে বদলাবেন না। .env বদলে  sudo ./setup.sh  চালান।\n",
         "name: netpulse\n\nservices:\n"]
    c.append(
        "  prometheus:\n"
        f"    image: {img('PROMETHEUS_IMAGE', 'prom/prometheus:latest')}\n"
        "    command:\n"
        "      - --config.file=/etc/prometheus/prometheus.yml\n"
        "      - --storage.tsdb.path=/prometheus\n"
        f"      - --storage.tsdb.retention.time={env.get('RETENTION_TIME', '30d')}\n"
        f"      - --storage.tsdb.retention.size={env.get('RETENTION_SIZE', '40GB')}\n"
        "      - --web.enable-lifecycle\n"
        "    volumes:\n      - ./prometheus:/etc/prometheus:ro\n      - prom_data:/prometheus\n"
        "    ports:\n      - \"127.0.0.1:9090:9090\"\n"
        "    networks: [mon, egress]\n"
        "    restart: unless-stopped\n" + log + "\n")
    c.append(
        "  alertmanager:\n"
        f"    image: {img('ALERTMANAGER_IMAGE', 'prom/alertmanager:latest')}\n"
        "    command:\n      - --config.file=/etc/alertmanager/alertmanager.yml\n"
        "      - --storage.path=/alertmanager\n"
        "    volumes:\n      - ./alertmanager:/etc/alertmanager:ro\n      - am_data:/alertmanager\n"
        "    networks: [mon, egress]\n"
        "    restart: unless-stopped\n" + log + "\n")
    c.append(
        "  grafana:\n"
        f"    image: {img('GRAFANA_IMAGE', 'grafana/grafana:latest')}\n"
        "    environment:\n"
        "      GF_SECURITY_ADMIN_USER: admin\n"
        "      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD}\n"
        "      GF_USERS_ALLOW_SIGN_UP: \"false\"\n"
        "      GF_ANALYTICS_REPORTING_ENABLED: \"false\"\n"
        "      GF_ANALYTICS_CHECK_FOR_UPDATES: \"false\"\n"
        "      GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH: /var/lib/grafana/dashboards/netpulse/netpulse-overview.json\n"
        "    volumes:\n"
        "      - ./grafana/provisioning:/etc/grafana/provisioning:ro\n"
        "      - ./grafana/dashboards:/var/lib/grafana/dashboards:ro\n"
        "      - grafana_data:/var/lib/grafana\n"
        f"    ports:\n      - \"{host_ip}:3000:3000\"\n"
        "    networks: [mon, egress]\n"
        "    restart: unless-stopped\n" + log + "\n")
    c.append(
        "  unpoller:\n"
        f"    image: {img('UNPOLLER_IMAGE', 'ghcr.io/unpoller/unpoller:latest')}\n"
        "    volumes:\n      - ./unpoller/up.conf:/etc/unpoller/up.conf:ro\n"
        "    networks:\n      mon: {}\n"
        f"      {unpoller_vlan['net']}:\n        ipv4_address: {unpoller_ip}\n"
        "    restart: unless-stopped\n" + log + "\n")
    c.append(
        "  mktxp:\n"
        f"    image: {img('MKTXP_IMAGE', 'ghcr.io/akpw/mktxp:latest')}\n"
        "    volumes:\n      - ./mktxp:/etc/mktxp\n"
        "    networks: [mon, egress]\n"
        "    restart: unless-stopped\n" + log + "\n")
    c.append("  probe-isp-direct:\n" + probe_common +
             "    networks: [mon, egress]\n\n")
    for v in vlans:
        c.append(f"  {v['service']}:\n" + probe_common +
                 "    networks:\n      mon: {}\n"
                 f"      {v['net']}:\n        ipv4_address: {v['probe_ip']}\n"
                 + ("    dns:\n" + yaml_list(v["dns"], 6) if v["dns"] else "")
                 + "\n")
    c.append("networks:\n"
             "  mon:\n    driver: bridge\n    internal: true\n"
             "  egress:\n    driver: bridge\n")
    for v in vlans:
        c.append(f"  {v['net']}:\n    driver: macvlan\n"
                 f"    driver_opts:\n      parent: {v['parent']}\n      macvlan_mode: bridge\n"
                 f"    ipam:\n      config:\n        - subnet: {v['subnet']}\n"
                 f"          gateway: {v['gw']}\n")
    c.append("\nvolumes:\n  prom_data: {}\n  am_data: {}\n  grafana_data: {}\n")
    write("docker-compose.yml", "".join(c))

    # ------------------------------------------------------------------ targets
    def group(targets, labels):
        return {"targets": targets, "labels": labels}

    icmp, dns, http = [], [], []
    probes = [dict(label="isp-direct", service="probe-isp-direct", friendly="ISP সরাসরি (VM)")] + vlans
    for p in probes:
        base = {"probe": f"{p['service']}:9115", "vlan": p["label"]}
        if p["label"] == "isp-direct":
            hops = [("mikrotik", mt_host)]
            if efg_wan:
                hops.append(("efg-wan", efg_wan))
            if isp_hop:
                hops.append(("isp-edge", isp_hop))
            dns_list = isp_dns
        else:
            hops = [("gateway", p["gw"])]
            if p["mikrotik"]:
                hops.append(("mikrotik", mt_host))
            dns_list = p["dns"]
        hops += [("internet", "1.1.1.1"), ("internet", "8.8.8.8")]
        for hop, tgt in hops:
            icmp.append(group([tgt], {**base, "hop": hop}))
        for d in dns_list:
            dns.append(group([d], {**base, "hop": "dns"}))
        for u in http_targets:
            name = re.sub(r"^https?://", "", u).split("/")[0]
            http.append(group([u], {**base, "hop": "site", "site": name}))
    write("prometheus/targets/icmp.json", json.dumps(icmp, indent=1, ensure_ascii=False))
    write("prometheus/targets/dns.json", json.dumps(dns, indent=1, ensure_ascii=False))
    write("prometheus/targets/http.json", json.dumps(http, indent=1, ensure_ascii=False))

    # ------------------------------------------------------------------ rules / prom
    write("prometheus/rules/netpulse-alerts.yml",
          fill("templates/netpulse-alerts.yml.tmpl",
               {"WAN_REGEX": "|".join(w.replace(".", "\\\\.") for w in wan_ifs),
                "WAN_LIMIT_EXPR": " or ".join(
                    f'label_replace(vector({lim}), "name", "{w}", "", "")' for w, lim in zip(wan_ifs, limits))}))

    # ------------------------------------------------------------------ alertmanager
    if tg_token:
        receiver = (
            "  - name: telegram\n"
            "    telegram_configs:\n"
            f"      - bot_token: '{tg_token}'\n"
            f"        chat_id: {tg_chat}\n"
            "        parse_mode: HTML\n"
            "        send_resolved: true\n"
            "        message: '{{ template \"netpulse.telegram\" . }}'\n")
        rname = "telegram"
    else:
        receiver = "  - name: none\n"
        rname = "none"
    write("alertmanager/alertmanager.yml",
          fill("templates/alertmanager.yml.tmpl", {"RECEIVER_NAME": rname, "RECEIVERS": receiver.rstrip("\n")}),
          0o600)

    # ------------------------------------------------------------------ unpoller
    write("unpoller/up.conf",
          fill("templates/up.conf.tmpl",
               {"UNIFI_URL": unifi_url, "UNIFI_USER": unifi_user if not api_key else "",
                "UNIFI_PASS": unifi_pass if not api_key else "", "UNIFI_API_KEY": api_key}),
          0o600)

    # ------------------------------------------------------------------ mktxp
    write("mktxp/mktxp.conf",
          fill("templates/mktxp.conf.tmpl",
               {"MIKROTIK_NAME": mt_name, "MIKROTIK_HOST": mt_host,
                "MIKROTIK_USER": mt_user, "MIKROTIK_PASS": mt_pass}),
          0o600)
    write("mktxp/_mktxp.conf", (ROOT / "templates/_mktxp.conf").read_text(encoding="utf-8"), 0o600)

    print("✓ config তৈরি হয়েছে:")
    print(f"   probe: isp-direct + {', '.join(v['label'] for v in vlans)}")
    print(f"   ICMP target {len(icmp)}টা, DNS {len(dns)}টা, HTTP {len(http)}টা")
    print(f"   ISP লাইন: {', '.join(f'{w} ({l} Mbps)' for w, l in zip(wan_ifs, limits))}")
    print(f"   Telegram: {'চালু' if tg_token else 'বন্ধ'}")


if __name__ == "__main__":
    main()
