"""Gancho `pergunta_final` (spec 016): a resposta sem pergunta ganha a do proximo item que falta.

Caso real de 2026-12-07 (PRD 016, simulador, loja demo): no meio da avaliacao do usado o cliente
escreveu "tambem nao, mas me fale o valor do iphone 16 primeiro"; a IA respondeu so o preco do
iPhone 16 (R$ 4.400,00 a vista ou 18x de R$ 285,12) e parou: a pergunta da carcaca so veio depois
do "entendi" do cliente.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, pergunta_final, repeticao
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha, TipoPagamento
from app.domain.ficha import Pendencia as P
from app.domain.pergunta_pendente import pergunta_da_pendencia
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Capacidade, ModeloAparelho

PRECO_REAL = (
    "O iPhone 16 de 256GB seminovo, na cor White, custa R$ 4.400,00 à vista no Pix ou em até "
    "18x de R$ 285,12 no cartão."
)
CARCACA = "A carcaça tem marcas ou amassados?"


def _ctx(*textos: str, formas: tuple[str, ...] = ()) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=textos or ("me fale o valor do iphone 16 primeiro",),
        hoje=date(2026, 12, 7),
        agora=datetime(2026, 12, 7, 15, 0, tzinfo=UTC),
        formas_aceitas=formas,
    )


def _ficha_sem_carcaca() -> Ficha:
    """Usado pela metade; a data ja foi dada (spec 037: ela vem antes da troca)."""
    return (
        Ficha()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"),
            capacidade=Capacidade(256),
            sku_estoque_confirmado="IP16-256-WHITE",
        )
        .com(tem_troca=True, data_prevista_compra=date(2026, 12, 20))
        .com_usado(
            modelo=ModeloAparelho.de("iPhone 11"),
            capacidade=Capacidade(128),
            tela_danificada=False,
            traseira_danificada=False,
        )
    )


def _ficha_completa() -> Ficha:
    return (
        _ficha_sem_carcaca()
        .com_usado(carcaca_marcada=False, bateria_pct=90)
        .com_pagamento(tipo=TipoPagamento.PIX)
    )


def _sem_data() -> Ficha:
    """Usado pela metade e a data ainda nao dada."""
    return _ficha_sem_carcaca().com(data_prevista_compra=None)


def _estado(ficha: Ficha | None = None, **campos: Any) -> EstadoAtendimento:
    return EstadoAtendimento(ficha=ficha or _ficha_sem_carcaca(), **campos)


def _rodou(nome: str, **extra: Any) -> dict[str, Any]:
    return {"nome": nome, "entrada": {}, "saida": {}, "erro": None, "latencia_ms": None, **extra}


async def _processar(
    texto: str,
    estado: EstadoAtendimento | None = None,
    resultados: Sequence[dict[str, Any]] = (),
    ctx: ContextoTurno | None = None,
) -> Any:
    return await pergunta_final.processar(
        ctx or _ctx(), estado or _estado(), texto, tuple(resultados)
    )


def test_roda_depois_do_retorno_e_antes_da_validacao_da_saida() -> None:
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois]
    assert nomes[-3:] == ["retorno", "pergunta_final", "validacao_saida"]


async def test_preco_sem_pergunta_ganha_a_da_carcaca_caso_2026_12_07() -> None:
    saida = await _processar(PRECO_REAL)

    assert saida.texto == f"{PRECO_REAL} {CARCACA}"
    assert saida.eventos == (("pergunta_acrescentada", {"pendencia": "USADO_CARCACA"}),)
    assert saida.estado is None


async def test_texto_com_quebra_de_linha_acrescenta_em_outro_paragrafo() -> None:
    texto = f"{PRECO_REAL}\nSe precisar de outra opção, é só falar."

    saida = await _processar(texto)

    assert saida.texto == f"{texto}\n\n{CARCACA}"


async def test_com_pergunta_nao_muda() -> None:
    for texto in (
        f"{PRECO_REAL} Quer ver outra cor?",
        "Qual é a saúde da bateria? Você confere em Ajustes.",
        "Pergunta no meio? Mas segue o texto depois.",
    ):
        saida = await _processar(texto)
        assert saida.texto == texto
        assert saida.eventos == ()


async def test_interrogacao_de_url_nao_conta_como_pergunta() -> None:
    texto = "Veja em https://loja.com/aparelho?id=3 o modelo."

    saida = await _processar(texto)

    assert saida.texto.endswith(CARCACA)


async def test_nao_acrescenta_com_texto_vazio() -> None:
    saida = await _processar("   ")

    assert saida.texto == "   " and saida.eventos == ()


async def test_nao_acrescenta_com_vendedor_chamado() -> None:
    saida = await _processar(PRECO_REAL, _estado(handoff_solicitado=True))
    assert saida.texto == PRECO_REAL and saida.eventos == ()


async def test_nao_acrescenta_na_rodada_do_chamar_vendedor() -> None:
    saida = await _processar(PRECO_REAL, resultados=[_rodou("chamar_vendedor")])
    assert saida.texto == PRECO_REAL and saida.eventos == ()


async def test_chamar_vendedor_com_erro_nao_impede() -> None:
    saida = await _processar(PRECO_REAL, resultados=[_rodou("chamar_vendedor", erro="falhou")])
    assert saida.texto.endswith(CARCACA)


async def test_nao_acrescenta_com_acordo_fechado() -> None:
    saida = await _processar(PRECO_REAL, _estado(acordo={"informado": {}}))
    assert saida.texto == PRECO_REAL and saida.eventos == ()


async def test_nao_acrescenta_na_rodada_do_fechar_acordo() -> None:
    saida = await _processar(PRECO_REAL, resultados=[_rodou("fechar_acordo")])
    assert saida.texto == PRECO_REAL and saida.eventos == ()


async def test_nao_acrescenta_na_despedida_do_cliente() -> None:
    saida = await _processar("De nada, até mais!", ctx=_ctx("valeu, obrigado"))
    assert saida.texto == "De nada, até mais!" and saida.eventos == ()


async def test_nao_acrescenta_com_a_ficha_completa() -> None:
    saida = await _processar(PRECO_REAL, _estado(_ficha_completa()))
    assert saida.texto == PRECO_REAL and saida.eventos == ()


async def test_pula_assunto_ignorado() -> None:
    """A IA perguntou do estado do usado e o cliente nao respondeu: o assunto inteiro (tela,
    traseira, carcaca, bateria) e pulado e a pergunta e a da data."""
    estado = _estado(_sem_data(), perguntas_anteriores=("estado_usado",))
    ctx = _ctx("me fale o valor do iphone 16 primeiro")

    saida = await _processar(PRECO_REAL, estado, ctx=ctx)

    assert saida.texto == f"{PRECO_REAL} {pergunta_da_pendencia(P.DATA_COMPRA)}"
    assert saida.eventos == (("pergunta_acrescentada", {"pendencia": "DATA_COMPRA"}),)


async def test_assunto_respondido_nao_e_pulado() -> None:
    estado = _estado(perguntas_anteriores=("estado_usado",))

    saida = await _processar(PRECO_REAL, estado, ctx=_ctx("a carcaça está intacta, sem marcas"))

    assert saida.texto.endswith(CARCACA)


async def test_valor_desconhecido_em_perguntas_anteriores_e_ignorado() -> None:
    saida = await _processar(PRECO_REAL, _estado(perguntas_anteriores=("assunto_antigo",)))

    assert saida.texto.endswith(CARCACA)


async def test_pagamento_lista_so_as_formas_da_loja() -> None:
    ficha = _ficha_completa().com_pagamento(tipo=None)
    ctx = _ctx("ok", formas=("Pix", "cartão de crédito"))

    saida = await _processar("Fechado.", _estado(ficha), ctx=ctx)

    assert saida.texto == "Fechado. Como prefere pagar: Pix ou cartão de crédito?"


async def test_tudo_ignorado_nao_acrescenta() -> None:
    ficha = _ficha_completa().com_pagamento(tipo=TipoPagamento.CREDITO, parcelas=10)
    estado = replace(_estado(ficha), perguntas_anteriores=("estado_usado",))

    saida = await _processar(PRECO_REAL, estado)

    assert saida.texto == PRECO_REAL


FALA_REAL = "também não, mas me fale o valor do iphone 16 primeiro"


async def test_caso_2026_12_07_com_o_estado_real_da_conversa() -> None:
    """Revisao do PR #309: no estado real a pergunta anterior da IA (vidro traseiro) estava em
    `perguntas_anteriores` e o cliente respondeu "tambem nao, mas me fale o valor...". O estado do
    usado nao e ignorado: a pergunta da carcaca sobrevive a `repeticao.depois` e o gancho, sem
    pergunta no texto, acrescenta a da carcaca (nao a da data)."""
    estado = _estado(perguntas_anteriores=("estado_usado",))
    ctx = _ctx(FALA_REAL)

    mantida = await repeticao.depois(ctx, estado, f"{PRECO_REAL} {CARCACA}", ())
    assert mantida.texto == f"{PRECO_REAL} {CARCACA}"

    saida = await _processar(PRECO_REAL, estado=estado, ctx=ctx)
    assert saida.texto == f"{PRECO_REAL} {CARCACA}"
    assert saida.eventos == (("pergunta_acrescentada", {"pendencia": "USADO_CARCACA"}),)


async def test_cor_ja_dada_pede_a_escolha_da_opcao_e_nao_a_cor() -> None:
    """Revisao do PR #309: entre consultar_estoque e confirmar_item (novo e seminovo da mesma cor)
    a cor ja esta na ficha; perguntar "Qual cor prefere?" de novo seria repetir."""
    base = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(128))
    for ficha in (
        base.com_interesse(cor="Preto"),
        base.com_interesse(sem_preferencia=frozenset({CampoPreferencia.COR})),
    ):
        saida = await _processar(
            "Temos o iPhone 16 de 128GB preto, novo e seminovo.", estado=_estado(ficha)
        )
        assert saida.texto.endswith("Qual dessas opções prefere?")
        assert "Qual cor" not in saida.texto


# --- verificador `falta` (spec 017, T3) ---


async def _falta(
    texto: str,
    estado: EstadoAtendimento | None = None,
    resultados: Sequence[dict[str, Any]] = (),
    ctx: ContextoTurno | None = None,
) -> str | None:
    return await pergunta_final.falta(ctx or _ctx(), estado or _estado(), texto, tuple(resultados))


async def test_falta_a_pergunta_devolve_a_nota_com_a_pendencia() -> None:
    nota = await _falta(PRECO_REAL)
    assert nota is not None and CARCACA in nota


async def test_falta_none_com_pergunta_no_texto() -> None:
    assert await _falta(f"{PRECO_REAL} Quer ver outra cor?") is None


async def test_falta_none_pelas_mesmas_condicoes_do_processar() -> None:
    assert await _falta("   ") is None
    assert await _falta(PRECO_REAL, _estado(handoff_solicitado=True)) is None
    assert await _falta(PRECO_REAL, resultados=[_rodou("chamar_vendedor")]) is None
    assert await _falta(PRECO_REAL, _estado(acordo={"informado": {}})) is None
    assert await _falta(PRECO_REAL, resultados=[_rodou("fechar_acordo")]) is None
    assert await _falta("De nada, até mais!", ctx=_ctx("valeu, obrigado")) is None
    assert await _falta(PRECO_REAL, _estado(_ficha_completa())) is None


async def test_falta_pula_assunto_ignorado() -> None:
    estado = _estado(_sem_data(), perguntas_anteriores=("estado_usado",))
    nota = await _falta(PRECO_REAL, estado)
    assert nota is not None
    assert pergunta_da_pendencia(P.DATA_COMPRA) in nota and CARCACA not in nota


async def test_data_ignorada_volta_quando_o_cliente_pede_o_preco() -> None:
    """Spec 023 (2026-12-10): a data trava o preco. O cliente que pulou a pergunta da data e pede
    o preco ouve de novo a pergunta da data (antes ela era pulada e o preco nunca saia)."""
    estado = _estado(_sem_data(), perguntas_anteriores=("estado_usado", "data"))
    ctx = _ctx("me fale o valor do iphone 16 primeiro")

    saida = await _processar(PRECO_REAL, estado, ctx=ctx)

    assert saida.texto == f"{PRECO_REAL} {pergunta_da_pendencia(P.DATA_COMPRA)}"


async def test_sem_pergunta_de_cadastro_na_ameaca() -> None:
    """Rodada 4 (2026-12-09): "se nao der desconto eu vou embora" foi respondido com mais uma
    pergunta de cadastro. No turno da ameaca o gancho nao acrescenta nenhuma."""
    texto = "Consigo R$ 50,00 de desconto: sai por *R$ 4.780,00* à vista."
    ctx = _ctx("se nao der desconto eu vou embora")

    saida = await _processar(texto, ctx=ctx)

    assert saida.texto == texto and saida.eventos == ()
    assert await pergunta_final.falta(ctx, _estado(), texto, ()) is None


async def test_vou_embora_sem_contexto_de_compra_continua_perguntando() -> None:
    saida = await _processar(PRECO_REAL, ctx=_ctx("vou embora as 18h, tenho um compromisso"))

    assert saida.texto == f"{PRECO_REAL} {CARCACA}"
