#!/usr/bin/env bash
# Gerencia a infra local. Rode no WSL, da raiz do repo (~/projetos/ps-power): bash infra/dev.sh up
set -eu
cd "$(dirname "$0")/.."
ENVARGS=""
[ -f .env ] && ENVARGS="--env-file .env"
# A API roda no mesmo lugar que o Docker (WSL ou Linux), entao o webhook da Evolution usa o
# `host-gateway` padrao do compose. API_HOST_IP so serve para apontar para outro host (ex.: uma API
# rodando no Windows: API_HOST_IP="$(ip route | awk '/^default/ {print $3; exit}')" bash infra/dev.sh up).
dc() { docker compose -f infra/docker-compose.yml $ENVARGS "$@"; }

case "${1:-}" in
  up)    dc up -d --wait ;;
  down)  dc down ;;
  logs)  shift; dc logs -f --tail=100 "$@" ;;
  ps)    dc ps ;;
  reset) dc down --volumes && dc up -d --wait ;;
  *) echo "uso: dev.sh {up|down|logs [servico]|ps|reset}"; exit 2 ;;
esac
