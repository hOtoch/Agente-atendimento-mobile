"""`infra/prod/cloudflare-ips.sh`: IPs da Cloudflare no Caddy e no ufw (spec 027, T3).

`curl`, `ufw` e `systemctl` sao falsos num PATH temporario (so registram o que receberam) e os
caminhos vao para uma pasta temporaria. Nada toca a VPS nem a rede.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "infra" / "prod" / "cloudflare-ips.sh"
SERVICO = RAIZ / "infra" / "prod" / "atendimento-cloudflare-ips.service"
TIMER = RAIZ / "infra" / "prod" / "atendimento-cloudflare-ips.timer"

V4 = [f"10.{n}.0.0/16" for n in range(1, 13)]  # 12 faixas (o minimo aceito e 10)
V6 = ["2400:cb00::/32", "2606:4700::/32"]

CURL_FALSO = """#!/usr/bin/env bash
echo "curl $*" >> "$FAKE/curl.log"
for ultimo; do :; done
case "$ultimo" in
  */ips-v4) arq="$FAKE/v4.txt" ;;
  */ips-v6) arq="$FAKE/v6.txt" ;;
  *) exit 6 ;;
esac
[ -f "$arq" ] || exit 22
cat "$arq"
"""

UFW_FALSO = """#!/usr/bin/env bash
echo "$*" >> "$FAKE/ufw.log"
if [ "$1" = "show" ] && [ "$2" = "added" ]; then
  [ -f "$FAKE/ufw_added.txt" ] && cat "$FAKE/ufw_added.txt"
  exit 0
