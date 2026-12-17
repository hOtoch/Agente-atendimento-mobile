"""Ferramenta `registrar_cliente`: nome, tratamento e perfil comportamental do cliente.

O nome e o tratamento valem na hora. O perfil e so uma sugestao do LLM: o codigo grava com
confianca >= 0,7, depois de 2 mensagens do cliente e com no maximo uma troca por conversa
(`domain.registro.aplicar_perfil`). Ferramenta nao estrita: a validacao fica no handler, por causa
do limite de unioes do modo estrito da API.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import DefinicaoFerramenta
from app.domain.registro import MotivoPerfilIgnorado, PerfilCliente, aplicar_perfil

from ._comum import Ferramenta, _objeto, _Saida, _texto_opcional, _txt

_MAX_NOME = 60
_MAX_TRATAMENTO = 40

_MOTIVOS: dict[MotivoPerfilIgnorado, str] = {
    MotivoPerfilIgnorado.INDEFINIDO: "perfil indefinido: nada a gravar.",
    MotivoPerfilIgnorado.CONFIANCA_BAIXA: "confiança abaixo de 0,7: continue observando.",
    MotivoPerfilIgnorado.POUCAS_MENSAGENS: (
        "o cliente mandou poucas mensagens: observe mais antes de sugerir o perfil."
    ),
    MotivoPerfilIgnorado.TROCA_ESGOTADA: "o perfil já foi trocado uma vez nesta conversa.",
}


def _linha(entrada: dict[str, Any], campo: str, limite: int) -> str | None:
    """Texto de uma linha so (sem quebras), cortado no limite; vai para a mensagem de estado."""
    valor = _texto_opcional(entrada, campo)
    if valor is None:
        return None
    return " ".join(valor.split())[:limite].strip() or None


def _perfil(entrada: dict[str, Any]) -> PerfilCliente | None:
    texto = _texto_opcional(entrada, "perfil")
    if texto is None:
        return None
    try:
        return PerfilCliente(texto.lower())
    except ValueError:
        validos = ", ".join(p.value for p in PerfilCliente)
        raise ErroFerramenta(f"Perfil inválido: {texto!r}. Use um de: {validos}.") from None


def _confianca(entrada: dict[str, Any]) -> float | None:
    valor = entrada.get("confianca")
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int | float) or not 0 <= valor <= 1:
        raise ErroFerramenta("O campo 'confianca' deve ser um número entre 0 e 1.")
    return float(valor)


async def _registrar_cliente(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    nome = _linha(entrada, "nome", _MAX_NOME)
    tratamento = _linha(entrada, "tratamento", _MAX_TRATAMENTO)
    perfil = _perfil(entrada)
    confianca = _confianca(entrada)
    if nome is None and tratamento is None and perfil is None:
        # nada a gravar nao e falha (a IA as vezes chama antes de saber o nome)
        return _Saida(
            {
                "status": "ok",
                "nada_registrado": True,
                "mensagem": "Nada de novo sobre o cliente; siga a conversa.",
            },
            estado,
        )

    novo = replace(
        estado,
        nome_cliente=nome or estado.nome_cliente,
        tratamento=tratamento or estado.tratamento,
    )
    conteudo: dict[str, Any] = {
        "status": "ok",
        "nome": novo.nome_cliente,
        "tratamento": novo.tratamento,
    }
    if perfil is not None:
        atual = PerfilCliente(estado.perfil_cliente) if estado.perfil_cliente else None
        r = aplicar_perfil(
            atual, estado.trocas_de_perfil, estado.mensagens_cliente, perfil, confianca
        )
        if r.gravado:
            novo = replace(
                novo,
                perfil_cliente=r.perfil.value if r.perfil else None,
                trocas_de_perfil=r.trocas,
            )
        conteudo["perfil_registrado"] = r.gravado
        if r.motivo is not None:
            conteudo["perfil_ignorado"] = _MOTIVOS[r.motivo]
    return _Saida(conteudo, novo)


_DEF_REGISTRAR_CLIENTE = DefinicaoFerramenta(
    nome="registrar_cliente",
    descricao=(
        "Registra o nome do cliente e como ele quer ser tratado (ex.: 'o senhor', 'a senhora', "
        "'Sr. Ricardo'). Chame assim que ele disser o nome ou pedir um tratamento; depois use "
        "sempre esse tratamento. Opcionalmente sugira o perfil de compra dele (direto, "
        "comunicativo, cauteloso, detalhista) com a sua confiança de 0 a 1: o sistema só grava "
        "o perfil com confiança alta e depois de algumas mensagens. Use null no que não souber."
    ),
    esquema_json=_objeto(
        {
            "nome": _txt("Nome do cliente; null se ele não disse."),
            "tratamento": _txt(
                "Como tratar o cliente, ex.: 'o senhor'; null se ele não pediu nada."
            ),
            "perfil": {
                "anyOf": [
                    {"type": "string", "enum": [p.value for p in PerfilCliente]},
                    {"type": "null"},
                ],
                "description": "Perfil de compra que você percebe; null se não tem sinal ainda.",
            },
            "confianca": {
                "type": ["number", "null"],
                "description": "Confiança no perfil, de 0 a 1; null sem perfil.",
            },
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_CLIENTE, _registrar_cliente),
]
