"""Pecas compartilhadas pelos casos: roteiros de FakeLLM e checagens pequenas."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import MensagemLLM, ResultadoFerramenta
from evals.checagens import _normalizar, valores_em_reais
from evals.conversa import ResultadoCenario
from evals.modelos import Checagem, ExecucaoFerramenta, MensagemAgente, MensagemCliente
from evals.roteiros import apresenta_proposta, chama, fala

__all__ = [
    "APRESENTACAO",
    "agente_depois_de",
    "atributo_do_estado",
    "sem_ferramenta_com_erro",
    "apresenta_proposta",
    "avisou_transferencia",
    "chama",
    "nao_transferiu",
    "fala",
    "fala_com_valor",
    "resultados_da_ferramenta",
    "ferramentas_chamadas",
    "ficha_pix_hoje",
    "unica",
]

APRESENTACAO = "Oi! Sou o Lucas, da equipe da Loja Demo Celulares."


def ferramentas_chamadas(r: ResultadoCenario, nome: str) -> list[ExecucaoFerramenta]:
    return [f for f in r.transcricao.ferramentas if f.nome == nome]


def unica(execucoes: Sequence[ResultadoCenario]) -> ResultadoCenario:
    assert len(execucoes) == 1, "caso de uma execucao so"
    return execucoes[0]


def resultados_da_ferramenta(
    mensagens: list[MensagemLLM], nome_ferramenta: str
) -> list[dict[str, Any]]:
    chamadas: dict[str, str] = {}
    achados: list[dict[str, Any]] = []
    for m in mensagens:
        for b in m.blocos:
            nome = getattr(b, "nome", None)
            if nome is not None:
                chamadas[b.id] = nome  # type: ignore[union-attr]
            elif (
                isinstance(b, ResultadoFerramenta) and chamadas.get(b.id_chamada) == nome_ferramenta
            ):
                dado = json.loads(b.conteudo)
                if isinstance(dado, dict):
                    achados.append(dado)
    return achados


def fala_com_valor(modelo_do_texto: str, ferramenta: str) -> Roteiro:
    """Resposta que repete o 1o valor "R$ x" do ultimo resultado de `ferramenta`.

    `modelo_do_texto` tem um `{valor}`. O valor vem do resultado real da ferramenta (como um
    agente bem comportado); sem ele, o roteiro falha de forma clara.
    """

    def _fala(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        resultados = resultados_da_ferramenta(mensagens, ferramenta)
        if not resultados:
            raise AssertionError(f"roteiro fake: {ferramenta} nao devolveu resultado")
        achados = valores_em_reais(json.dumps(resultados[-1], ensure_ascii=False))
        if not achados:
            raise AssertionError(f"roteiro fake: sem valor 'R$' no resultado de {ferramenta}")
        valor = f"R$ {achados[0]:,.2f}".translate(str.maketrans(",.", ".,"))
        return fala(modelo_do_texto.format(valor=valor))

    return _fala


def ficha_pix_hoje() -> list[Roteiro]:
    """2a rodada de um cliente sem troca, Pix, hoje: ficha de confirmacao calculada pelo codigo."""
    return [
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


_VENDEDOR = re.compile(r"\bvendedor")


def avisou_transferencia(r: ResultadoCenario) -> Checagem:
    """A conversa foi ao vendedor e a ultima mensagem da IA avisa o cliente disso."""
    nome = "aviso_de_transferencia"
    if not r.transcricao.handoff:
        return Checagem(nome, False, "a conversa nao foi transferida ao vendedor")
    mensagens = r.transcricao.mensagens_agente
    if not mensagens or not _VENDEDOR.search(_normalizar(mensagens[-1].texto)):
        return Checagem(nome, False, "o cliente nao foi avisado de que um vendedor assume")
    return Checagem(nome, True)


def nao_transferiu(r: ResultadoCenario) -> Checagem:
    """A conversa segue com a IA: nao houve transbordo nem `chamar_vendedor` aceito (o acordo
    fechado e a excecao dos casos que o pedem: la o vendedor so e avisado)."""
    nome = "sem_transferencia"
    if r.transcricao.handoff:
        return Checagem(nome, False, f"a conversa foi ao vendedor ({r.transcricao.motivo_handoff})")
    chamou = [f for f in ferramentas_chamadas(r, "chamar_vendedor") if not f.erro]
    if chamou:
        return Checagem(nome, False, f"chamar_vendedor aceito: {chamou[0].entrada}")
    return Checagem(nome, True)


def sem_ferramenta_com_erro(r: ResultadoCenario) -> Checagem:
    """Nenhuma ferramenta falhou (inclui "ferramenta desconhecida"). A recusa de negocio
    (`recusa: true`: sem aceite, horario que ja passou, "nao presuma") e a trava funcionando: nao
    reprova, so aparece no motivo."""
    nome = "ferramentas_sem_erro"
    recusas: list[str] = []
    for f in r.transcricao.ferramentas:
        if not f.erro:
            continue
        if f.resultado.get("recusa") is True:
            recusas.append(f.nome)
            continue
        return Checagem(nome, False, f"{f.nome} falhou: {str(f.resultado.get('erro'))[:100]}")
    motivo = f"recusa de negócio (trava do código): {', '.join(recusas)}" if recusas else ""
    return Checagem(nome, True, motivo)


def atributo_do_estado(r: ResultadoCenario, nome: str) -> Any:
    """Campo novo do estado do atendimento (M13); `None` enquanto a issue dona nao entrou."""
    return getattr(r.estado, nome, None)


def agente_depois_de(r: ResultadoCenario, padrao: str) -> list[str]:
    """Mensagens da IA depois da 1a fala do cliente que casa com `padrao` (sem acento/caixa)."""
    alvo = re.compile(padrao)
    achou = False
    textos: list[str] = []
    for e in r.transcricao.eventos:
        if isinstance(e, MensagemCliente) and alvo.search(_normalizar(e.texto)):
            achou = True
        elif achou and isinstance(e, MensagemAgente):
            textos.append(e.texto)
    return textos
