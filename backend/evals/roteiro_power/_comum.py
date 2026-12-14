"""Pecas compartilhadas pelos casos: roteiros de FakeLLM e checagens pequenas."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import MensagemLLM, ResultadoFerramenta
from app.domain.intencoes import TipoPergunta, extrair_perguntas
from app.domain.preco_aparelho import pede_preco
from app.domain.repeticao import assuntos_da_resposta, respondeu
from evals.checagens import _normalizar, valores_em_reais
from evals.conversa import ResultadoCenario
from evals.modelos import Checagem, ExecucaoFerramenta, MensagemAgente, MensagemCliente
from evals.passo.roteiro_fake import apresenta_proposta, chama, fala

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
    "fala_com_estimativa",
    "fala_com_valor",
    "resultados_da_ferramenta",
    "ferramentas_chamadas",
    "ficha_pix_hoje",
    "sem_pergunta_repetida",
    "unica",
    "valor_ate_2a_resposta",
    "valor_da_troca_so_no_fim",
    "valor_da_troca_uma_vez",
    "fala_com_texto_da_troca",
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


def fala_com_estimativa(
    modelo_do_texto: str, ferramenta_do_preco: str = "consultar_preco"
) -> Roteiro:
    """Resposta de um agente bem comportado depois de `registrar_usado`: o 1o valor do preco do
    aparelho e o que a troca pede (spec 015): na avaliacao fechada, o `texto_pronto` da estimativa;
    na aberta (sem `texto_pronto`, so o maximo sem avarias), nenhum valor da troca e a
    `proxima_pergunta` da ferramenta.

    `modelo_do_texto` tem `{valor}` (o preco) e `{estimativa}` (o texto da troca, como vem).
    """

    def _fala(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        precos = resultados_da_ferramenta(mensagens, ferramenta_do_preco)
        usados = resultados_da_ferramenta(mensagens, "registrar_usado")
        ultimo = next(
            (u for u in reversed(usados) if isinstance(u.get("estimativa_troca"), dict)), None
        )
        if not precos or ultimo is None:
            raise AssertionError("roteiro fake: faltou o preco ou a estimativa da troca")
        achados = valores_em_reais(json.dumps(precos[-1], ensure_ascii=False))
        if not achados:
            raise AssertionError(
                f"roteiro fake: sem valor 'R$' no resultado de {ferramenta_do_preco}"
            )
        valor = f"R$ {achados[0]:,.2f}".translate(str.maketrans(",.", ".,"))
        texto_troca = ultimo["estimativa_troca"].get("texto_pronto") or ultimo["proxima_pergunta"]
        return fala(modelo_do_texto.format(valor=valor, estimativa=texto_troca))

    return _fala


def fala_com_texto_da_troca(abertura: str = "") -> Roteiro:
    """O fim da avaliacao: a IA envia o `texto_pronto` da estimativa (valor da troca, preco com a
    troca e a proxima pergunta), uma vez, depois de uma abertura curta opcional."""

    def _fala(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        usados = resultados_da_ferramenta(mensagens, "registrar_usado")
        pronto = next(
            (
                u["estimativa_troca"]["texto_pronto"]
                for u in reversed(usados)
                if isinstance(u.get("estimativa_troca"), dict)
                and u["estimativa_troca"].get("texto_pronto")
            ),
            None,
        )
        if pronto is None:
            raise AssertionError("roteiro fake: a estimativa final da troca nao veio")
        return fala(f"{abertura} {pronto}".strip())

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


def _valores_da_troca(r: ResultadoCenario) -> list[Decimal]:
    """Valores de troca que o codigo calculou: a estimativa de `registrar_usado` e a avaliada da
    proposta (`calcular_proposta`)."""
    valores: list[Decimal] = []
    for f in r.transcricao.ferramentas:
        if f.erro:
            continue
        if f.nome == "registrar_usado":
            estimativa = f.resultado.get("estimativa_troca")
            if isinstance(estimativa, dict):
                valores += valores_em_reais(str(estimativa.get("valor", "")))
        elif f.nome == "calcular_proposta":
            troca = f.resultado.get("troca")
            if isinstance(troca, dict) and troca.get("status") == "avaliada":
                valores += valores_em_reais(str(troca.get("valor", "")))
    return valores


def _tem_troca(r: ResultadoCenario) -> bool:
    return any(
        f.entrada.get("tem_troca") is True and not f.erro
        for f in ferramentas_chamadas(r, "registrar_usado")
    )


def valor_ate_2a_resposta(r: ResultadoCenario) -> Checagem:
    """O cliente recebe valor ("R$ x") em uma das 2 primeiras respostas da IA e, quando ha troca
    com a avaliacao fechada (estimativa final ou avaliada), tambem o valor da troca: spec 010,
    personas 2, 14 e 22. Spec 015: o valor da troca so sai no fim da avaliacao (ver
    `valor_da_troca_so_no_fim`); antes disso nao se exige."""
    nome = "valor_ate_2a_resposta"
    textos = [m.texto for m in r.transcricao.mensagens_agente[:2]]
    ditos = [v for t in textos for v in valores_em_reais(t)]
    if not ditos:
        return Checagem(nome, False, "nenhum valor 'R$' nas 2 primeiras respostas da IA")
    if _tem_troca(r):
        da_troca = _valores_da_troca(r)
        # spec 015: o valor da troca so existe no fim da avaliacao; se ela nao fechou, nao se exige
        if da_troca and not any(v in ditos for v in da_troca):
            return Checagem(
                nome, False, "o valor da troca nao foi dito nas 2 primeiras respostas da IA"
            )
    return Checagem(nome, True)


def _analisa_troca(r: ResultadoCenario) -> tuple[list[str], list[str]]:
    """(respostas com valor da troca antes do fim da avaliacao, respostas que repetem o valor
    final depois de dito). O cliente que pede o preco ou o valor do usado libera o valor naquela
    resposta, e a ficha da proposta (resumo do pedido) repete de proposito."""
    abertos: set[Decimal] = set()
    finais: set[Decimal] = set()
    fechada = ficha = pediu = ja_dito = False
    antes: list[str] = []
    repetidas: list[str] = []
    for e in r.transcricao.eventos:
        if isinstance(e, MensagemCliente):
            tipos = {p.tipo for p in extrair_perguntas(e.texto)}
            pediu = pede_preco(e.texto) or bool(tipos & {TipoPergunta.VALOR_TROCA})
        elif isinstance(e, ExecucaoFerramenta) and not e.erro:
            if e.nome == "registrar_usado":
                est = e.resultado.get("estimativa_troca")
                if not isinstance(est, dict):
                    continue
                if est.get("texto_pronto"):
                    finais |= set(valores_em_reais(str(est.get("valor", ""))))
                    fechada = True
                elif est.get("maximo_sem_avarias"):
                    abertos |= set(valores_em_reais(str(est["maximo_sem_avarias"])))
            elif e.nome == "calcular_proposta" and e.resultado.get("bloqueado") is False:
                ficha = True
        elif isinstance(e, MensagemAgente):
            ditos = set(valores_em_reais(e.texto))
            if not fechada:
                if ditos & abertos and not pediu:
                    antes.append(e.texto[:80])
            elif ditos & finais:
                if ja_dito and not ficha and not pediu:
                    repetidas.append(e.texto[:80])
                ja_dito = True
            ficha = False
    return antes, repetidas


def valor_da_troca_so_no_fim(r: ResultadoCenario) -> Checagem:
    """Nenhuma resposta traz valor da troca antes do fim da avaliacao, salvo se o cliente pediu
    (spec 015, caso real de 2026-12-07)."""
    nome = "valor_da_troca_so_no_fim"
    antes, _ = _analisa_troca(r)
    if antes:
        return Checagem(
            nome, False, f"valor da troca antes do fim, sem o cliente pedir: {antes[0]}"
        )
    return Checagem(nome, True)


def valor_da_troca_uma_vez(r: ResultadoCenario) -> Checagem:
    """Depois de dito no fim da avaliacao, o valor da troca nao volta nas respostas seguintes
    (a ficha do pedido e a resposta a um pedido do cliente podem repeti-lo)."""
    nome = "valor_da_troca_uma_vez"
    _, repetidas = _analisa_troca(r)
    if repetidas:
        return Checagem(nome, False, f"valor da troca repetido sem o cliente pedir: {repetidas[0]}")
    return Checagem(nome, True)


def sem_pergunta_repetida(r: ResultadoCenario) -> Checagem:
    """Nenhum assunto perguntado em duas respostas seguidas sem o cliente ter respondido a ele
    (spec 010: a pergunta ignorada nao se repete)."""
    nome = "sem_pergunta_repetida"
    anteriores: tuple[Any, ...] = ()
    falas: list[str] = []
    for e in r.transcricao.eventos:
        if isinstance(e, MensagemCliente):
            falas.append(e.texto)
        elif isinstance(e, MensagemAgente):
            repetidos = [a for a in assuntos_da_resposta(e.texto) if a in anteriores]
            ignorados = [a for a in repetidos if not respondeu(a, falas)]
            if ignorados:
                lista = ", ".join(str(a) for a in ignorados)
                return Checagem(
                    nome, False, f"a IA perguntou de novo, sem resposta do cliente: {lista}"
                )
            anteriores = assuntos_da_resposta(e.texto)
            falas = []
    return Checagem(nome, True)
