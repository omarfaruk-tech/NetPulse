#!/usr/bin/env bash
# NetPulse — এক command-এ সেটআপ।  ব্যবহার:  sudo ./setup.sh
# বারবার চালানো নিরাপদ: .env বদলালে আবার চালান।
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

say()  { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()   { printf '   \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '   \033[33m!\033[0m %s\n' "$*"; }
die()  { printf '   \033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
get_env() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- | tr -d '\r' || true; }

# ---------------------------------------------------------------- 0. যাচাই
say "০. প্রস্তুতি যাচাই"
[ "$(id -u)" -eq 0 ] || die "sudo দিয়ে চালান:  sudo ./setup.sh"
command -v docker >/dev/null || die "Docker নেই"
docker compose version >/dev/null 2>&1 || die "docker compose plugin নেই (apt install docker-compose-plugin)"
command -v python3 >/dev/null || die "python3 নেই"
if [ ! -f .env ]; then
  cp .env.example .env && chmod 600 .env
  die ".env বানানো হলো। nano .env দিয়ে মান বসিয়ে আবার চালান।"
fi
chmod 600 .env
ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo '?'), $(docker compose version --short 2>/dev/null || echo compose)"

# ---------------------------------------------------------------- 1. trunk interface
say "১. UniFi trunk interface"
TRUNK="$(get_env TRUNK_IF)"
DEF_IF="$(ip -4 route show default | awk '{print $5; exit}')"
if [ -z "$TRUNK" ] || [ "$TRUNK" = "auto" ]; then
  CANDS=()
  for p in /sys/class/net/*; do
    n="$(basename "$p")"
    [ -e "$p/device" ] || continue                 # শুধু আসল/virtio card
    [ "$n" = "$DEF_IF" ] && continue               # 10.20.30.x-এর card বাদ
    ip -4 -o addr show dev "$n" | grep -q inet && continue
    CANDS+=("$n")
  done
  [ "${#CANDS[@]}" -eq 1 ] || die "trunk card একটাই হওয়ার কথা, পেয়েছি: ${CANDS[*]:-কিছুই না}। .env-এ TRUNK_IF=<নাম> লিখে দিন (ip -br link দেখুন)।"
  TRUNK="${CANDS[0]}"
  sed -i "s/^TRUNK_IF=.*/TRUNK_IF=${TRUNK}/" .env
  ok "খুঁজে পেয়েছি: ${TRUNK}  (default route আছে ${DEF_IF}-এ)"
fi
[ -e "/sys/class/net/${TRUNK}" ] || die "${TRUNK} নামে কোনো interface নেই"
[ "$TRUNK" != "$DEF_IF" ] || die "${TRUNK}-এ default route আছে — এটা trunk হতে পারে না। Proxmox-এ VM-এর দ্বিতীয় card (vmbr1) দিন।"
if ip -4 -o addr show dev "$TRUNK" | grep -q inet; then
  die "${TRUNK}-এ IP আছে। trunk card-এ কোনো IP থাকা চলবে না (netplan থেকে সরান)।"
fi

NP=/etc/netplan/60-netpulse-trunk.yaml
cat > "$NP" <<EOF
# NetPulse: UniFi trunk — IP ছাড়া শুধু link up। VLAN-গুলো Docker macvlan বানায়।
network:
  version: 2
  ethernets:
    ${TRUNK}:
      dhcp4: false
      dhcp6: false
      accept-ra: false
      link-local: []
      optional: true
EOF
chmod 600 "$NP"
netplan generate 2>/dev/null || warn "netplan generate সতর্কতা দিয়েছে — /etc/netplan দেখুন"
ip link set "$TRUNK" up
sleep 2
if [ "$(cat "/sys/class/net/${TRUNK}/carrier" 2>/dev/null || echo 0)" = "1" ]; then
  ok "${TRUNK} up, link আছে"
else
  warn "${TRUNK}-এ link নেই — Proxmox-এ VM-এর card vmbr1-এ আছে কিনা, আর eno3-এ cable আছে কিনা দেখুন"
fi

# ---------------------------------------------------------------- 2. config তৈরি
say "২. .env থেকে config তৈরি"
python3 scripts/render.py

# container-গুলো যে user হিসেবে চলে, তাকে নিজের ফাইল পড়তে দিন
chown -R 1000:1000 mktxp && chmod 700 mktxp && chmod 600 mktxp/*.conf      # mktxp = uid 1000
chown 65534:65534 alertmanager/alertmanager.yml                            # alertmanager = nobody
chmod 644 alertmanager/netpulse.tmpl blackbox/blackbox.yml prometheus/prometheus.yml
chmod 755 prometheus prometheus/rules prometheus/targets alertmanager
find grafana -type d -exec chmod 755 {} + ; find grafana -type f -exec chmod 644 {} +
ok "ফাইলের অনুমতি ঠিক করা হয়েছে"

# ---------------------------------------------------------------- 3. dashboard
say "৩. UniFi/MikroTik-এর community dashboard"
python3 scripts/download-dashboards.py || warn "dashboard নামানো যায়নি — NetPulse-এর নিজের dashboard তবু চলবে"
find grafana -type f -exec chmod 644 {} +

# ---------------------------------------------------------------- 4. চালু
say "৪. Container চালু"
WAS_RUNNING="$(docker compose ps -q 2>/dev/null | wc -l)"
docker compose pull -q || warn "কিছু image নামানো যায়নি — internet দেখুন"
docker compose up -d --remove-orphans
if [ "$WAS_RUNNING" -gt 0 ]; then
  docker compose restart prometheus alertmanager unpoller mktxp grafana >/dev/null
  ok "নতুন config নিয়ে আবার চালু হলো"
fi
ok "চালু হয়েছে"

# ---------------------------------------------------------------- 5. যাচাই
say "৫. যাচাই (৪৫ সেকেন্ড অপেক্ষা)"
sleep 45
bash scripts/check.sh || true

HOST_IP="$(get_env HOST_IP)"
say "শেষ"
echo "   Grafana:  http://${HOST_IP}:3000   (user: admin, পাসওয়ার্ড: .env-এর GRAFANA_ADMIN_PASSWORD)"
echo "   আবার যাচাই করতে:  sudo bash scripts/check.sh"
