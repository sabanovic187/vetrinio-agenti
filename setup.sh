#!/bin/bash
# Vetrinio: priprema servera (Ubuntu). Pokreni kao root: bash setup.sh
set -e
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive

echo "== 1/5 Sistemski paketi"
apt-get update -y
apt-get install -y git curl ca-certificates openssl

echo "== 2/5 Docker"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh || apt-get install -y docker.io docker-compose-v2
fi
systemctl enable --now docker

echo "== 3/5 Swap 2 GB (server ima 4 GB RAM)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== 4/5 Firewall: otvoren samo SSH"
apt-get install -y ufw
ufw allow OpenSSH >/dev/null
ufw --force enable

echo "== 5/5 .env sa nasumicnim internim lozinkama"
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" .env
  sed -i "s|^AGENCIJA_API_TOKEN=.*|AGENCIJA_API_TOKEN=$(openssl rand -hex 24)|" .env
  sed -i "s|^SKILL_RUNNER_TOKEN=.*|SKILL_RUNNER_TOKEN=$(openssl rand -hex 24)|" .env
  sed -i "s|^SKILL_TOOLS_TOKEN=.*|SKILL_TOOLS_TOKEN=$(openssl rand -hex 24)|" .env
  chmod 600 .env
fi

echo "== Gradim Docker slike (moze trajati 5-15 minuta)"
docker compose build

echo
echo "GOTOVO. Server je spreman."
echo "Sljedeci korak: upisi API kljuceve u fajl .env (nano .env), pa pokreni: docker compose up -d"
