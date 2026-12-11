"""Binarios falsos (`docker`, `rclone`, `curl`, `systemctl`) dos testes de backup e restauracao.

Cada falso registra a chamada em `$FAKE_LOG` (uma linha por chamada: `nome args...`) e usa
`$FAKE_DIR/remoto/` como o "R2": `rclone` le e escreve ali. Falhas sao ligadas por variavel de
ambiente (`FALHA_PGDUMP`, `FALHA_RCAT`, `FALHA_MOVETO`, `FALHA_SYNC`, `FALHA_PGRESTORE`,
`FALHA_CURL`). Nada toca rede, Docker ou o R2 de verdade.
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
BACKUP_SH = RAIZ / "infra" / "prod" / "backup.sh"
RESTAURAR_SH = RAIZ / "infra" / "prod" / "restaurar.sh"

DOCKER = r"""#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case "$*" in
  *pg_dump*)
    echo "DUMP-DO-BANCO"
    [ -z "${FALHA_PGDUMP:-}" ] || { echo "pg_dump: erro" >&2; exit 1; }
    ;;
  *pg_restore*)
    cat > "$FAKE_DIR/restore_in"
    [ -z "${FALHA_PGRESTORE:-}" ] || { echo "pg_restore: erro" >&2; exit 1; }
    ;;
  *"count(*) from lojas"*) echo 3 ;;
  *"count(*) from leads"*) echo 12 ;;
  *"count(*) from mensagens"*) echo 40 ;;
esac
exit 0
"""

RCLONE = r"""#!/usr/bin/env bash
echo "rclone $*" >> "$FAKE_LOG"
mapa() { printf '%s/remoto/%s' "$FAKE_DIR" "${1#*:}"; }
cmd="$1"; shift
args=()
for a in "$@"; do case "$a" in -*) ;; *) args+=("$a") ;; esac; done
# flags (-*) ficam fora de `args`; valores de flag entram, mas so importam o 1o, o 2o e o ultimo
case "$cmd" in
  rcat)
    d="$(mapa "${args[0]}")"; mkdir -p "$(dirname "$d")"; cat > "$d"
    [ -z "${FALHA_RCAT:-}" ] || { echo "rclone: erro de envio" >&2; exit 1; } ;;
  moveto)
    [ -z "${FALHA_MOVETO:-}" ] || exit 1
    mv "$(mapa "${args[0]}")" "$(mapa "${args[1]}")" ;;
  sync)
    [ -z "${FALHA_SYNC:-}" ] || { echo "rclone: erro no sync" >&2; exit 1; } ;;
  copy) ;;
  cat)
    f="$(mapa "${args[0]}")"; [ -f "$f" ] || exit 3; cat "$f" ;;
  lsf)
    alvo="$(mapa "${args[-1]}")"
    if [ -f "$alvo" ]; then
      printf '%s;%s\n' "$(stat -c %s "$alvo")" "$(basename "$alvo")"
    elif [ -d "$alvo" ]; then
      for e in "$alvo"/*; do
        [ -e "$e" ] || continue
        if [ -d "$e" ]; then
          case " $* " in *" --files-only "*) ;; *) echo "$(basename "$e")/" ;; esac
        else
          case " $* " in *" --dirs-only "*) ;; *) basename "$e" ;; esac
        fi
      done
    else
      echo "rclone: directory not found" >&2; exit 3
    fi ;;
  deletefile) rm -f "$(mapa "${args[0]}")" ;;
  purge) rm -rf "$(mapa "${args[0]}")" ;;
esac
exit 0
"""

CURL = r"""#!/usr/bin/env bash
echo "curl $*" >> "$FAKE_LOG"
[ -z "${FALHA_CURL:-}" ] || exit 22
exit 0
"""

SYSTEMCTL = r"""#!/usr/bin/env bash
echo "systemctl $*" >> "$FAKE_LOG"
exit 0
"""


class Ambiente:
    """Pasta temporaria com os falsos no PATH, `shared/`, o `.env` e o `backup.env`."""

    def __init__(self, raiz: Path, *, healthcheck: str | None = "https://hc.test/abc") -> None:
        self.raiz = raiz
        self.fake = raiz / "fake"
        self.bin = raiz / "bin"
        self.base = raiz / "opt"
        self.shared = self.base / "shared"
        self.log = self.fake / "chamadas.log"
        self.remoto = self.fake / "remoto"
        for pasta in (self.fake, self.bin, self.shared / "midias", self.remoto):
            pasta.mkdir(parents=True, exist_ok=True)
        self.log.touch()
        for nome, corpo in (
            ("docker", DOCKER),
            ("rclone", RCLONE),
            ("curl", CURL),
            ("systemctl", SYSTEMCTL),
        ):
            f = self.bin / nome
            f.write_text(corpo)
            f.chmod(f.stat().st_mode | stat.S_IEXEC)
        (self.shared / ".env").write_text(
            "POSTGRES_USER=usuario_pg\nPOSTGRES_PASSWORD=segredo\nPOSTGRES_DB=banco_pg\n"
        )
        linhas = ["RCLONE_CONFIG=" + str(self.shared / "rclone.conf"), "BACKUP_REMOTO=r2cripto"]
        if healthcheck:
            linhas.append(f"BACKUP_HEALTHCHECK_URL={healthcheck}")
        self.backup_env = self.shared / "backup.env"
        self.backup_env.write_text("\n".join(linhas) + "\n")

    def env(self, **extra: str) -> dict[str, str]:
        e = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.raiz),
            "FAKE_DIR": str(self.fake),
            "FAKE_LOG": str(self.log),
            "BACKUP_BASE": str(self.base),
            "BACKUP_ENV": str(self.backup_env),
            "BACKUP_HOJE": "2026-12-11",
        }
        e.update(extra)
        return e

    def rodar(self, script: Path, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(script), *args],
            capture_output=True,
            text=True,
            env=self.env(**extra),
            timeout=60,
            check=False,
        )

    def chamadas(self) -> list[str]:
        return self.log.read_text().splitlines()

    def sem(self, prefixo: str) -> list[str]:
        return [c for c in self.chamadas() if c.startswith(prefixo)]

    def arquivo_remoto(self, caminho: str) -> Path:
        return self.remoto / caminho
