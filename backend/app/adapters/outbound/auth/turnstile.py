"""Verificador de humano com o Turnstile da Cloudflare (siteverify)."""

from __future__ import annotations

import logging

import httpx

from app.application.auth.modelos import ResultadoVerificacao

log = logging.getLogger(__name__)

URL_SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT_S = 5.0


class TurnstileCloudflare:
    def __init__(
        self,
        segredo: str,
        *,
        timeout_s: float = TIMEOUT_S,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._segredo = segredo
        self._timeout = timeout_s
        self._transport = transport

    async def verificar(self, token: str | None, ip: str | None) -> ResultadoVerificacao:
        if not token or not token.strip():
            return ResultadoVerificacao.RECUSADO  # sem token nem vale gastar a chamada
        dados = {"secret": self._segredo, "response": token}
        if ip:
            dados["remoteip"] = ip
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as c:
                resposta = await c.post(URL_SITEVERIFY, data=dados)
        except httpx.HTTPError as exc:
            log.warning("turnstile_erro_de_rede: %s", type(exc).__name__)
            return ResultadoVerificacao.INDISPONIVEL
        if resposta.status_code >= 500:
            return ResultadoVerificacao.INDISPONIVEL
        try:
            corpo = resposta.json()
        except ValueError:
            return ResultadoVerificacao.INDISPONIVEL
        if not isinstance(corpo, dict):
            return ResultadoVerificacao.INDISPONIVEL
        if corpo.get("success") is True:
            return ResultadoVerificacao.APROVADO
        codigos = corpo.get("error-codes") or []
        if "internal-error" in codigos:
            return ResultadoVerificacao.INDISPONIVEL
        return ResultadoVerificacao.RECUSADO
