#!/usr/bin/env bash
# backup.sh-এর ফাইল থেকে নতুন VM-এ সব ফিরিয়ে আনে।
# ব্যবহার:  sudo bash scripts/restore.sh netpulse-backup-<তারিখ>.tar.gz
# এরপর .env-এ HOST_IP/TRUNK_IF মিলিয়ে  sudo ./setup.sh  চালান।
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
[ "$(id -u)" -eq 0 ] || { echo "sudo দিয়ে চালান"; exit 1; }
SRC="$(readlink -f "${1:?ব্যাকআপ ফাইলের নাম দিন}")"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
tar -xzf "$SRC" -C "$WORK"
if [ -f .env ]; then cp .env ".env.before-restore"; chmod 600 .env.before-restore; fi
cp "$WORK/env" .env && chmod 600 .env
echo "✓ .env ফিরল (আগেরটা থাকলে .env.before-restore নামে রাখা আছে)"
[ -f docker-compose.yml ] && docker compose down >/dev/null 2>&1 || true
for v in prom_data grafana_data am_data; do
  [ -f "$WORK/$v.tar.gz" ] || continue
  docker volume create --label com.docker.compose.project=netpulse --label com.docker.compose.volume="$v" "netpulse_$v" >/dev/null
  docker run --rm -v "netpulse_$v:/dst" -v "$WORK:/in:ro" alpine \
    sh -c "find /dst -mindepth 1 -delete; tar -xzf /in/$v.tar.gz -C /dst"
  echo "   ✓ $v"
done
echo
echo "এখন: nano .env  →  HOST_IP (নতুন VM-এর IP) আর TRUNK_IF=auto মিলিয়ে নিন, তারপর  sudo ./setup.sh"
