#!/usr/bin/env bash
# NetPulse-এর পুরো ব্যাকআপ: .env + Prometheus ডেটা + Grafana + Alertmanager।
# ব্যবহার:  sudo bash scripts/backup.sh [গন্তব্য-ফোল্ডার]      (ডিফল্ট: ./backups)
# ফলাফল:   netpulse-backup-<তারিখ>.tar.gz  — এতে .env আছে, তাই গোপন রাখুন (chmod 600)।
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
[ "$(id -u)" -eq 0 ] || { echo "sudo দিয়ে চালান"; exit 1; }
DEST="${1:-./backups}"; mkdir -p "$DEST"
STAMP="$(date +%Y%m%d-%H%M)"; WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp .env "$WORK/env"
echo "== ডেটা ঠিক রাখতে container থামানো হচ্ছে (১-২ মিনিট)"
docker compose stop >/dev/null
for v in prom_data grafana_data am_data; do
  if docker volume inspect "netpulse_$v" >/dev/null 2>&1; then
    docker run --rm -v "netpulse_$v:/src:ro" -v "$WORK:/out" alpine \
      tar -czf "/out/$v.tar.gz" -C /src .
    echo "   ✓ $v"
  fi
done
docker compose start >/dev/null
OUT="$DEST/netpulse-backup-$STAMP.tar.gz"
tar -czf "$OUT" -C "$WORK" .
chmod 600 "$OUT"
echo "✓ ব্যাকআপ: $OUT ($(du -h "$OUT" | cut -f1))"
