# NetPulse
NetPulse for Network Monitoring
# NetPulse — অফিসের internet কেন ধীর, তা নিজে থেকে খুঁজে বের করে

NetPulse প্রতিটা VLAN-এর **ভেতর থেকে** প্রতি ১৫ সেকেন্ডে মাপে, user যেভাবে internet পায় ঠিক সেভাবে। সাথে UniFi (Wi-Fi, AP, client) আর MikroTik (WAN) থেকেও তথ্য নেয়। তারপর বলে দেয় সমস্যাটা **কোথায়** আর **কী করতে হবে**।

```
                       ┌──────────── VM 10.20.30.100 (Docker) ─────────────┐
MikroTik ── ens18 ─────┤ Grafana :3000 · Prometheus · Alertmanager          │
10.20.30.254           │ mktxp (MikroTik) · probe-isp-direct (EFG ছাড়া)     │
                       │                                                    │
UniFi core ── ens19 ───┤ macvlan (IP ছাড়া trunk):                          │
switch (trunk)         │   untagged → probe-it-devices 192.168.0.10, unpoller │
                       │   VLAN 3   → probe-it         192.168.6.60          │
                       │   VLAN 4   → probe-dev        192.168.12.5          │
                       │   VLAN 5   → probe-guest      192.168.8.5           │
                       └────────────────────────────────────────────────────┘
```

**সমস্যা কোন অংশে, তা যেভাবে বোঝা যায়:**

| মাপ | কী বোঝায় |
|---|---|
| VLAN probe → নিজের gateway | LAN আর switch-এর অবস্থা |
| gateway → MikroTik | EFG পার হতে কত সময় লাগে (IPS, Smart Queue, CPU) |
| MikroTik → 1.1.1.1 | ISP-এর অংশ |
| isp-direct (VM → 1.1.1.1) | EFG ছাড়া ISP কেমন আছে |

অফিসের কোনো VLAN খারাপ কিন্তু isp-direct ভালো থাকলে সমস্যা **অফিসের ভেতরে**। দুটোই খারাপ হলে সমস্যা **ISP-এ**।

---

## ধাপ ১ — Proxmox (আগেই করা আছে, শুধু মিলিয়ে নিন)

Proxmox shell-এ চালান:

```bash
bridge vlan show dev eno3      # 1 PVID Egress Untagged আর 2-4094 দেখাবে
grep -A6 vmbr1 /etc/network/interfaces    # bridge-vlan-aware yes থাকতে হবে
```

VM-এর দ্বিতীয় network card **vmbr1**-এ থাকবে, **VLAN Tag খালি** থাকবে, আর **Firewall-এর টিক তুলে দেবে**। Firewall চালু থাকলে Proxmox অন্য MAC address আটকে দেয়, ফলে probe কাজ করবে না।

## ধাপ ২ — UniFi

1. **Switch port** (US-24-250W, যে port-এ Proxmox-এর eno3 লাগানো): Native VLAN = IT Devices, আর Tagged-এ IT Network, Development Network আর Guest Network দিন।
2. **IT Network-এর DHCP range** কমান: Settings → Networks → IT Network → DHCP Range-এর শেষ মান **192.168.6.58** দিন। তাহলে .60 IP-টা probe-এর জন্য খালি থাকবে।
3. **Read-only user** বানান: Settings → Admins & Users → Create New Admin
   - **Restrict to Local Access Only** চালু
   - Username `netpulse`, Role **View Only**

## ধাপ ৩ — MikroTik

MikroTik-এর terminal-এ চালান:

```
/user group add name=netpulse policy=api,read
/user add name=netpulse group=netpulse password=<পাসওয়ার্ড>
/ip service print where name=api
```

শেষ command-টা `address` ঘরে কিছু দেখালে, আগের মানের সাথে কমা দিয়ে VM-এর IP যোগ করুন। খালি দেখালে শুধু VM-এর IP দিন:

```
/ip service set api disabled=no address=10.20.30.100/32
```

### ৩ক. ISP লাইনগুলোর নাম আর gateway

```
/interface print
/ip route print where dst-address=0.0.0.0/0
```

প্রথম command-এ দেখুন কোন interface-এ কোন ISP-এর লাইন আসে (যেমন `ether1`, `sfp-sfpplus1`)। দ্বিতীয় command-এ দেখুন প্রতিটা ISP-এর **gateway IP**। তারপর `.env`-এ বসান (দুই ISP হলে কমা দিয়ে, একই ক্রমে):

```
MIKROTIK_WAN_IF=sfp-sfpplus1,combo1
WAN_LIMIT_MBPS=450,350
```

