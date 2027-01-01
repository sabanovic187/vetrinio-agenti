#!/bin/bash
# Automatski deploy: kad na GitHubu (main) ima novih izmjena, povuče ih i ponovo podigne servise.
# Jednokratno uključivanje (kao root, iz foldera vetrinio-agenti):  bash scripts/auto_deploy.sh install
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR"
if [ "$1" = "install" ]; then
  command -v crontab >/dev/null || apt-get install -y cron
  systemctl enable --now cron >/dev/null 2>&1 || true
  { crontab -l 2>/dev/null | grep -v auto_deploy.sh || true; echo "*/5 * * * * bash $DIR/scripts/auto_deploy.sh >> /var/log/vetrinio-deploy.log 2>&1"; } | crontab -
  crontab -l | grep -q auto_deploy.sh || { echo "GREŠKA: cron zapis nije upisan"; exit 1; }
  echo "Auto-deploy uključen (provjera svakih 5 min). Log: /var/log/vetrinio-deploy.log"
  exec bash "$0"
fi
exec 9>/tmp/vetrinio-deploy.lock
flock -n 9 || exit 0
git fetch -q origin main
LOCAL=$(git rev-parse HEAD); REMOTE=$(git rev-parse origin/main)
[ "$LOCAL" = "$REMOTE" ] && [ "$1" != "force" ] && exit 0
echo "$(date -Is) deploy $LOCAL -> $REMOTE"
OLD_N8N=$(git rev-parse HEAD:n8n/rasporedi.json)
git merge --ff-only -q origin/main
docker compose up -d --build
if [ "$OLD_N8N" != "$(git rev-parse HEAD:n8n/rasporedi.json)" ]; then bash scripts/n8n_rasporedi.sh; fi
echo "$(date -Is) gotovo"
