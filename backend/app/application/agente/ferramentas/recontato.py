"""Ferramentas `registrar_retorno` e `registrar_indicacao`: o cliente que nao fecha agora.

Quem decide e o codigo: a data nao pode estar no passado, motivo e decisor sao um vocabulario
fechado e a indicacao so vale com o programa da loja ligado. A IA nunca escreve ao indicado:
a indicacao fica na ficha para o vendedor contatar.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.config.modelos import LojaNaoEncontrada
from app.application.llm import DefinicaoFerramenta
from app.domain.followup import Decisor, MotivoRetorno
from app.domain.proximo_passo import Candidato, MotivoSemPergunta, Passo

from ._comum import Ferramenta, _objeto, _Saida, _texto_obrigatorio, _texto_opcional, _txt

_MAX_INDICACOES = 10
_TELEFONE_MIN, _TELEFONE_MAX = 10, 13


def _enum_opcional[E: (MotivoRetorno, Decisor)](
    entrada: dict[str, Any], campo: str, tipo: type[E], rotulo: str
) -> E | None:
    texto = _texto_opcional(entrada, campo)
    if texto is None:
        return None
    try:
        return tipo(texto.lower())
    except ValueError:
        validos = ", ".join(v.value for v in tipo)
        raise ErroFerramenta(f"{rotulo} inválido: {texto!r}. Use um de: {validos}.") from None


def _data_opcional(entrada: dict[str, Any], hoje: date) -> date | None:
    texto = _texto_opcional(entrada, "data")
    if texto is None:
        return None
    try:
        data = date.fromisoformat(texto)
    except ValueError:
        raise ErroFerramenta(
            f"Data inválida: {texto!r}. Use o formato AAAA-MM-DD (converta o que o cliente disse)."
        ) from None
    if data < hoje:
        raise ErroFerramenta(
            "Essa data já passou.", passo=Candidato(Passo.DATA_RETORNO, "registrar_retorno")
        )
    return data


async def _programa_da_loja(ctx: ContextoFerramentas) -> str | None:
    try:
        perfil = await ctx.config.obter_perfil(ctx.loja_id)
    except LojaNaoEncontrada:
        return None
    return None if perfil is None else perfil.programa_indicacao


def _situacao_do_retorno(
    decisor: str | None, tem_data: bool, programa: str | None
) -> tuple[str | None, Candidato | None]:
    """O fato que a IA precisa saber e o passo candidato (o `decidir` escolhe o que perguntar)."""
    origem = "registrar_retorno"
    if decisor == Decisor.SIM and not tem_data:
        return (
            "Falta combinar a data para falar de novo com o cliente.",
            Candidato(Passo.DATA_RETORNO, origem),
        )
    if decisor == Decisor.NAO:
        if programa:
            return (
                "O cliente não decide a compra. Se ele for um cliente em potencial, siga com "
                "ele; se não for, o programa de indicação da loja (programa_indicacao) pode ser "
                "apresentado.",
                Candidato(Passo.INDICAR, origem),
            )
        return (
            "O cliente não decide a compra: agradeça e deixe a porta aberta para quando ele "
            "quiser voltar.",
            Candidato(Passo.NENHUM, origem, motivo=MotivoSemPergunta.DESPEDIDA),
        )
    if tem_data:
        return (
            "Data de retorno combinada: confirme a data com o cliente e agradeça, sem falar de "
            "valores.",
            Candidato(Passo.NENHUM, origem, motivo=MotivoSemPergunta.DESPEDIDA),
        )
    return None, None


async def _registrar_retorno(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    data = _data_opcional(entrada, ctx.hoje)
    motivo = _enum_opcional(entrada, "motivo", MotivoRetorno, "Motivo")
    decisor = _enum_opcional(entrada, "decisor", Decisor, "Decisor")
    if data is None and motivo is None and decisor is None:
        raise ErroFerramenta("Informe ao menos a data, o motivo ou se o cliente decide a compra.")
    if data is not None and motivo is None and estado.motivo_retorno is None:
        raise ErroFerramenta(
            "Informe também o motivo do retorno: compra_futura, pediu_para_falar_depois "
            "ou decisor_ausente."
        )
    novo = replace(
        estado,
        data_retorno=data if data is not None else estado.data_retorno,
        motivo_retorno=motivo.value if motivo is not None else estado.motivo_retorno,
        decisor=decisor.value if decisor is not None else estado.decisor,
    )
    programa = await _programa_da_loja(ctx)
    situacao, passo = _situacao_do_retorno(novo.decisor, novo.data_retorno is not None, programa)
    conteudo = {
        "status": "ok",
        "data_retorno": None if novo.data_retorno is None else novo.data_retorno.isoformat(),
        "motivo_retorno": novo.motivo_retorno,
        "decisor": novo.decisor,
        "programa_indicacao": programa if novo.decisor == Decisor.NAO else None,
        **({"situacao": situacao} if situacao else {}),
    }
    return _Saida(conteudo, novo, passo)


def _telefone(entrada: dict[str, Any]) -> str:
    bruto = _texto_obrigatorio(entrada, "telefone")
    digitos = re.sub(r"\D", "", bruto)
    if digitos.startswith("55") and len(digitos) > 11:
        digitos = digitos[2:]
    if not _TELEFONE_MIN <= len(digitos) <= 11 or not digitos:
        raise ErroFerramenta(
            f"Telefone inválido: {bruto!r}. Peça o número com DDD (ex.: 11 98888-7777)."
        )
    return digitos


async def _registrar_indicacao(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    if not await _programa_da_loja(ctx):
        raise ErroFerramenta(
            "A loja não tem programa de indicação ativo. Agradeça o cliente e siga a conversa."
        )
    nome = _texto_obrigatorio(entrada, "nome")
    telefone = _telefone(entrada)
    atuais = estado.indicacoes
    if any(i.get("telefone") == telefone for i in atuais):
        novas = atuais
    elif len(atuais) >= _MAX_INDICACOES:
        raise ErroFerramenta("Já há indicações suficientes registradas. Chame o vendedor.")
    else:
        novas = (
            *atuais,
            {"nome": nome, "telefone": telefone, "registrada_em": ctx.agora().isoformat()},
        )
    conteudo = {
        "status": "ok",
        "total_indicacoes": len(novas),
        "aviso": (
            "Nenhuma mensagem é enviada ao indicado: o vendedor entra em contato. "
            "Diga isso ao cliente e agradeça."
        ),
    }
    return _Saida(conteudo, replace(estado, indicacoes=novas))


_DEF_REGISTRAR_RETORNO = DefinicaoFerramenta(
    nome="registrar_retorno",
    descricao=(
        "Registra quando e por que você vai falar de novo com o cliente que não fecha agora, e "
        "se ele decide a compra. data em AAAA-MM-DD (hoje ou futuro). motivo: compra_futura, "
        "pediu_para_falar_depois ou decisor_ausente (obrigatório junto com a data). decisor: sim, "
        "nao ou desconhecido. Use null no que o cliente não disse. Se ele não decide e não é um "
        "cliente em potencial, o retorno traz o programa de indicação da loja para apresentar."
    ),
    esquema_json=_objeto(
        {
            "data": _txt("Melhor data para falar de novo, AAAA-MM-DD; null se não combinada."),
            "motivo": _txt(
                "compra_futura, pediu_para_falar_depois ou decisor_ausente; null se não mudou."
            ),
            "decisor": _txt(
                "O cliente decide a compra? sim, nao ou desconhecido; null se não sei."
            ),
        }
    ),
    estrita=False,
)

_DEF_REGISTRAR_INDICACAO = DefinicaoFerramenta(
    nome="registrar_indicacao",
    descricao=(
        "Registra uma pessoa que o cliente indicou (nome e telefone com DDD) no programa de "
        "indicação da loja. Só use depois de apresentar o programa e o cliente querer indicar. "
        "Nada é enviado ao indicado: o vendedor faz o contato."
    ),
    esquema_json=_objeto(
        {
            "nome": _txt("Nome de quem foi indicado.", nulo=False),
            "telefone": _txt("Telefone do indicado, com DDD.", nulo=False),
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_RETORNO, _registrar_retorno),
    Ferramenta(_DEF_REGISTRAR_INDICACAO, _registrar_indicacao),
]
