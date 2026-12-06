#!/usr/bin/env bash
# Receptor do deploy, na VPS (como root). E o "comando forcado" da chave SSH do CD, em /root/.ssh/authorized_keys:
#   command="/usr/local/sbin/receber-deploy",no-pty,no-port-forwarding,no-agent-forwarding,no-X11-forwarding ssh-ed25519 AAAA... cd-github
# Assim a chave nao abre shell: so entende dois pedidos, lidos de $SSH_ORIGINAL_COMMAND.
#   versao                          imprime o commit publicado (SHA completo; so o sha7 sem REVISION; vazio se legado)
#   implantar <sha40> <dominio>     le um tar do stdin (app.tar.gz + next.tar.gz), extrai o release, grava REVISION
#                                   e roda infra/prod/deploy-remoto.sh; o codigo de saida dele volta para o CD
# Qualquer outra coisa sai com erro, sem executar nada. RECEPTOR_BASE troca a base so nos testes (o sshd nao
# repassa variaveis do cliente, entao em producao vale sempre /opt/atendimento).
set -euo pipefail

BASE="${RECEPTOR_BASE:-/opt/atendimento}"
PEDIDO="${SSH_ORIGINAL_COMMAND:-}"

recusar() {
  echo "receber-deploy: $*" >&2
  exit 2
}

case "$PEDIDO" in
  *$'\n'* | *$'\r'*) recusar "pedido invalido" ;;
esac
read -r -a PARTES <<<"$PEDIDO" || true

versao() {
  local app="$BASE/app" sha="" nome
  if [ -f "$app/REVISION" ]; then
    sha="$(head -n 1 "$app/REVISION" | tr -d '[:space:]')"
  elif [ -L "$app" ]; then
    nome="$(basename "$(readlink -f "$app")")"
    if [[ "$nome" =~ ^[0-9]{8}-[0-9]{6}-([0-9a-f]{7})$ ]]; then
      sha="${BASH_REMATCH[1]}"
    fi
  fi
  printf '%s\n' "$sha"
}

implantar() {
  local sha="$1" dominio="$2" release tmp codigo=0
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || recusar "sha invalido"
  [[ "$dominio" =~ ^[a-z0-9.-]+$ ]] || recusar "dominio invalido"

  release="$BASE/releases/$(date +%Y%m%d-%H%M%S)-${sha:0:7}"
  mkdir -p "$BASE/releases"
  tmp="$(mktemp -d "$BASE/.receptor.XXXXXX")"
  # shellcheck disable=SC2064
  trap "rm -rf '$tmp'" EXIT

  # Pacote: tar com app.tar.gz (raiz do release) e next.tar.gz (vai para frontend/), layout de release do deploy.
  tar -xf - -C "$tmp"
  [ -f "$tmp/app.tar.gz" ] && [ -f "$tmp/next.tar.gz" ] || recusar "pacote incompleto (faltam app.tar.gz e next.tar.gz)"
  mkdir -p "$release/frontend"
  if ! tar -xzf "$tmp/app.tar.gz" -C "$release" || ! tar -xzf "$tmp/next.tar.gz" -C "$release/frontend"; then
    rm -rf "$release"
    recusar "pacote ilegivel"
  fi
  rm -rf "$tmp"
  printf '%s\n' "$sha" >"$release/REVISION"

  bash "$release/infra/prod/deploy-remoto.sh" "$release" "$dominio" </dev/null || codigo=$?
  return "$codigo"
}

case "${PARTES[0]:-}:${#PARTES[@]}" in
  versao:1) versao ;;
  implantar:3) implantar "${PARTES[1]}" "${PARTES[2]}" ;;
  *) recusar "pedido desconhecido" ;;
esac
