#!/usr/bin/env bash
# নতুন Ubuntu 22.04/24.04 VM-এ Docker Engine + Compose plugin বসায় (Docker-এর অফিসিয়াল apt repo থেকে)।
# ব্যবহার:  sudo bash scripts/install-docker.sh
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "sudo দিয়ে চালান"; exit 1; }
if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
  echo "Docker আগেই আছে: $(docker --version)"; exit 0
fi
# shellcheck source=/dev/null
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || { echo "এই script শুধু Ubuntu-র জন্য। অন্য OS-এ docs.docker.com দেখুন।"; exit 1; }
apt-get update -q
apt-get install -y -q ca-certificates curl python3
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -q
apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
echo "✓ $(docker --version), $(docker compose version --short)"
