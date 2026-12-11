#!/bin/bash
# Uvozi i aktivira n8n rasporede agenata. Pokreni iz foldera vetrinio-agenti: bash scripts/n8n_rasporedi.sh
set -e
cd "$(dirname "$0")/.."
docker compose up -d n8n
sleep 5
docker compose cp n8n/rasporedi.json n8n:/tmp/rasporedi.json
docker compose exec -T n8n n8n import:workflow --input=/tmp/rasporedi.json
# Aktivacija (n8n 2.x koristi publish, 1.x update --active)
docker compose exec -T n8n n8n publish:workflow --id=vetrinioRasporedi01 2>/dev/null \
  || docker compose exec -T n8n n8n update:workflow --id=vetrinioRasporedi01 --active=true
docker compose restart n8n
sleep 8
echo "== Workflowi u n8n:"
docker compose exec -T n8n n8n list:workflow --active=true || docker compose exec -T n8n n8n list:workflow
echo "GOTOVO: rasporedi su aktivni."
