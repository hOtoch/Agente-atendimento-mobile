"""`infra/prod/Caddyfile`: Caddy atras da Cloudflare (spec 027, T3).

Os testes leem o texto. A regra que importa: sem os arquivos da Cloudflare na VPS o Caddy se
comporta como antes (ACME, sem proxy confiavel), porque os dois `import` sao com glob (o Caddy so
avisa no log quando o glob nao casa arquivo: `caddyfile/parse.go` e docs da diretiva `import`).
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
CADDYFILE = (RAIZ / "infra" / "prod" / "Caddyfile").read_text(encoding="utf-8")


def _linhas_uteis() -> list[str]:
    return [
        linha.strip()
        for linha in CADDYFILE.splitlines()
        if linha.strip() and not linha.strip().startswith("#")
    ]


def test_primeira_linha_util_e_o_bloco_global_e_o_site_continua_com_dominio() -> None:
    # O deploy-remoto troca `^DOMINIO {` pelo dominio real; precisa existir exatamente assim.
    assert re.search(r"^DOMINIO \{$", CADDYFILE, flags=re.MULTILINE)
    # O bloco de opcoes globais vem antes do site.
    assert _linhas_uteis()[0] == "{"
    assert CADDYFILE.index("servers {") < CADDYFILE.index("DOMINIO {")


def test_import_da_cloudflare_nas_opcoes_globais_com_glob() -> None:
    bloco = re.search(r"servers \{(.*?)\n\t\}", CADDYFILE, flags=re.DOTALL)
    assert bloco is not None
    assert "import /etc/caddy/cloudflare/*.caddy" in bloco.group(1)


def test_import_do_certificado_de_origem_no_site_com_glob() -> None:
    site = CADDYFILE[CADDYFILE.index("DOMINIO {") :]
    assert "import /etc/caddy/origem/*.caddy" in site


def test_api_recebe_o_ip_real_em_x_real_ip_e_mantem_o_sse_sem_buffer() -> None:
    assert "header_up X-Real-IP {client_ip}" in CADDYFILE
    assert "flush_interval -1" in CADDYFILE
    assert "handle_path /api/*" in CADDYFILE
    # O header_up e o flush_interval estao no mesmo reverse_proxy da API (8000).
    proxy_api = re.search(
        r"reverse_proxy 127\.0\.0\.1:8000 \{(.*?)\n\t\t\}", CADDYFILE, flags=re.DOTALL
    )
    assert proxy_api is not None
    assert "header_up X-Real-IP {client_ip}" in proxy_api.group(1)
    assert "flush_interval -1" in proxy_api.group(1)


def test_painel_continua_em_3000() -> None:
    assert "reverse_proxy 127.0.0.1:3000" in CADDYFILE


def test_nenhum_trecho_da_cloudflare_fica_fixo_no_arquivo() -> None:
    # trusted_proxies e o certificado vem de arquivos gerados/colocados na VPS, nunca do repo.
    assert "trusted_proxies" not in "\n".join(_linhas_uteis())
    assert not re.search(r"^\s*tls\b", CADDYFILE, flags=re.MULTILINE)
