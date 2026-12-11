"""`infra/prod/deploy-remoto.sh` instala e liga os timers de `infra/prod` (spec 027, T3).

Os testes leem o script (ele roda como root na VPS e faz muita coisa). O glob dos timers tem de
tolerar zero arquivo (nesta onda o timer do backup pode nao existir) e varios.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
DEPLOY = RAIZ / "infra" / "prod" / "deploy-remoto.sh"
TEXTO = DEPLOY.read_text(encoding="utf-8")


def test_script_continua_com_sintaxe_valida() -> None:
    r = subprocess.run(["bash", "-n", str(DEPLOY)], capture_output=True, check=False)
    assert r.returncode == 0, r.stderr.decode()


def test_instala_os_timers_com_glob_tolerante() -> None:
    assert '"$RELEASE"/infra/prod/*.timer' in TEXTO
    # Glob sem arquivo fica literal: o laco pula o que nao e arquivo.
    trecho = TEXTO[TEXTO.index("*.timer") :]
    assert "[ -f " in trecho.split("done", 1)[0]
    assert "install -m 644" in trecho.split("done", 1)[0]


def test_liga_cada_timer_depois_do_daemon_reload() -> None:
    reload_ = TEXTO.index("systemctl daemon-reload")
    ligar = TEXTO.index("systemctl enable --now")
    assert reload_ < ligar
    # E antes de trocar para o release novo: o deploy so troca o link depois.
    assert ligar < TEXTO.index("trocar para o release novo")


def test_falha_ao_ligar_timer_nao_derruba_o_deploy() -> None:
    linha = next(x for x in TEXTO.splitlines() if "systemctl enable --now" in x)
    assert "||" in linha


def test_instala_o_script_de_ips_da_cloudflare_fora_do_release() -> None:
    # Roda como root pelo timer: nao pode executar de dentro de uma pasta do usuario atendimento.
    assert "infra/prod/cloudflare-ips.sh" in TEXTO
    assert "/usr/local/sbin/cloudflare-ips" in TEXTO


def test_comportamento_de_rollback_e_receptor_preservados() -> None:
    assert "ROLLBACK para" in TEXTO
    assert "/usr/local/sbin/receber-deploy" in TEXTO
    assert 'sed "s/^DOMINIO {/$DOMINIO {/" infra/prod/Caddyfile' in TEXTO