### ৩খ. প্রতিটা ISP আলাদা করে মাপা (দুই ISP থাকলে করুন)

VM থেকে করা মাপ MikroTik যে লাইনে পাঠায় শুধু সেটাই দেখায়। দুটো লাইন আলাদা করে দেখতে MikroTik-এর নিজের **Netwatch** ব্যবহার করুন। NetPulse শুধু `netpulse-` দিয়ে শুরু হওয়া Netwatch-গুলো পড়ে।

**আগে দেখুন MikroTik-এ recursive failover আছে কিনা:**

```
/ip route print where dst-address=0.0.0.0/0
```

**ক) gateway-তে কোনো public IP দেখালে (যেমন `9.9.9.9`, `208.67.222.222`):** recursive failover আগে থেকেই সেট করা আছে, আর ঐ IP-গুলোই প্রতিটা ISP-এর "check host"। নতুন কোনো route যোগ করবেন না, শুধু Netwatch বসান।

প্রথমে নিশ্চিত হোন প্রতিটা check host নিজের লাইনে বাঁধা আছে:

```
/ip route print detail where dst-address=9.9.9.9/32 or dst-address=208.67.222.222/32
```

এখানে check host-গুলো আলাদা আলাদা ISP gateway দিয়ে যাচ্ছে দেখা গেলে, Netwatch বসান (IP-গুলো নিজেরটা দিয়ে বদলান):

```
/tool netwatch add name=netpulse-isp1-gw   type=icmp host=<ISP1-GW>        interval=10s
/tool netwatch add name=netpulse-isp2-gw   type=icmp host=<ISP2-GW>        interval=10s
/tool netwatch add name=netpulse-isp1-inet type=icmp host=<ISP1-CHECK-IP>  interval=10s
/tool netwatch add name=netpulse-isp2-inet type=icmp host=<ISP2-CHECK-IP>  interval=10s
```

**খ) gateway-তে শুধু ISP-এর router-এর IP থাকলে (recursive নেই):** দুটো test IP-কে আলাদা লাইনে বেঁধে দিন। `<ISP1-GW>` আর `<ISP2-GW>`-এর জায়গায় gateway IP দিন:

```
/ip route add dst-address=9.9.9.9/32 gateway=<ISP1-GW> comment="NetPulse: ISP1 test"
/ip route add dst-address=149.112.112.112/32 gateway=<ISP2-GW> comment="NetPulse: ISP2 test"
# লাইন বন্ধ হলে test যেন অন্য লাইনে চলে না যায় (নইলে ভুল করে "চালু" দেখাবে)
/ip route add dst-address=9.9.9.9/32 blackhole distance=250 comment="NetPulse: ISP1 test"
/ip route add dst-address=149.112.112.112/32 blackhole distance=250 comment="NetPulse: ISP2 test"

/tool netwatch add name=netpulse-isp1-gw   type=icmp host=<ISP1-GW>         interval=10s
/tool netwatch add name=netpulse-isp2-gw   type=icmp host=<ISP2-GW>         interval=10s
/tool netwatch add name=netpulse-isp1-inet type=icmp host=9.9.9.9           interval=10s
/tool netwatch add name=netpulse-isp2-inet type=icmp host=149.112.112.112   interval=10s
```

এতে শুধু ঐ দুটো test IP নির্দিষ্ট লাইনে বাঁধা হয়, অফিসের বাকি traffic-এর routing একটুও বদলায় না। gateway-তে IP না দেখিয়ে interface-এর নাম দেখালে (যেমন PPPoE-তে `pppoe-out1`), `gateway=`-এ সেই নামটাই দিন।

**পরে মুছতে চাইলে:** `/tool netwatch remove [find name~"netpulse-"]` চালান। খ করে থাকলে এটাও চালান: `/ip route remove [find comment~"NetPulse"]`

## ধাপ ৪ — Telegram অ্যালার্ট (ঐচ্ছিক)

1. Telegram-এ **@BotFather** খুলে `/newbot` পাঠান। যে token দেবে সেটা `TELEGRAM_BOT_TOKEN`-এ বসান।
2. bot-টাকে আপনাদের IT group-এ যোগ করুন। group-এ একটা মেসেজ পাঠান।
3. ব্রাউজারে `https://api.telegram.org/bot<TOKEN>/getUpdates` খুলুন। সেখানে `"chat":{"id":-100…}` লেখা অংশের সংখ্যাটা `TELEGRAM_CHAT_ID`-এ বসান।

## ধাপ ৫ — VM-এ চালান

