#!/usr/bin/env bash
# Backup diario (roda pelo timer atendimento-backup.timer, as 3h de Brasilia) para o R2.
#
#   banco/AAAA-MM-DD.dump            pg_dump -Fc, criptografado pelo remoto crypt do rclone
#   midias/                          espelho das midias (fotos e audios do chat)
#   midias-removidas/AAAA-MM-DD/     o que foi apagado na VPS naquele dia (guardado por 6 meses)
#
# Fluxo: avisa o Healthchecks (/start) -> dump para `<data>.dump.parcial` -> promove para `<data>.dump`
# -> sincroniza as midias -> retencao -> avisa o sucesso. Qualquer erro manda /fail e NAO roda a
# retencao (nunca apaga copia velha depois de um backup que falhou). A CHAVE_MESTRA_SEGREDOS e o .env
# nao entram no backup. Retencao e decidida em Python (backend/scripts/backup_retencao.py).
#
# Variaveis (as que importam para teste): BACKUP_BASE (padrao /opt/atendimento), BACKUP_ENV (padrao
# $BACKUP_BASE/shared/backup.env), BACKUP_HOJE (padrao: data de Brasilia), BACKUP_PYTHON (padrao python3).
set -euo pipefail

BASE="${BACKUP_BASE:-/opt/atendimento}"
SHARED="$BASE/shared"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE=(docker compose -f "$RAIZ/infra/docker-compose.yml" -f "$RAIZ/infra/prod/docker-compose.prod.yml"
  --env-file "$SHARED/.env")

log() { printf '%s backup: %s\n' "$(date '+%F %T')" "$*"; }

# Valor de VAR no .env de producao, sem executa-lo (o .env pode ter valores com espacos ou simbolos).
valor_env() {
  local v
  v="$(grep -E "^$1=" "$SHARED/.env" 2>/dev/null | tail -n 1 | cut -d= -f2- || true)"
  v="${v%\"}"
  v="${v#\"}"
  v="${v%\'}"
  v="${v#\'}"
  printf '%s' "${v:-$2}"
}

BACKUP_ENV="${BACKUP_ENV:-$SHARED/backup.env}"
if [ -f "$BACKUP_ENV" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$BACKUP_ENV"
  set +a
fi
REMOTO="${BACKUP_REMOTO:-r2cripto}"
URL="${BACKUP_HEALTHCHECK_URL:-}"
HOJE="${BACKUP_HOJE:-$(TZ=America/Sao_Paulo date +%F)}"
PGUSER="$(valor_env POSTGRES_USER atendimento)"
PGBANCO="$(valor_env POSTGRES_DB atendimento)"
PYTHON="${BACKUP_PYTHON:-python3}"
RETENCAO="$RAIZ/backend/scripts/backup_retencao.py"
MIDIAS="$SHARED/midias"

avisar() {
  [ -n "$URL" ] || return 0
  curl -fsS -m 30 --retry 2 -o /dev/null "$URL$1" || log "aviso: nao consegui chamar $1 do Healthchecks"
  return 0
}

terminou() {
  local rc=$?
  if [ "$rc" -ne 0 ]; then
    log "FALHOU (codigo $rc): nada foi apagado"
    avisar /fail
  fi
}
trap terminou EXIT

[ -n "$URL" ] || log "aviso: BACKUP_HEALTHCHECK_URL vazio; ninguem sera avisado se o backup falhar"
avisar /start
log "inicio ($HOJE)"

log "banco: pg_dump -> $REMOTO:banco/$HOJE.dump.parcial"
"${COMPOSE[@]}" exec -T postgres pg_dump -Fc -U "$PGUSER" "$PGBANCO" |
  rclone rcat "$REMOTO:banco/$HOJE.dump.parcial"
rclone moveto "$REMOTO:banco/$HOJE.dump.parcial" "$REMOTO:banco/$HOJE.dump"
tamanho="$(rclone lsf --format s "$REMOTO:banco/$HOJE.dump" 2>/dev/null | head -n 1 || true)"
log "banco: $HOJE.dump guardado (tamanho: ${tamanho:-desconhecido} bytes)"

[ -d "$MIDIAS" ] || { log "pasta de midias nao existe: $MIDIAS"; exit 1; }
log "midias: sincronizando $MIDIAS"
rclone sync "$MIDIAS" "$REMOTO:midias" --backup-dir "$REMOTO:midias-removidas/$HOJE"

log "retencao"
apagar_banco="$(rclone lsf --files-only "$REMOTO:banco" | "$PYTHON" "$RETENCAO" --tipo banco --hoje "$HOJE")"
while IFS= read -r nome; do
  [ -n "$nome" ] || continue
  log "retencao: apagando banco/$nome"
  rclone deletefile "$REMOTO:banco/$nome"
done <<<"$apagar_banco"

# Restos de envios que falharam em dias anteriores (o de hoje ja foi promovido acima).
parciais="$(rclone lsf --files-only "$REMOTO:banco" | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}\.dump\.parcial$' || true)"
while IFS= read -r nome; do
  [ -n "$nome" ] || continue
  log "retencao: apagando resto banco/$nome"
  rclone deletefile "$REMOTO:banco/$nome"
done <<<"$parciais"

# Pasta que ainda nao existe (nada foi removido ate hoje): o rclone sai com 3; e "nada a apagar".
listar_removidas="$(rclone lsf --dirs-only "$REMOTO:midias-removidas")" || {
  [ "$?" -eq 3 ] && listar_removidas="" || exit 1
}
apagar_midias="$(printf '%s\n' "$listar_removidas" |
  "$PYTHON" "$RETENCAO" --tipo midias-removidas --hoje "$HOJE")"
while IFS= read -r nome; do
  [ -n "$nome" ] || continue
  log "retencao: apagando midias-removidas/$nome"
  rclone purge "$REMOTO:midias-removidas/${nome%/}"
done <<<"$apagar_midias"

avisar ""
log "ok"
