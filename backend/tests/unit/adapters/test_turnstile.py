"""Adaptador do Turnstile com httpx.MockTransport (nunca chama a Cloudflare)."""

from collections.abc import Callable

import httpx

from app.adapters.outbound.auth.turnstile import TurnstileCloudflare
from app.application.auth.modelos import ResultadoVerificacao


def _verificador(
    handler: Callable[[httpx.Request], httpx.Response],
) -> tuple[TurnstileCloudflare, list[httpx.Request]]:
    vistos: list[httpx.Request] = []

    def _h(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return handler(req)

    return TurnstileCloudflare("segredo", transport=httpx.MockTransport(_h)), vistos


async def test_sucesso_aprova_e_envia_segredo_token_e_ip() -> None:
    v, vistos = _verificador(lambda r: httpx.Response(200, json={"success": True}))
    assert await v.verificar("tok", "1.2.3.4") == ResultadoVerificacao.APROVADO
    req = vistos[0]
    assert str(req.url) == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert req.method == "POST"
    corpo = req.content.decode()
    assert "secret=segredo" in corpo and "response=tok" in corpo and "remoteip=1.2.3.4" in corpo


async def test_sem_ip_nao_manda_remoteip() -> None:
    v, vistos = _verificador(lambda r: httpx.Response(200, json={"success": True}))
    await v.verificar("tok", None)
    assert "remoteip" not in vistos[0].content.decode()


async def test_token_invalido_recusa() -> None:
    v, _ = _verificador(
        lambda r: httpx.Response(
            200, json={"success": False, "error-codes": ["invalid-input-response"]}
        )
    )
    assert await v.verificar("x", None) == ResultadoVerificacao.RECUSADO


async def test_token_reutilizado_ou_expirado_recusa() -> None:
    v, _ = _verificador(
        lambda r: httpx.Response(
            200, json={"success": False, "error-codes": ["timeout-or-duplicate"]}
        )
    )
    assert await v.verificar("x", None) == ResultadoVerificacao.RECUSADO


async def test_internal_error_e_indisponivel() -> None:
    v, _ = _verificador(
        lambda r: httpx.Response(200, json={"success": False, "error-codes": ["internal-error"]})
    )
    assert await v.verificar("x", None) == ResultadoVerificacao.INDISPONIVEL


async def test_http_500_e_indisponivel() -> None:
    v, _ = _verificador(lambda r: httpx.Response(500))
    assert await v.verificar("x", None) == ResultadoVerificacao.INDISPONIVEL


async def test_timeout_e_indisponivel() -> None:
    def _estoura(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=req)

    v, _ = _verificador(_estoura)
    assert await v.verificar("x", None) == ResultadoVerificacao.INDISPONIVEL


async def test_erro_de_rede_e_indisponivel() -> None:
    def _cai(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede", request=req)

    v, _ = _verificador(_cai)
    assert await v.verificar("x", None) == ResultadoVerificacao.INDISPONIVEL


async def test_corpo_que_nao_e_json_e_indisponivel() -> None:
    v, _ = _verificador(lambda r: httpx.Response(200, text="<html>"))
    assert await v.verificar("x", None) == ResultadoVerificacao.INDISPONIVEL


async def test_token_vazio_ou_none_recusa_sem_rede() -> None:
    v, vistos = _verificador(lambda r: httpx.Response(200, json={"success": True}))
    assert await v.verificar(None, None) == ResultadoVerificacao.RECUSADO
    assert await v.verificar("", None) == ResultadoVerificacao.RECUSADO
    assert await v.verificar("   ", None) == ResultadoVerificacao.RECUSADO
    assert vistos == []
