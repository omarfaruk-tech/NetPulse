#!/usr/bin/env python3
"""NetPulse-এর নিজের দুটো Grafana dashboard বানায় (JSON)।

শুধু dashboard বদলাতে চাইলে এই ফাইল বদলে চালান:  python3 scripts/build-dashboards.py
তৈরি হয়:  grafana/dashboards/netpulse/netpulse-overview.json, netpulse-client.json
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "grafana/dashboards/netpulse"
DS = {"type": "prometheus", "uid": "prometheus"}

GREEN, YELLOW, RED, BLUE = "green", "#EAB839", "red", "blue"


class Board:
    def __init__(self):
        self.panels, self.y, self.id = [], 0, 1

    def add(self, panel, w, h, x=0, newline=True):
        panel["id"] = self.id
        self.id += 1
        panel["gridPos"] = {"x": x, "y": self.y, "w": w, "h": h}
        panel.setdefault("datasource", DS)
        self.panels.append(panel)
        if newline:
            self.y += h
        return panel

    def row(self, title):
        self.panels.append({"id": self.id, "type": "row", "title": title, "collapsed": False,
                            "gridPos": {"x": 0, "y": self.y, "w": 24, "h": 1}, "panels": []})
        self.id += 1
        self.y += 1


def tgt(expr, ref="A", legend="", instant=False, table=False):
    t = {"refId": ref, "expr": expr, "datasource": DS, "legendFormat": legend or "__auto"}
    if instant:
        t["instant"] = True
        t["range"] = False
    if table:
        t["format"] = "table"
    return t


def steps(*pairs):
    """steps((None, GREEN), (10, YELLOW), (20, RED))"""
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in pairs]}


def col(name, unit=None, th=None, decimals=None, width=None, cell="color-background"):
    props = []
    if unit:
        props.append({"id": "unit", "value": unit})
    if decimals is not None:
        props.append({"id": "decimals", "value": decimals})
    if th:
        props.append({"id": "thresholds", "value": th})
        props.append({"id": "custom.cellOptions", "value": {"type": cell, "mode": "basic"}})
        props.append({"id": "color", "value": {"mode": "thresholds"}})
    if width:
        props.append({"id": "custom.width", "value": width})
    return {"matcher": {"id": "byName", "options": name}, "properties": props}


def table(title, targets, rename, order, overrides, description="", sort=None, extra_tf=None):
    tf = [{"id": "merge", "options": {}}]
    if extra_tf:
        tf += extra_tf
    excl = {"Time": True, "__name__": True}
    tf.append({"id": "organize", "options": {
        "excludeByName": excl,
        "renameByName": rename,
        "indexByName": {k: i for i, k in enumerate(order)}}})
    p = {"type": "table", "title": title, "description": description, "targets": targets,
         "transformations": tf,
         "fieldConfig": {"defaults": {"custom": {"align": "auto", "filterable": True},
                                      "noValue": "—"},
                         "overrides": overrides},
         "options": {"showHeader": True, "cellHeight": "sm",
                     "footer": {"show": False, "reducer": ["sum"], "fields": ""}}}
    if sort:
        p["options"]["sortBy"] = [{"displayName": sort[0], "desc": sort[1]}]
    return p


def ts(title, targets, unit, th=None, description="", stack=False, bars=False, legend_table=True, minv=None):
    custom = {"drawStyle": "bars" if bars else "line", "lineWidth": 1, "fillOpacity": 10,
              "showPoints": "never", "spanNulls": True,
              "stacking": {"mode": "normal" if stack else "none", "group": "A"}}
    if th:
        custom["thresholdsStyle"] = {"mode": "line+area"}
    d = {"unit": unit, "custom": custom, "color": {"mode": "palette-classic"}}
    if th:
        d["thresholds"] = th
    if minv is not None:
        d["min"] = minv
    return {"type": "timeseries", "title": title, "description": description, "targets": targets,
            "fieldConfig": {"defaults": d, "overrides": []},
            "options": {"legend": {"displayMode": "table" if legend_table else "list",
                                   "placement": "right" if legend_table else "bottom",
                                   "calcs": ["mean", "max", "lastNotNull"] if legend_table else []},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def stat(title, expr, unit, th, description="", decimals=0, kind="stat", maxv=None):
    d = {"unit": unit, "thresholds": th, "color": {"mode": "thresholds"}, "decimals": decimals,
         "noValue": "—"}
    if maxv is not None:
        d["min"], d["max"] = 0, maxv
    p = {"type": kind, "title": title, "description": description,
         "targets": [tgt(expr, instant=True)],
         "fieldConfig": {"defaults": d, "overrides": []},
         "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                     "colorMode": "background", "graphMode": "none", "textMode": "auto",
                     "orientation": "auto", "showThresholdLabels": False, "showThresholdMarkers": True}}
    return p


def text(md):
    return {"type": "text", "title": "", "options": {"mode": "markdown", "content": md},
            "transparent": True}


def dashboard(uid, title, b, variables=None, refresh="1m", time_from="now-6h"):
    return {
        "uid": uid, "title": title, "tags": ["netpulse"], "timezone": "browser",
        "schemaVersion": 39, "version": 1, "editable": True, "graphTooltip": 1,
        "refresh": refresh, "time": {"from": time_from, "to": "now"},
        "templating": {"list": variables or []},
        "annotations": {"list": [{"builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                                  "enable": True, "hide": True, "iconColor": "rgba(0, 211, 255, 1)",
                                  "name": "Annotations & Alerts", "type": "dashboard"}]},
        "links": [{"title": "অন্য NetPulse dashboard", "type": "dashboards", "tags": ["netpulse"],
                   "asDropdown": False, "includeVars": False, "keepTime": True}],
        "panels": b.panels,
    }


# =====================================================================  OVERVIEW
def overview():
    b = Board()
    b.add(text(
        "**কীভাবে পড়বে:** সবুজ = ঠিক, হলুদ = নজর রাখুন, লাল = সমস্যা। "
        "**isp-direct** মানে VM থেকে সরাসরি MikroTik দিয়ে, অর্থাৎ EFG ছাড়া। "
        "অফিসের কোনো VLAN লাল কিন্তু isp-direct সবুজ হলে সমস্যা **অফিসের ভেতরে**; "
        "দুটোই লাল হলে **ISP**। কোনো একজন user-এর সমস্যা খুঁজতে **'কে slow?'** dashboard খুলুন।"), 24, 2)

    b.row("এখন কেমন আছে")
    q = {
        "A": "max by (vlan) (netpulse:vlan_internet_ms)",
        "B": "max by (vlan) (netpulse:vlan_internet_jitter_ms)",
        "C": "max by (vlan) (netpulse:vlan_internet_loss_ratio) * 100",
        "D": "max by (vlan) (netpulse:vlan_gateway_ms)",
        "E": "max by (vlan) (netpulse:segment_efg_ms)",
        "F": "max by (vlan) (netpulse:segment_isp_ms)",
        "G": "max by (vlan) (netpulse:vlan_dns_ms)",
    }
    names = {"A": "Internet (ms)", "B": "Jitter (ms)", "C": "Loss (%)", "D": "LAN: gateway পর্যন্ত (ms)",
             "E": "EFG পার হতে (ms)", "F": "ISP অংশ (ms)", "G": "DNS (ms)"}
    b.add(table(
        "প্রতিটা নেটওয়ার্ক এখন (গত ৫ মিনিটের গড়)",
        [tgt(e, r, instant=True, table=True) for r, e in q.items()],
        {"vlan": "নেটওয়ার্ক", **{f"Value #{r}": n for r, n in names.items()}},
        ["vlan"] + [f"Value #{r}" for r in q],
        [col("Internet (ms)", "ms", steps((None, GREEN), (60, YELLOW), (100, RED)), 0),
         col("Jitter (ms)", "ms", steps((None, GREEN), (10, YELLOW), (20, RED)), 1),
         col("Loss (%)", "percent", steps((None, GREEN), (0.5, YELLOW), (2, RED)), 1),
         col("LAN: gateway পর্যন্ত (ms)", "ms", steps((None, GREEN), (3, YELLOW), (10, RED)), 1),
         col("EFG পার হতে (ms)", "ms", steps((None, GREEN), (8, YELLOW), (15, RED)), 1),
         col("ISP অংশ (ms)", "ms", steps((None, GREEN), (50, YELLOW), (80, RED)), 0),
         col("DNS (ms)", "ms", steps((None, GREEN), (80, YELLOW), (150, RED)), 0)],
        description="প্রতিটা VLAN-এর ভেতরে বসানো probe থেকে মাপা। isp-direct = VM থেকে সরাসরি।"), 16, 7, 0, False)
    sx = 16
    b.add(stat("সক্রিয় সমস্যা", 'count(ALERTS{alertstate="firing", alertname=~"NP_.*"}) or vector(0)', "none",
               steps((None, GREEN), (1, YELLOW), (3, RED)), "এখন কয়টা NetPulse অ্যালার্ট চলছে"), 4, 3, sx, False)
    b.add(stat("ভিড়ের AP (5 GHz > 75%)", 'count(netpulse:ap_util_ratio{band="5"} > 0.75) or vector(0)', "none",
               steps((None, GREEN), (1, YELLOW), (3, RED))), 4, 3, sx + 4, False)
    b.y += 3
    b.add(stat("ISP লাইন ব্যবহার", "max(netpulse:wan_rx_mbps / netpulse:wan_limit_mbps) * 100", "percent",
               steps((None, GREEN), (70, YELLOW), (90, RED)), "যে লাইন সবচেয়ে বেশি ভরা: download ÷ লাইনের speed",
               kind="gauge", maxv=100), 4, 4, sx, False)
    b.add(stat("EFG CPU", "max(netpulse:efg_cpu_ratio) * 100", "percent",
               steps((None, GREEN), (70, YELLOW), (85, RED)), kind="gauge", maxv=100), 4, 4, sx + 4, False)
    b.y += 4

    b.row("দেরি কোথায় হচ্ছে")
    p = {"type": "barchart", "title": "দেরি কোথায়: LAN → EFG → ISP (ms)",
         "description": "প্রতিটা VLAN-এর internet latency কোন অংশে খরচ হচ্ছে। যে রঙ বড়, সমস্যা সেখানে।",
         "targets": [tgt("max by (vlan) (netpulse:vlan_gateway_ms)", "A", instant=True, table=True),
                     tgt("max by (vlan) (netpulse:segment_efg_ms)", "B", instant=True, table=True),
                     tgt("max by (vlan) (netpulse:segment_isp_ms)", "C", instant=True, table=True)],
         "transformations": [{"id": "merge", "options": {}},
                             {"id": "organize", "options": {"excludeByName": {"Time": True, "__name__": True},
                                                            "renameByName": {"Value #A": "LAN",
                                                                             "Value #B": "EFG",
                                                                             "Value #C": "ISP"}}}],
         "fieldConfig": {"defaults": {"unit": "ms", "color": {"mode": "palette-classic"},
                                      "custom": {"fillOpacity": 80, "lineWidth": 1}},
                         "overrides": []},
         "options": {"orientation": "horizontal", "stacking": "normal", "xField": "vlan",
                     "showValue": "auto", "barWidth": 0.7, "groupWidth": 0.7,
                     "legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                     "tooltip": {"mode": "multi"}}}
    b.add(p, 8, 9, 0, False)
    b.add(ts("Internet latency (ms)", [tgt("netpulse:vlan_internet_ms", legend="{{vlan}}")], "ms",
             steps((None, GREEN), (60, YELLOW), (100, RED)), minv=0), 16, 9, 8)
    b.add(ts("Jitter (ms) — ২০-এর উপরে গেলে call ভাঙে",
             [tgt("netpulse:vlan_internet_jitter_ms", legend="{{vlan}}")], "ms",
             steps((None, GREEN), (10, YELLOW), (20, RED)), minv=0), 12, 8, 0, False)
    b.add(ts("Packet loss (%)", [tgt("netpulse:vlan_internet_loss_ratio * 100", legend="{{vlan}}")], "percent",
             steps((None, GREEN), (0.5, YELLOW), (2, RED)), minv=0), 12, 8, 12)
    b.add(ts("EFG পার হতে (ms) — gateway থেকে MikroTik পর্যন্ত",
             [tgt("netpulse:segment_efg_ms", legend="{{vlan}}")], "ms",
             steps((None, GREEN), (8, YELLOW), (15, RED)), minv=0), 12, 8, 0, False)
    b.add(ts("LAN: gateway পর্যন্ত (ms)", [tgt("netpulse:vlan_gateway_ms", legend="{{vlan}}")], "ms",
             steps((None, GREEN), (3, YELLOW), (10, RED)), minv=0), 12, 8, 12)

    b.row("DNS আর সাইট")
    b.add(ts("DNS উত্তর দিতে সময় (ms)", [tgt("netpulse:dns_ms:avg5m", legend="{{vlan}} → {{target}}")], "ms",
             steps((None, GREEN), (80, YELLOW), (150, RED)), minv=0,
             description="কোন DNS server ধীর। লাল লাইনের server DHCP থেকে সরানো ভালো।"), 12, 9, 0, False)
    b.add(table("সাইট খুলতে সময় (ms) — কোন নেটওয়ার্ক থেকে",
                [tgt("max by (vlan, site) (netpulse:http_ms:avg10m)", "A", instant=True, table=True)],
                {}, [], [{"matcher": {"id": "byType", "options": "number"},
                          "properties": [{"id": "unit", "value": "ms"}, {"id": "decimals", "value": 0},
                                         {"id": "thresholds", "value": steps((None, GREEN), (1500, YELLOW), (3000, RED))},
                                         {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
                                         {"id": "color", "value": {"mode": "thresholds"}}]}],
                description="ফাঁকা ঘর = ঐ নেটওয়ার্ক থেকে সাইট খোলেনি (ব্লক বা সমস্যা)।",
                extra_tf=[{"id": "groupingToMatrix", "options": {"columnField": "vlan", "rowField": "site",
                                                                  "valueField": "Value"}}]), 12, 9, 12)

    b.row("Wi-Fi: প্রতিটা AP")
    ap = {
        "A": 'max by (name) (netpulse:ap_util_ratio{band="5"}) * 100',
        "B": 'max by (name) (netpulse:ap_interference_ratio{band="5"}) * 100',
        "C": 'max by (name) (netpulse:ap_retry_ratio:15m{band="5"}) * 100',
        "D": 'max by (name) (netpulse:ap_util_ratio{band="2.4"}) * 100',
        "E": "sum by (name) (netpulse:ap_clients)",
        "F": 'max by (name) (label_replace(netpulse:ap_poor_signal_clients, "name", "$1", "ap_name", "(.*)"))',
    }
    apn = {"A": "5 GHz ব্যস্ত (%)", "B": "5 GHz অন্যদের সংকেত (%)", "C": "5 GHz retry (%)",
           "D": "2.4 GHz ব্যস্ত (%)", "E": "Client", "F": "দুর্বল signal-এর client"}
    b.add(table(
        "AP-গুলোর অবস্থা",
        [tgt(e, r, instant=True, table=True) for r, e in ap.items()],
        {"name": "AP", **{f"Value #{r}": n for r, n in apn.items()}},
        ["name"] + [f"Value #{r}" for r in ap],
        [col("5 GHz ব্যস্ত (%)", "percent", steps((None, GREEN), (60, YELLOW), (75, RED)), 0),
         col("5 GHz অন্যদের সংকেত (%)", "percent", steps((None, GREEN), (20, YELLOW), (30, RED)), 0),
         col("5 GHz retry (%)", "percent", steps((None, GREEN), (12, YELLOW), (20, RED)), 0),
         col("2.4 GHz ব্যস্ত (%)", "percent", steps((None, GREEN), (65, YELLOW), (80, RED)), 0),
         col("Client", "none", None, 0),
         col("দুর্বল signal-এর client", "none", steps((None, GREEN), (3, YELLOW), (5, RED)), 0)],
        description="ব্যস্ত > ৭৫%: TX power কমান বা AP যোগ করুন। অন্যদের সংকেত > ৩০%: চ্যানেল বদলান, 20 MHz দিন। "
                    "2.4 GHz বেশি ব্যস্ত: Band Steering দেখুন।",
        sort=("5 GHz ব্যস্ত (%)", True)), 24, 11)
    b.add(ts("5 GHz কতটা ব্যস্ত (%)", [tgt('netpulse:ap_util_ratio{band="5"} * 100', legend="{{name}}")],
             "percent", steps((None, GREEN), (60, YELLOW), (75, RED)), minv=0), 12, 9, 0, False)
    b.add(ts("5 GHz-এ অন্য AP-এর সংকেত (%)", [tgt('netpulse:ap_interference_ratio{band="5"} * 100', legend="{{name}}")],
             "percent", steps((None, GREEN), (20, YELLOW), (30, RED)), minv=0), 12, 9, 12)

    b.row("ISP লাইন আর যন্ত্র")
    wq = {
        "A": "max by (name) (netpulse:wan_running)",
        "B": "max by (name) (netpulse:wan_rx_mbps)",
        "C": "max by (name) (netpulse:wan_tx_mbps)",
        "D": "max by (name) (netpulse:wan_rx_mbps / netpulse:wan_limit_mbps) * 100",
        "E": "max by (name) (netpulse:wan_limit_mbps)",
    }
    wn = {"A": "Link", "B": "Download (Mbps)", "C": "Upload (Mbps)", "D": "ভরা (%)", "E": "Speed (Mbps)"}
    b.add(table(
        "ISP লাইন (MikroTik interface)",
        [tgt(e, r, instant=True, table=True) for r, e in wq.items()],
        {"name": "লাইন", **{f"Value #{r}": n for r, n in wn.items()}},
        ["name"] + [f"Value #{r}" for r in wq],
        [{"matcher": {"id": "byName", "options": "Link"},
          "properties": [{"id": "mappings", "value": [{"type": "value", "options": {
              "1": {"text": "চালু", "color": GREEN, "index": 0},
              "0": {"text": "বন্ধ", "color": RED, "index": 1}}}]},
                         {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}}]},
         col("Download (Mbps)", "none", None, 0), col("Upload (Mbps)", "none", None, 0),
         col("ভরা (%)", "percent", steps((None, GREEN), (70, YELLOW), (90, RED)), 0),
         col("Speed (Mbps)", "none", None, 0)]), 12, 5, 0, False)
    nq = {
        "A": "max by (name) (netpulse:isp_up)",
        "B": "max by (name) (netpulse:isp_loss_percent)",
        "C": "max by (name) (netpulse:isp_rtt_ms)",
        "D": "max by (name) (netpulse:isp_jitter_ms)",
    }
    nn = {"A": "অবস্থা", "B": "Loss (%)", "C": "Latency (ms)", "D": "Jitter (ms)"}
    b.add(table(
        "প্রতিটা ISP দিয়ে internet (MikroTik Netwatch)",
        [tgt(e, r, instant=True, table=True) for r, e in nq.items()],
        {"name": "Netwatch", **{f"Value #{r}": n for r, n in nn.items()}},
        ["name"] + [f"Value #{r}" for r in nq],
        [{"matcher": {"id": "byName", "options": "অবস্থা"},
          "properties": [{"id": "mappings", "value": [{"type": "value", "options": {
              "1": {"text": "চালু", "color": GREEN, "index": 0},
              "0": {"text": "বন্ধ", "color": RED, "index": 1}}}]},
                         {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}}]},
         col("Loss (%)", "percent", steps((None, GREEN), (1, YELLOW), (3, RED)), 1),
         col("Latency (ms)", "ms", steps((None, GREEN), (60, YELLOW), (80, RED)), 0),
         col("Jitter (ms)", "ms", steps((None, GREEN), (10, YELLOW), (20, RED)), 1)],
        description="README ধাপ ৩খ-এর Netwatch সেট করলে দেখা যাবে। -gw = ISP-এর router পর্যন্ত, -inet = ঐ ISP দিয়ে internet।"),
        12, 5, 12)
    p = ts("ISP লাইন ব্যবহার (Mbps)", [tgt("netpulse:wan_rx_mbps", "A", "{{name}} ↓ download"),
                                     tgt("netpulse:wan_tx_mbps", "B", "{{name}} ↑ upload"),
                                     tgt("netpulse:wan_limit_mbps", "C", "{{name}} speed")], "Mbps", minv=0)
    p["fieldConfig"]["overrides"] = [{"matcher": {"id": "byRegexp", "options": ".* speed$"},
                                      "properties": [{"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
                                                     {"id": "custom.fillOpacity", "value": 0}]}]
    b.add(p, 12, 8, 0, False)
    b.add(ts("CPU (%)", [tgt("netpulse:efg_cpu_ratio * 100", "A", "EFG {{name}}"),
                         tgt("max by (routerboard_name) (mktxp_system_cpu_load)", "B", "MikroTik {{routerboard_name}}")],
             "percent", steps((None, GREEN), (70, YELLOW), (85, RED)), minv=0), 12, 8, 12)
    return dashboard("netpulse-overview", "NetPulse — অফিসের অবস্থা", b)


# =====================================================================  CLIENT LOOKUP
def client():
    b = Board()
    filt = ('(unpoller_client_radio_signal_db{name=~"(?i).*${q}.*"} '
            'or unpoller_client_radio_signal_db{ip=~".*${q}.*"} '
            'or unpoller_client_radio_signal_db{mac=~"(?i).*${q}.*"})')
    keep = "mac, name, ip, ap_name, essid, channel, radio"
    ap_util = ('max by (ap_name, radio) (label_replace(unpoller_device_radio_channel_utilization_total_ratio, '
               '"ap_name", "$1", "name", "(.*)"))')
    b.add(text(
        "**কীভাবে ব্যবহার করবেন:** উপরের **খুঁজুন** বক্সে user-এর নাম, IP বা MAC-এর অংশ লিখুন "
        "(যেমন `omar`, `192.168.12.`)। শুধু Wi-Fi ডিভাইস দেখাবে।\n\n"
        "| লাল ঘর | মানে | করণীয় |\n|---|---|---|\n"
        "| **Signal** -72-এর নিচে | AP থেকে দূরে বা দেয়ালের পেছনে | কাছের AP-তে বসান, বা এই এলাকায় AP বাড়ান |\n"
        "| **AP ব্যস্ত** ৭৫%-এর বেশি | যে AP-তে আছে সেটাই ভরা | ঐ AP-এর TX power কমান, যাতে client-রা ছড়িয়ে যায় |\n"
        "| **AP বদল** ঘণ্টায় ১০-এর বেশি | দুই AP-এর মাঝে লাফাচ্ছে, call কাটবে | ঐ দুই AP-এর TX power কমান |\n"
        "| **Speed** ৫০ Mbps-এর নিচে | দুর্বল link | Signal দেখুন; 2.4 GHz-এ থাকলে 5 GHz-এ আনুন |\n"
        "| সব সবুজ, তবু ধীর | সমস্যা Wi-Fi-তে না | 'অফিসের অবস্থা' dashboard-এ ঐ VLAN দেখুন |"), 24, 6)
    q = {
        "A": f"max by ({keep}) ({filt})",
        "B": f"max by (mac) (unpoller_client_satisfaction_ratio * 100 and on(mac) {filt})",
        "C": f"max by (mac) (unpoller_client_radio_transmit_rate_bps / 1e6 and on(mac) {filt})",
        "D": f"max by (mac) (netpulse:client_roams:1h and on(mac) {filt})",
        "E": f"max by (mac) (({filt} * 0) + on(ap_name, radio) group_left() {ap_util}) * 100",
    }
    names = {"A": "Signal (dBm)", "B": "Satisfaction (%)", "C": "Speed (Mbps)",
             "D": "AP বদল (১ ঘণ্টা)", "E": "AP ব্যস্ত (%)"}
    b.add(table(
        "খুঁজে পাওয়া ডিভাইস",
        [tgt(e, r, instant=True, table=True) for r, e in q.items()],
        {"name": "নাম", "ip": "IP", "mac": "MAC", "ap_name": "AP", "essid": "SSID", "channel": "চ্যানেল",
         "radio": "Band", **{f"Value #{r}": n for r, n in names.items()}},
        ["name", "ip", "ap_name", "essid", "radio", "channel", "Value #A", "Value #E", "Value #C", "Value #D",
         "Value #B", "mac"],
        [col("Signal (dBm)", "dBm", steps((None, RED), (-72, YELLOW), (-67, GREEN)), 0),
         col("AP ব্যস্ত (%)", "percent", steps((None, GREEN), (60, YELLOW), (75, RED)), 0),
         col("Speed (Mbps)", "none", steps((None, RED), (50, YELLOW), (150, GREEN)), 0),
         col("AP বদল (১ ঘণ্টা)", "none", steps((None, GREEN), (5, YELLOW), (10, RED)), 0),
         col("Satisfaction (%)", "percent", steps((None, RED), (70, YELLOW), (85, GREEN)), 0),
         {"matcher": {"id": "byName", "options": "Band"},
          "properties": [{"id": "mappings", "value": [{"type": "value", "options": {
              "na": {"text": "5 GHz", "color": GREEN, "index": 0},
              "ng": {"text": "2.4 GHz", "color": YELLOW, "index": 1},
              "6e": {"text": "6 GHz", "color": GREEN, "index": 2}}}]},
                         {"id": "custom.cellOptions", "value": {"type": "color-text"}}]}],
        sort=("Signal (dBm)", False)), 24, 10)
    b.add(ts("Signal সময়ের সাথে (কোন AP-তে ছিল সহ)",
             [tgt(f"max by (name, ap_name) ({filt})", legend="{{name}} @ {{ap_name}}")], "dBm",
             steps((None, RED), (-72, YELLOW), (-67, GREEN)), legend_table=False,
             description="রঙ বদলানো মানে অন্য AP-তে চলে গেছে। ঘন ঘন রঙ বদলালে ping-pong roaming।"), 24, 8)

    b.row("পুরো অফিস: কারা সবচেয়ে খারাপ অবস্থায়")
    b.add(table("দুর্বল signal (সবচেয়ে খারাপ ২৫)",
                [tgt("bottomk(25, max by (name, ip, ap_name, radio) (unpoller_client_radio_signal_db))",
                     "A", instant=True, table=True)],
                {"name": "নাম", "ip": "IP", "ap_name": "AP", "radio": "Band", "Value #A": "Signal (dBm)",
                 "Value": "Signal (dBm)"},
                ["name", "ip", "ap_name", "radio"],
                [col("Signal (dBm)", "dBm", steps((None, RED), (-72, YELLOW), (-67, GREEN)), 0)],
                sort=("Signal (dBm)", False)), 8, 12, 0, False)
    b.add(table("সবচেয়ে বেশি AP বদলায় (১ ঘণ্টা)",
                [tgt("topk(25, max by (name, ip, ap_name) (netpulse:client_roams:1h) > 3)",
                     "A", instant=True, table=True)],
                {"name": "নাম", "ip": "IP", "ap_name": "এখন যে AP-তে", "Value #A": "AP বদল",
                 "Value": "AP বদল"},
                ["name", "ip", "ap_name"],
                [col("AP বদল", "none", steps((None, GREEN), (5, YELLOW), (10, RED)), 0)],
                sort=("AP বদল", True)), 8, 12, 8, False)
    b.add(table("সবচেয়ে কম satisfaction (২৫)",
                [tgt("bottomk(25, max by (name, ip, ap_name) (unpoller_client_satisfaction_ratio) * 100)",
                     "A", instant=True, table=True)],
                {"name": "নাম", "ip": "IP", "ap_name": "AP", "Value #A": "Satisfaction (%)",
                 "Value": "Satisfaction (%)"},
                ["name", "ip", "ap_name"],
                [col("Satisfaction (%)", "percent", steps((None, RED), (70, YELLOW), (85, GREEN)), 0)],
                sort=("Satisfaction (%)", False)), 8, 12, 16)

    var = [{"type": "textbox", "name": "q", "label": "খুঁজুন (নাম / IP / MAC)",
            "query": "", "current": {"text": "", "value": ""}, "hide": 0,
            "options": [{"selected": True, "text": "", "value": ""}]}]
    return dashboard("netpulse-client", "NetPulse — কে slow?", b, var, refresh="30s", time_from="now-3h")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, d in (("netpulse-overview.json", overview()), ("netpulse-client.json", client())):
        (OUT / name).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"   ✓ {name}: {len(d['panels'])} panel")


if __name__ == "__main__":
    main()