```bash
# ফোল্ডারটা VM-এ কপি করুন, তারপর:
cd netpulse
cp .env.example .env
nano .env            # পাসওয়ার্ড, MIKROTIK_WAN_IF, Telegram — সব মান বসান
sudo ./setup.sh
```

setup.sh নিজে থেকে এই কাজগুলো করবে:
- trunk card খুঁজে বের করবে (যেমন `ens19`) আর IP ছাড়া চালু করবে
- config ফাইল বানাবে
- community dashboard নামাবে
- container চালু করবে
- শেষে সব যাচাই করে ✓ বা ✗ দেখাবে

ব্রাউজারে খুলুন **http://10.20.30.100:3000**। user `admin`, পাসওয়ার্ড `.env`-এর `GRAFANA_ADMIN_PASSWORD`।

## Dashboard

| Dashboard | কাজ |
|---|---|
| **NetPulse — অফিসের অবস্থা** (home) | প্রতিটা VLAN-এর latency, jitter, loss, DNS; দেরি কোথায় (LAN/EFG/ISP); AP-গুলোর ভিড় আর চ্যানেল টক্কর; WAN ব্যবহার |
| **NetPulse — কে slow?** | নাম, IP বা MAC দিয়ে একজন user খুঁজুন: signal, কোন AP, AP কতটা ব্যস্ত, AP বদল, speed। প্রতিটা লাল ঘরের পাশে কী করতে হবে লেখা থাকে |
| UniFi ও MikroTik (বিস্তারিত) ফোল্ডার | unpoller আর mktxp-এর নিজস্ব বিস্তারিত dashboard |

## অ্যালার্ট (Telegram-এ বাংলায়)

| এলাকা | অ্যালার্ট |
|---|---|
| ISP | প্রতিটা লাইনের link বন্ধ, internet বন্ধ, loss, latency, লাইন ভরা |
| অফিসের ভেতর | gateway পর্যন্ত ধীর বা loss, EFG পার হতে দেরি, অফিস ISP-এর চেয়ে ধীর |
| Call | jitter বেশি (Meet/WhatsApp ভাঙবে) |
| DNS | ধীর বা কাজ করছে না |
| Policy | সাইট অফিস থেকে খুলছে না কিন্তু সরাসরি খুলছে (UniFi ব্লক করছে) |
| Wi-Fi | AP ভিড়, চ্যানেল টক্কর, 2.4 GHz ভরা, retry বেশি, দুর্বল coverage, ping-pong roaming |
| যন্ত্র | EFG বা MikroTik-এর CPU, unpoller বা mktxp বন্ধ, কোনো VLAN probe বন্ধ |

প্রতিটা অ্যালার্টে তিনটা জিনিস থাকে: **কী হয়েছে, কেন হতে পারে, করণীয়।** সীমাগুলো বদলাতে চাইলে `templates/netpulse-alerts.yml.tmpl` বদলে `sudo ./setup.sh` চালান।

## দৈনিক কাজ

| কাজ | Command |
|---|---|
| সব ঠিক আছে কিনা | `sudo bash scripts/check.sh` |
| অবস্থা দেখা | `sudo docker compose ps` |
| log দেখা | `sudo docker compose logs -f unpoller` (বা mktxp, prometheus, probe-dev) |
| `.env` বদলের পর | `sudo ./setup.sh` |
| আপডেট | `sudo docker compose pull && sudo docker compose up -d` |
| বন্ধ করা | `sudo docker compose down` (ডেটা থেকে যাবে) |
| Prometheus-এর UI | নিজের PC থেকে `ssh -L 9090:127.0.0.1:9090 user@10.20.30.100`, তারপর http://localhost:9090 |

## সমস্যা হলে

