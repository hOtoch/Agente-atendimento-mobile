#!/usr/bin/env bash
# Restaura um backup do R2 (criado por infra/prod/backup.sh). Roda NA VPS, como root.
#
#   restaurar.sh <AAAA-MM-DD> [--banco NOME] [--midias DESTINO] [--sobre-producao CONFIRMO]
#
# Padrao (seguro): cria o banco novo `restauracao_AAAA_MM_DD` dentro do mesmo Postgres, restaura a copia
# nele e imprime as contagens de lojas, leads e mensagens para conferir. A producao nao e tocada.
# `--banco NOME`: usa outro nome para esse banco de conferencia.
# `--sobre-producao CONFIRMO`: restaura POR CIMA do banco de producao (pg_restore --clean). So com a palavra
#   exata CONFIRMO. Para atendimento-api e atendimento-worker antes e sobe depois; se a restauracao
#   falhar, os servicos ficam parados (nao sobem sobre um banco pela metade) e o script diz o comando.
# `--midias DESTINO`: copia o espelho de midias (r2cripto:midias) para a pasta DESTINO.
# Saida: 0 ok, 1 falha (inclusive copia inexistente), 2 uso errado.
#
# Variaveis (as que importam para teste): BACKUP_BASE (padrao /opt/atendimento) e BACKUP_ENV (padrao
# $BACKUP_BASE/shared/backup.env). O remoto crypt e a senha dele ficam no rclone.conf do dono.
set -euo pipefail

BASE="${BACKUP_BASE:-/opt/atendimento}"
SHARED="$BASE/shared"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE=(docker compose -f "$RAIZ/infra/docker-compose.yml" -f "$RAIZ/infra/prod/docker-compose.prod.yml"
  --env-file "$SHARED/.env")
SERVICOS=(atendimento-api atendimento-worker)

uso() {
  echo "uso: restaurar.sh <AAAA-MM-DD> [--banco NOME] [--midias DESTINO] [--sobre-producao CONFIRMO]" >&2
  exit 2
}

valor_env() {
  local v
  v="$(grep -E "^$1=" "$SHARED/.env" 2>/dev/null | tail -n 1 | cut -d= -f2- || true)"
  v="${v%\"}"
  v="${v#\"}"
  v="${v%\'}"
  v="${v#\'}"
  printf '%s' "${v:-$2}"
}

DATA=""
BANCO=""
BANCO_INFORMADO=0
MIDIAS_DESTINO=""
SOBRE_PRODUCAO=0
while [ $# -gt 0 ]; do
  case "$1" in
    --banco)
      [ $# -ge 2 ] || uso
      BANCO="$2"
      BANCO_INFORMADO=1
      shift 2
      ;;
    --midias)
      [ $# -ge 2 ] || uso
      MIDIAS_DESTINO="$2"
      shift 2
      ;;
    --sobre-producao)
      if [ "${2:-}" != "CONFIRMO" ]; then
        echo "--sobre-producao sobrescreve o banco de producao: repita com a palavra exata CONFIRMO" \
          "(--sobre-producao CONFIRMO)." >&2
        exit 2
      fi
      SOBRE_PRODUCAO=1
      shift 2
      ;;
    -*) uso ;;
    *)
      [ -z "$DATA" ] || uso
      DATA="$1"
      shift
      ;;
  esac
done

if ! [[ "$DATA" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || ! date -d "$DATA" +%F >/dev/null 2>&1; then
  echo "data invalida: '$DATA' (use AAAA-MM-DD)" >&2
  exit 2
fi
if [ "$SOBRE_PRODUCAO" = 1 ] && [ "$BANCO_INFORMADO" = 1 ]; then
  echo "--banco e --sobre-producao nao se combinam" >&2
  exit 2
fi
if [ "$BANCO_INFORMADO" = 1 ] && ! [[ "$BANCO" =~ ^[a-z_][a-z0-9_]*$ ]]; then
  echo "nome de banco invalido: '$BANCO' (minusculas, numeros e _; nao comeca com numero)" >&2
  exit 2
fi

BACKUP_ENV="${BACKUP_ENV:-$SHARED/backup.env}"
if [ -f "$BACKUP_ENV" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$BACKUP_ENV"
  set +a
fi
REMOTO="${BACKUP_REMOTO:-r2cripto}"
PGUSER="$(valor_env POSTGRES_USER atendimento)"
PGPRODUCAO="$(valor_env POSTGRES_DB atendimento)"
ARQUIVO="$REMOTO:banco/$DATA.dump"

if [ -z "$(rclone lsf "$ARQUIVO" 2>/dev/null || true)" ]; then
  echo "nao ha copia de $DATA em $ARQUIVO (confira as datas com: rclone lsf $REMOTO:banco)" >&2
  exit 1
fi

psql_banco() { # banco, argumentos do psql...
  local banco="$1"
  shift
  "${COMPOSE[@]}" exec -T postgres psql -U "$PGUSER" -d "$banco" -v ON_ERROR_STOP=1 "$@"
}

if [ "$SOBRE_PRODUCAO" = 1 ]; then
  DESTINO="$PGPRODUCAO"
  echo "restaurando $DATA SOBRE a producao ($DESTINO); parando ${SERVICOS[*]}"
  systemctl stop "${SERVICOS[@]}"
  if ! rclone cat "$ARQUIVO" |
    "${COMPOSE[@]}" exec -T postgres pg_restore -U "$PGUSER" -d "$DESTINO" --clean --if-exists --no-owner; then
    echo "FALHA ao restaurar. Os servicos continuam PARADOS (o banco pode estar pela metade)." >&2
    echo "Depois de conferir: systemctl start ${SERVICOS[*]}" >&2
    exit 1
  fi
else
  DESTINO="${BANCO:-restauracao_${DATA//-/_}}"
  echo "restaurando $DATA no banco novo $DESTINO (a producao nao e tocada)"
  psql_banco postgres -c "CREATE DATABASE \"$DESTINO\""
  rclone cat "$ARQUIVO" |
    "${COMPOSE[@]}" exec -T postgres pg_restore -U "$PGUSER" -d "$DESTINO" --no-owner
fi

echo "contagens em $DESTINO:"
for tabela in lojas leads mensagens; do
  n="$(psql_banco "$DESTINO" -At -c "select count(*) from $tabela")"
  echo "  $tabela: $n"
done

if [ "$SOBRE_PRODUCAO" = 1 ]; then
  systemctl start "${SERVICOS[@]}"
  echo "servicos no ar de novo."
fi

if [ -n "$MIDIAS_DESTINO" ]; then
  echo "midias: copiando $REMOTO:midias para $MIDIAS_DESTINO"
  rclone copy "$REMOTO:midias" "$MIDIAS_DESTINO"
fi
echo "ok"