fi
exit 0
"""

SYSTEMCTL_FALSO = """#!/usr/bin/env bash
echo "$*" >> "$FAKE/systemctl.log"
[ -f "$FAKE/systemctl_falha" ] && exit 1
exit 0
"""


class Ambiente:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.fake = base / "fake"
        self.bin = base / "bin"
        self.caddy = base / "caddy" / "cloudflare"
        self.fake.mkdir()
        self.bin.mkdir()
        for nome, corpo in (
            ("curl", CURL_FALSO),
            ("ufw", UFW_FALSO),
            ("systemctl", SYSTEMCTL_FALSO),
        ):
            arq = self.bin / nome
            arq.write_text(corpo, encoding="utf-8")
            arq.chmod(arq.stat().st_mode | stat.S_IEXEC)
        self.listas(V4, V6)

    def listas(self, v4: list[str] | str, v6: list[str] | str) -> None:
        for nome, valor in (("v4.txt", v4), ("v6.txt", v6)):
            texto = valor if isinstance(valor, str) else "\n".join(valor) + "\n"
            (self.fake / nome).write_text(texto, encoding="utf-8")

    def rodar(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE": str(self.fake),
            "CF_CADDY_DIR": str(self.caddy),
        }
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
            check=False,
        )

    def log(self, nome: str) -> list[str]:
        arq = self.fake / f"{nome}.log"
        return arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []

    @property
    def marca(self) -> Path:
        return self.caddy / "ufw-fechado"

    @property
    def arquivo_caddy(self) -> Path:
        return self.caddy / "ips.caddy"


@pytest.fixture
def amb(tmp_path: Path) -> Ambiente:
    return Ambiente(tmp_path)


def _nada_mudou(amb: Ambiente) -> None:
    assert not amb.arquivo_caddy.exists()
    assert amb.log("ufw") == []
    assert amb.log("systemctl") == []


# --- listas validas --------------------------------------------------------------------


def test_gera_o_trecho_do_caddy_com_todas_as_faixas(amb: Ambiente) -> None:
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    texto = amb.arquivo_caddy.read_text(encoding="utf-8")
    assert "client_ip_headers CF-Connecting-IP" in texto
    linha = next(x for x in texto.splitlines() if x.strip().startswith("trusted_proxies static"))
    for faixa in [*V4, *V6]:
        assert faixa in linha.split()
    # Nenhum arquivo temporario sobra na pasta (escrita atomica).
    assert sorted(p.name for p in amb.caddy.iterdir()) == ["ips.caddy", "ufw-fechado"]


def test_baixa_as_duas_listas_oficiais_com_curl_fsS(amb: Ambiente) -> None:
    amb.rodar()
    chamadas = amb.log("curl")
    assert any(c.endswith("https://www.cloudflare.com/ips-v4") for c in chamadas)
    assert any(c.endswith("https://www.cloudflare.com/ips-v6") for c in chamadas)
    assert all("-fsS" in c for c in chamadas)


def test_libera_cada_faixa_em_80_e_443_e_remove_o_acesso_geral_por_ultimo(amb: Ambiente) -> None:
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    ufw = amb.log("ufw")
    for faixa in [*V4, *V6]:
        assert f"allow from {faixa} to any port 80,443 proto tcp comment cloudflare" in ufw, faixa
    assert "delete allow 80/tcp" in ufw
    assert "delete allow 443/tcp" in ufw
    ultimo_allow = max(i for i, x in enumerate(ufw) if x.startswith("allow from"))
    assert ultimo_allow < ufw.index("delete allow 80/tcp")
    assert ultimo_allow < ufw.index("delete allow 443/tcp")


def test_ssh_nunca_e_tocado(amb: Ambiente) -> None:
    amb.rodar()
    amb.rodar("--abrir")
    for linha in amb.log("ufw"):
        assert not re.search(r"\b22\b", linha)
        assert "OpenSSH" not in linha
        assert "ssh" not in linha.lower()
        assert "reset" not in linha
        assert "disable" not in linha


def test_recarrega_o_caddy_so_quando_o_arquivo_mudou(amb: Ambiente) -> None:
    amb.rodar()
    assert amb.log("systemctl") == ["reload caddy"]
    amb.rodar()
    assert amb.log("systemctl") == ["reload caddy"]  # segunda vez: igual, sem novo reload
    amb.listas([*V4, "10.99.0.0/16"], V6)
    amb.rodar()
    assert amb.log("systemctl") == ["reload caddy", "reload caddy"]


def test_remove_as_regras_cloudflare_que_sairam_da_lista(amb: Ambiente) -> None:
    (amb.fake / "ufw_added.txt").write_text(
        "Added user rules (see 'ufw status' for running firewall):\n"
        "ufw allow from 10.1.0.0/16 to any port 80,443 proto tcp comment 'cloudflare'\n"
        "ufw allow from 172.99.0.0/16 to any port 80,443 proto tcp comment 'cloudflare'\n"
        "ufw allow from 2a00:1::/32 to any port 80,443 proto tcp comment 'cloudflare'\n"
        "ufw allow OpenSSH\n"
        "ufw allow from 203.0.113.0/24 to any port 9000 proto tcp\n",
        encoding="utf-8",
    )
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    ufw = amb.log("ufw")
    assert "delete allow from 172.99.0.0/16 to any port 80,443 proto tcp" in ufw
    assert "delete allow from 2a00:1::/32 to any port 80,443 proto tcp" in ufw
    # Faixa que continua na lista, regra do SSH e regra alheia nao sao removidas.
    apagadas = [x for x in ufw if x.startswith("delete allow from")]
    assert len(apagadas) == 2
    assert not any("OpenSSH" in x for x in ufw)


def test_aceita_linhas_em_branco_e_fim_de_linha_windows(amb: Ambiente) -> None:
    amb.listas("\r\n".join(V4) + "\r\n\r\n", "\n" + "\n".join(V6) + "\n\n")
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    assert "10.1.0.0/16" in amb.arquivo_caddy.read_text(encoding="utf-8")


def test_falha_no_reload_restaura_o_arquivo_e_nao_mexe_no_ufw(amb: Ambiente) -> None:
    amb.rodar()
    antes = amb.arquivo_caddy.read_text(encoding="utf-8")
    (amb.fake / "ufw.log").unlink()
    (amb.fake / "systemctl_falha").write_text("", encoding="utf-8")
    amb.listas([*V4, "10.99.0.0/16"], V6)
    r = amb.rodar()
    assert r.returncode != 0
    assert amb.arquivo_caddy.read_text(encoding="utf-8") == antes
    assert amb.log("ufw") == []


# --- listas invalidas: nada muda -------------------------------------------------------


@pytest.mark.parametrize(
    ("v4", "v6"),
    [
        ("", "\n".join(V6)),  # v4 vazia
        ("\n".join(V4), ""),  # v6 vazia
        ("\n".join(V4[:9]), "\n".join(V6)),  # menos de 10 faixas IPv4
        ("<html>erro 503</html>", "\n".join(V6)),  # lixo
        ("\n".join([*V4, "isto nao e cidr"]), "\n".join(V6)),  # uma linha ruim no meio
        ("\n".join([*V4, "10.0.0.0"]), "\n".join(V6)),  # sem prefixo
        ("\n".join([*V4, "300.1.1.0/24"]), "\n".join(V6)),  # octeto invalido
        ("\n".join([*V4, "10.0.0.0/33"]), "\n".join(V6)),  # prefixo invalido
        ("\n".join(V4), "\n".join([*V6, "zzzz::/32"])),  # v6 com lixo
        ("\n".join(V4), "\n".join(["10.1.0.0/16"])),  # lista v6 sem faixa IPv6
    ],
)
def test_lista_invalida_sai_com_erro_sem_mexer_em_nada(amb: Ambiente, v4: str, v6: str) -> None:
    amb.listas(v4, v6)
    r = amb.rodar()
    assert r.returncode != 0
    assert r.stderr.strip()
    _nada_mudou(amb)


def test_curl_falhando_sai_com_erro_sem_mexer_em_nada(amb: Ambiente) -> None:
    (amb.fake / "v6.txt").unlink()
    r = amb.rodar()
    assert r.returncode != 0
    _nada_mudou(amb)


def test_lista_invalida_nao_apaga_o_arquivo_nem_as_regras_que_ja_existem(amb: Ambiente) -> None:
    amb.rodar()
    antes = amb.arquivo_caddy.read_text(encoding="utf-8")
    (amb.fake / "ufw.log").unlink()
    (amb.fake / "systemctl.log").unlink()
    amb.listas("", "")
    r = amb.rodar()
    assert r.returncode != 0
    assert amb.arquivo_caddy.read_text(encoding="utf-8") == antes
    assert amb.log("ufw") == []
    assert amb.log("systemctl") == []


# --- --abrir ---------------------------------------------------------------------------


def test_abrir_reabre_80_e_443_para_todos_sem_baixar_nada(amb: Ambiente) -> None:
    r = amb.rodar("--abrir")
    assert r.returncode == 0, r.stderr
    ufw = amb.log("ufw")
    assert "allow 80/tcp" in ufw
    assert "allow 443/tcp" in ufw
    assert not any(x.startswith("delete") for x in ufw)
    assert amb.log("curl") == []
    assert not amb.arquivo_caddy.exists()


def test_argumento_desconhecido_sai_com_erro_sem_mexer_em_nada(amb: Ambiente) -> None:
    r = amb.rodar("--qualquer")
    assert r.returncode != 0
    _nada_mudou(amb)


# --- units do systemd ------------------------------------------------------------------


def test_service_e_oneshot_e_so_roda_com_a_pasta_da_cloudflare() -> None:
    texto = SERVICO.read_text(encoding="utf-8")
    assert "Type=oneshot" in texto
    assert "ExecStart=/usr/local/sbin/cloudflare-ips --timer" in texto
    # Sem a pasta (o dono ainda nao ligou a Cloudflare) o ufw fica intocado.
    assert "ConditionPathIsDirectory=/etc/caddy/cloudflare" in texto


def test_timer_e_semanal_e_persistente() -> None:
    texto = TIMER.read_text(encoding="utf-8")
    assert "OnCalendar=weekly" in texto
    assert "Persistent=true" in texto
    assert "WantedBy=timers.target" in texto
    assert "Unit=atendimento-cloudflare-ips.service" in texto or "[Timer]" in texto


def test_abrir_remove_a_marca_para_o_timer_nao_fechar_de_novo(amb: Ambiente) -> None:
    """`--abrir` mantém 80/443 abertas de vez: tira a marca, e o timer volta a agir só no Caddy.
    Não manda `disable` nem apagar a pasta (o deploy religa todo timer)."""
    amb.rodar()
    assert amb.marca.exists()
    r = amb.rodar("--abrir")
    assert r.returncode == 0, r.stderr
    assert not amb.marca.exists()
    saida = r.stdout + r.stderr
    assert "timer nao fecha de novo" in saida
    assert "rodar cloudflare-ips" in saida or "rode cloudflare-ips" in saida
    assert "disable" not in saida
    assert "rm -rf" not in saida
    assert "disable" not in SCRIPT.read_text()


# --- --so-caddy, completo e --timer ----------------------------------------------------


def test_so_caddy_grava_o_trecho_e_recarrega_sem_tocar_no_ufw_nem_criar_a_marca(
    amb: Ambiente,
) -> None:
    r = amb.rodar("--so-caddy")
    assert r.returncode == 0, r.stderr
    texto = amb.arquivo_caddy.read_text(encoding="utf-8")
    assert "trusted_proxies static" in texto
    assert amb.log("systemctl") == ["reload caddy"]
    assert amb.log("ufw") == []
    assert not amb.marca.exists()


def test_completo_cria_a_marca_de_ufw_fechado_fora_do_glob_do_caddy(amb: Ambiente) -> None:
    r = amb.rodar()
    assert r.returncode == 0, r.stderr
    assert amb.marca.exists()
    # O Caddyfile importa /etc/caddy/cloudflare/*.caddy: a marca nao pode casar com o glob.
    assert not amb.marca.name.endswith(".caddy")
    assert amb.log("ufw") != []


def test_timer_sem_marca_age_so_no_caddy(amb: Ambiente) -> None:
    r = amb.rodar("--timer")
    assert r.returncode == 0, r.stderr
    assert amb.arquivo_caddy.exists()
    assert amb.log("ufw") == []
    assert not amb.marca.exists()


def test_timer_com_marca_age_como_o_completo(amb: Ambiente) -> None:
    amb.caddy.mkdir(parents=True)
    amb.marca.write_text("", encoding="utf-8")
    r = amb.rodar("--timer")
    assert r.returncode == 0, r.stderr
    ufw = amb.log("ufw")
    assert "delete allow 80/tcp" in ufw
    assert amb.marca.exists()


@pytest.mark.parametrize("modo", ["--so-caddy", "--timer"])
def test_lista_invalida_nos_outros_modos_tambem_nao_mexe_em_nada(amb: Ambiente, modo: str) -> None:
    amb.listas("", "")
    r = amb.rodar(modo)
    assert r.returncode != 0
    _nada_mudou(amb)
    assert not amb.marca.exists()
