"""Os provedores reais do eval: a chave que falta e a fabrica de LLM pelo modelo pedido.

`evals.passo.runner` reexporta `ChaveAusente`, `FabricaLLM` e `fabrica_real` (o teste automatico
do perfil de atendimento os importa de la). Nenhum teste chama `fabrica_real`: os testes injetam
uma fabrica falsa.
"""

from __future__ import annotations

from collections.abc import Callable

from app.application.llm import LLMPort

FabricaLLM = Callable[[str], LLMPort]
"""Cria o LLM de um modelo. O CLI recebe uma por parametro, para os testes usarem a falsa."""


class ChaveAusente(Exception):
    pass


def chave_faltando(
    provedor: str, *, anthropic_api_key: str | None, openai_api_key: str | None
) -> str | None:
    """Nome da chave do provedor configurado que falta; `None` se ela existe."""
    if provedor == "openai":
        return None if openai_api_key else "OPENAI_API_KEY"
    return None if anthropic_api_key else "ANTHROPIC_API_KEY"


def fabrica_real(modelo: str) -> LLMPort:
    from app.infra.llm import criar_llm
    from app.infra.settings import get_settings

    settings = get_settings()
    faltando = chave_faltando(
        settings.llm_provider,
        anthropic_api_key=settings.anthropic_api_key,
        openai_api_key=settings.openai_api_key,
    )
    if faltando:
        raise ChaveAusente(f"{faltando} nao configurada (defina no .env ou no ambiente)")
    # sem modelo reserva: o eval mede o modelo pedido, nao um fallback
    return criar_llm(settings.model_copy(update={"llm_model": modelo, "llm_fallback_model": ""}))
