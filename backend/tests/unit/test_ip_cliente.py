"""IP do cliente para o limite de login: X-Real-IP (Caddy atras da Cloudflare) > XFF > conexao."""

from starlette.requests import Request

from app.adapters.inbound.http.auth import _ip_cliente
from app.infra.settings import Settings


def _req(headers: dict[str, str], host: str | None = "10.0.0.1") -> Request:
    escopo = {
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": (host, 1234) if host else None,
    }
    return Request(escopo)


def _s(confiar: bool) -> Settings:
    return Settings(confiar_proxy=confiar)


def test_x_real_ip_vence_o_xff() -> None:
    r = _req({"X-Real-IP": " 9.9.9.9 ", "X-Forwarded-For": "1.1.1.1, 172.16.0.1"})
    assert _ip_cliente(r, _s(True)) == "9.9.9.9"


def test_sem_x_real_ip_usa_o_ultimo_do_xff() -> None:
    assert _ip_cliente(_req({"X-Forwarded-For": "1.1.1.1, 2.2.2.2"}), _s(True)) == "2.2.2.2"


def test_x_real_ip_vazio_cai_no_xff() -> None:
    r = _req({"X-Real-IP": "  ", "X-Forwarded-For": "1.1.1.1"})
    assert _ip_cliente(r, _s(True)) == "1.1.1.1"


def test_sem_cabecalhos_usa_a_conexao() -> None:
    assert _ip_cliente(_req({}), _s(True)) == "10.0.0.1"


def test_sem_confiar_proxy_ignora_os_dois() -> None:
    r = _req({"X-Real-IP": "9.9.9.9", "X-Forwarded-For": "1.1.1.1"})
    assert _ip_cliente(r, _s(False)) == "10.0.0.1"


def test_sem_cliente_devolve_none() -> None:
    assert _ip_cliente(_req({}, host=None), _s(False)) is None