| দেখা যাচ্ছে | করণীয় |
|---|---|
| check.sh: "trunk card একটাই হওয়ার কথা" | `ip -br link` দেখুন, তারপর `.env`-এ `TRUNK_IF=ens19` (আসল নাম) লিখে দিন |
| check.sh: "gateway-এ ping যাচ্ছে না" (একটা VLAN) | UniFi switch port-এ ঐ VLAN tagged আছে কিনা দেখুন; Proxmox-এ `bridge vlan show dev eno3` চালান |
| সব VLAN-এ "gateway-এ ping যাচ্ছে না" | VM-এর vmbr1 card-এ Firewall-এর টিক আছে কিনা দেখুন (থাকলে তুলে দিন); cable দেখুন |
| unpoller: 401 বা 403 | UniFi user-টা Local Access Only আর View Only কিনা দেখুন; পাসওয়ার্ড দেখুন |
| mktxp: connection refused বা timed out | `/ip service print`-এ api চালু কিনা, আর address-এ 10.20.30.100 আছে কিনা দেখুন |
| "প্রতিটা ISP দিয়ে internet" টেবিল ফাঁকা | ধাপ ৩খ-এর Netwatch করা হয়নি, অথবা নাম `netpulse-` দিয়ে শুরু হয়নি |
| ISP লাইন টেবিলে একটা লাইন নেই | `.env`-এর `MIKROTIK_WAN_IF`-এ নামটা `/interface print`-এর সাথে হুবহু মেলে কিনা দেখুন (বড়-ছোট হাতের অক্ষরও) |
| Wi-Fi panel ফাঁকা | ৫ মিনিট অপেক্ষা করুন (unpoller ৩০ সেকেন্ড পরপর তথ্য আনে, আর হিসাব হয় ১৫ মিনিটের) |
| "কে slow?" টেবিলে কাউকে পাচ্ছি না | শুধু Wi-Fi ডিভাইস দেখায়; নামের অংশ ছোট করে লিখুন |

## অন্য VM-এ চালানো বা সরানো

এই প্যাকেজ যেকোনো Ubuntu 22.04/24.04 VM-এ চলে। VM-এর দুটো network card লাগবে: একটা management (IP সহ), আরেকটা UniFi trunk (IP ছাড়া)।

**ক) একদম নতুন VM-এ (পুরনো ডেটা ছাড়া)**

1. Proxmox-এ VM বানান: ২ vCPU, ৪ GB RAM, ৬০ GB disk। প্রথম card `vmbr0`, দ্বিতীয় card `vmbr1` (VLAN Tag খালি, **Firewall-এর টিক তুলে দিন**)।
2. ফোল্ডারটা VM-এ কপি করুন: `scp netpulse-v1.0.zip user@<নতুন-IP>:~` তারপর `unzip netpulse-v1.0.zip && cd netpulse`
3. Docker না থাকলে: `sudo bash scripts/install-docker.sh`
4. `cp .env.example .env && nano .env` — সব মান বসান। নতুন VM-এর IP `HOST_IP`-এ দিন, `TRUNK_IF=auto` রাখুন।
5. MikroTik-এ API user-এর অনুমোদিত IP-তে নতুন VM-এর IP যোগ করুন:
   `/user set netpulse address=<পুরনো-IP>/32,<নতুন-IP>/32`
6. `sudo ./setup.sh` — শেষে "যাচাই" অংশে সব ✓ এলে কাজ শেষ।

**খ) পুরনো VM থেকে ডেটাসহ সরানো**

1. পুরনো VM-এ: `sudo bash scripts/backup.sh` → `backups/netpulse-backup-<তারিখ>.tar.gz` তৈরি হয় (এতে `.env` আছে, তাই গোপন রাখুন)।
2. ঐ ফাইল আর এই zip নতুন VM-এ কপি করুন, তারপর উপরের ধাপ ১–৩ আর ৫ করুন।
3. `sudo bash scripts/restore.sh netpulse-backup-<তারিখ>.tar.gz`
4. `nano .env` — `HOST_IP` নতুন IP দিয়ে বদলান, `TRUNK_IF=auto` দিন। তারপর `sudo ./setup.sh`
5. সব ঠিক চললে পুরনো VM-এ `sudo docker compose down` চালান, আর MikroTik-এ পুরনো IP সরিয়ে দিন। **দুটো VM একসাথে চালু রাখবেন না** — একই probe IP দুবার থাকলে IP conflict হবে।

**নিয়মিত ব্যাকআপ (ঐচ্ছিক):** root-এর crontab-এ (`sudo crontab -e`) যোগ করুন:
`30 2 * * 0 cd /home/netmon/netpulse && bash scripts/backup.sh /var/backups/netpulse >/dev/null 2>&1`

## নিরাপত্তা

- VM নিজে user-দের VLAN-এ কোনো IP পায় না। শুধু probe container-গুলো পায়, আর তারা এক VLAN থেকে আরেক VLAN-এ কোনো traffic পার করে না।
- Grafana খোলা যায় শুধু `10.20.30.100:3000` দিয়ে। Prometheus শুধু VM-এর ভেতর থেকে।
- UniFi আর MikroTik-এর user শুধু পড়তে পারে, কিছু বদলাতে পারে না।
- `.env` আর তৈরি হওয়া config ফাইলগুলোতে পাসওয়ার্ড থাকে। এগুলো শুধু root পড়তে পারে।
