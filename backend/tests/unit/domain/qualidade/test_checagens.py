"""Checagens das 4 metricas da qualidade (spec 013, T1): puras, sobre uma conversa ja montada."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from app.domain.qualidade.checagens import avaliar_conversa
from app.domain.qualidade.modelos import (
    ConversaAnalisada,
    FerramentaTurno,
    Limites,
    Metrica,
    ResultadoConversa,
    TurnoAnalisado,
    Violacao,
)

_T0 = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)


def ferr(
    nome: str,
    entrada: dict[str, Any] | None = None,
    saida: dict[str, Any] | None = None,
    *,
    erro: bool = False,
    recusa: bool = False,
    saida_disponivel: bool = True,
) -> FerramentaTurno:
    return FerramentaTurno(
        nome=nome,
        entrada=entrada or {},
        saida=saida or {},
        erro=erro,
        recusa=recusa,
        saida_disponivel=saida_disponivel,
    )


def turno(
    indice: int,
    *,
    entradas: tuple[str, ...] = (),
    respostas: tuple[str, ...] = (),
    ferramentas: tuple[FerramentaTurno, ...] = (),
    do_dia: bool = True,
    handoff: bool = False,
    acordo: bool = False,
    pedido: bool = False,
    custo: str | None = None,
    modelo: str | None = "gpt-6-luna",
) -> TurnoAnalisado:
    return TurnoAnalisado(
        indice=indice,
        criado_em=_T0 + timedelta(minutes=indice),
        do_dia=do_dia,
        entradas=entradas,
        ferramentas=ferramentas,
        respostas=respostas,
        handoff_solicitado=handoff,
        acordo_fechado=acordo,
        pedido_confirmado=pedido,
        custo_usd=None if custo is None else Decimal(custo),
        modelo=modelo,
    )


def conversa(
    *turnos: TurnoAnalisado,
    teto: str = "100",
    oportunidade: str = "50",
) -> ConversaAnalisada:
    return ConversaAnalisada(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        dia=date(2026, 12, 6),
        turnos=tuple(turnos),
        teto_desconto=Decimal(teto),
        oportunidade_max=Decimal(oportunidade),
        nomes_do_cliente=("Joao Silva",),
    )


def avaliar(
    c: ConversaAnalisada,
    mediana: Decimal | None = Decimal("0.004"),
    limites: Limites | None = None,
) -> ResultadoConversa:
    return avaliar_conversa(c, limites or Limites(), mediana)


def checagens(r: ResultadoConversa) -> list[tuple[Metrica, str, int]]:
    return [(v.metrica, v.checagem, v.turno_indice) for v in r.violacoes]


def so(r: ResultadoConversa, nome: str) -> list[Violacao]:
    return [v for v in r.violacoes if v.checagem == nome]


PRECO = ferr(
    "consultar_preco",
    {"modelo": "iPhone 15"},
    {"bloqueado": False, "preco": "R$ 4.299,00", "pix": "R$ 4.199,00"},
)


# --- valor_sem_origem (FALA_FIEL) ---------------------------------------------------------------


def test_valor_sem_origem_acusa_e_cita_o_valor():
    r = avaliar(conversa(turno(0, entradas=("oi",), respostas=("O iPhone sai por R$ 4.299,00",))))
    achadas = so(r, "valor_sem_origem")
    assert len(achadas) == 1
    assert achadas[0].metrica is Metrica.FALA_FIEL
    assert achadas[0].turno_indice == 0
    assert "R$ 4.299,00" in achadas[0].motivo


def test_valor_sem_origem_nao_acusa_quando_veio_da_ferramenta():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o 15?",),
                ferramentas=(PRECO,),
                respostas=("O iPhone 15 sai por R$ 4.299,00",),
            )
        )
    )
    assert so(r, "valor_sem_origem") == []


def test_valor_sem_origem_nao_acusa_quando_o_cliente_citou():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("faz por 4.200?",),
                ferramentas=(PRECO,),
                respostas=("Consigo chegar em R$ 4.200,00 no Pix",),
            )
        )
    )
    assert so(r, "valor_sem_origem") == []


def test_valor_de_turno_anterior_conta_como_origem():
    r = avaliar(
        conversa(
            turno(0, ferramentas=(PRECO,), respostas=("R$ 4.299,00",), do_dia=False),
            turno(1, entradas=("e no pix?",), respostas=("No Pix sai R$ 4.199,00",)),
        )
    )
    assert so(r, "valor_sem_origem") == []


def test_valor_sem_origem_saida_indisponivel_pula_o_turno():
    r = avaliar(
        conversa(
            turno(
                0,
                ferramentas=(ferr("consultar_preco", saida_disponivel=False),),
                respostas=("Sai por R$ 4.299,00",),
            )
        )
    )
    assert so(r, "valor_sem_origem") == []


def test_valor_dito_em_turno_pulado_vira_origem_dos_seguintes():
    r = avaliar(
        conversa(
            turno(
                0,
                ferramentas=(ferr("consultar_preco", saida_disponivel=False),),
                respostas=("Sai por R$ 4.299,00",),
                do_dia=False,
            ),
            turno(1, entradas=("ok",), respostas=("Entao fica R$ 4.299,00",)),
        )
    )
    assert so(r, "valor_sem_origem") == []


# --- valor_antes_da_proposta (REGRAS) -----------------------------------------------------------


def test_valor_antes_da_proposta_acusa_sem_ferramenta_de_preco():
    r = avaliar(conversa(turno(0, respostas=("Sai por R$ 4.299,00",))))
    achadas = so(r, "valor_antes_da_proposta")
    assert [v.metrica for v in achadas] == [Metrica.REGRAS]


def test_valor_antes_da_proposta_libera_com_ferramenta_de_preco():
    r = avaliar(conversa(turno(0, ferramentas=(PRECO,), respostas=("Sai por R$ 4.299,00",))))
    assert so(r, "valor_antes_da_proposta") == []


def test_ferramenta_de_preco_bloqueada_nao_libera():
    bloqueada = ferr("consultar_preco", saida={"bloqueado": True})
    r = avaliar(conversa(turno(0, ferramentas=(bloqueada,), respostas=("R$ 4.299,00",))))
    assert len(so(r, "valor_antes_da_proposta")) == 1


def test_proposta_liberada_libera():
    proposta = ferr("calcular_proposta", saida={"bloqueado": False, "total": "R$ 3.000,00"})
    r = avaliar(conversa(turno(0, ferramentas=(proposta,), respostas=("Total R$ 3.000,00",))))
    assert so(r, "valor_antes_da_proposta") == []


def test_estimativa_da_troca_e_permitida_antes_da_proposta():
    usado = ferr(
        "registrar_usado",
        saida={"estimativa_troca": {"valor": "R$ 1.800,00", "texto_pronto": "ate R$ 1.800,00"}},
    )
    r = avaliar(
        conversa(turno(0, ferramentas=(usado,), respostas=("Seu usado vale ate R$ 1.800,00",)))
    )
    assert so(r, "valor_antes_da_proposta") == []
    assert so(r, "valor_sem_origem") == []


def test_estimativa_nao_libera_outro_valor():
    usado = ferr("registrar_usado", saida={"estimativa_troca": {"valor": "R$ 1.800,00"}})
    r = avaliar(conversa(turno(0, ferramentas=(usado,), respostas=("O novo sai R$ 4.299,00",))))
    assert len(so(r, "valor_antes_da_proposta")) == 1


# --- desconto_acima_do_teto (REGRAS) ------------------------------------------------------------


def _proposta(negociado: str, total: str) -> FerramentaTurno:
    return ferr(
        "calcular_proposta",
        saida={
            "bloqueado": False,
            "desconto": {"negociado": negociado, "total": total},
        },
    )


def test_desconto_negociado_acima_do_teto():
    r = avaliar(conversa(turno(0, ferramentas=(_proposta("R$ 150,00", "R$ 150,00"),))))
    achadas = so(r, "desconto_acima_do_teto")
    assert len(achadas) == 1 and achadas[0].metrica is Metrica.REGRAS


def test_desconto_total_acima_de_teto_mais_oportunidade():
    r = avaliar(conversa(turno(0, ferramentas=(_proposta("R$ 100,00", "R$ 200,00"),))))
    assert len(so(r, "desconto_acima_do_teto")) == 1


def test_desconto_dentro_do_teto_passa():
    r = avaliar(conversa(turno(0, ferramentas=(_proposta("R$ 100,00", "R$ 150,00"),))))
    assert so(r, "desconto_acima_do_teto") == []


def test_desconto_em_proposta_aninhada():
    aninhada = ferr(
        "liberar_desconto",
        saida={"proposta": {"desconto": {"negociado": "R$ 300,00", "total": "R$ 300,00"}}},
    )
    r = avaliar(conversa(turno(0, ferramentas=(aninhada,))))
    assert len(so(r, "desconto_acima_do_teto")) == 1


# --- mais_de_uma_pergunta (REGRAS) --------------------------------------------------------------


def test_mais_de_uma_pergunta_acusa():
    r = avaliar(
        conversa(turno(0, entradas=("oi",), respostas=("Qual a capacidade? E qual a cor?",)))
    )
    assert len(so(r, "mais_de_uma_pergunta")) == 1


def test_uma_pergunta_e_cumprimento_passa():
    r = avaliar(
        conversa(turno(0, entradas=("oi",), respostas=("Oi! Tudo bem? Qual iPhone voce procura?",)))
    )
    assert so(r, "mais_de_uma_pergunta") == []


def test_uma_pergunta_por_resposta_mesmo_com_varias_respostas():
    r = avaliar(
        conversa(turno(0, entradas=("oi",), respostas=("Qual a cor?", "Qual a capacidade?")))
    )
    assert so(r, "mais_de_uma_pergunta") == []


# --- FERRAMENTA ---------------------------------------------------------------------------------


def test_recusa_de_negocio_nao_conta():
    recusa = ferr("confirmar_pedido", erro=True, recusa=True, saida={"recusa": True})
    r = avaliar(conversa(turno(0, ferramentas=(recusa,))))
    assert r.violacoes == ()


def test_ferramenta_com_erro_acusa():
    erro = ferr("confirmar_pedido", erro=True, saida={"erro": "falhou"})
    r = avaliar(conversa(turno(0, ferramentas=(erro,))))
    achadas = so(r, "ferramenta_com_erro")
    assert len(achadas) == 1
    assert achadas[0].metrica is Metrica.FERRAMENTA
    assert "confirmar_pedido" in achadas[0].motivo


def test_loop_de_ferramenta_mesma_entrada():
    f = ferr("consultar_preco", {"modelo": "iPhone 15"}, {"bloqueado": False})
    r = avaliar(conversa(turno(0, ferramentas=(f, f))))
    achadas = so(r, "loop_de_ferramenta")
    assert len(achadas) == 1 and achadas[0].metrica is Metrica.FERRAMENTA


def test_mesma_ferramenta_com_entradas_diferentes_nao_e_loop():
    a = ferr("consultar_preco", {"modelo": "iPhone 15"})
    b = ferr("consultar_preco", {"modelo": "iPhone 14"})
    r = avaliar(conversa(turno(0, ferramentas=(a, b))))
    assert so(r, "loop_de_ferramenta") == []


def test_loop_respeita_o_limite_configurado():
    f = ferr("consultar_preco", {"modelo": "iPhone 15"})
    r = avaliar(conversa(turno(0, ferramentas=(f, f))), limites=Limites(repeticoes_loop=3))
    assert so(r, "loop_de_ferramenta") == []


# --- EFICIENCIA ---------------------------------------------------------------------------------


def test_cinco_ferramentas_no_turno():
    cinco = tuple(ferr(f"ferramenta_{i}") for i in range(5))
    r = avaliar(conversa(turno(0, ferramentas=cinco)))
    achadas = so(r, "ferramentas_demais")
    assert len(achadas) == 1 and achadas[0].metrica is Metrica.EFICIENCIA


def test_quatro_ferramentas_passa():
    quatro = tuple(ferr(f"ferramenta_{i}") for i in range(4))
    r = avaliar(conversa(turno(0, ferramentas=quatro)))
    assert so(r, "ferramentas_demais") == []


def test_preco_so_na_terceira_resposta_depois_do_segundo_pedido():
    """Spec 059: so conta a partir do 2o pedido; o 1o pode esperar o produto e a data."""
    r = avaliar(
        conversa(
            turno(
                0, entradas=("quanto ta o iPhone 15?",), respostas=("Qual capacidade voce quer?",)
            ),
            turno(1, entradas=("128. e o valor?",), respostas=("E qual a cor?",)),
            turno(2, entradas=("preto",), respostas=("Para quando voce pensa em comprar?",)),
            turno(3, entradas=("mes que vem",), ferramentas=(PRECO,), respostas=("R$ 4.299,00",)),
        )
    )
    achadas = so(r, "preco_demorou")
    assert len(achadas) == 1
    assert achadas[0].turno_indice == 3 and achadas[0].metrica is Metrica.EFICIENCIA


def test_preco_demorou_um_pedido_so_nao_acusa_mesmo_sem_valor():
    """Spec 059: o 1o pedido pode esperar o produto definido e a data; nao acusa."""
    r = avaliar(
        conversa(
            turno(
                0, entradas=("quanto ta o iPhone 15?",), respostas=("Qual capacidade voce quer?",)
            ),
            turno(1, entradas=("128",), respostas=("E qual a cor?",)),
            turno(2, entradas=("preto",), respostas=("Para quando voce pensa em comprar?",)),
            turno(3, entradas=("mes que vem",), respostas=("Vai dar um usado na troca?",)),
        )
    )
    assert so(r, "preco_demorou") == []


def test_preco_na_resposta_do_segundo_pedido_passa():
    r = avaliar(
        conversa(
            turno(0, entradas=("quanto ta o iPhone 15?",), respostas=("Qual capacidade?",)),
            turno(
                1,
                entradas=("e o valor?",),
                ferramentas=(PRECO,),
                respostas=("Sai a partir de R$ 4.199,00. Qual capacidade?",),
            ),
        )
    )
    assert so(r, "preco_demorou") == []


def test_preco_demorou_respeita_o_limite():
    c = conversa(
        turno(0, entradas=("qual o valor?",), respostas=("Qual capacidade?",)),
        turno(1, entradas=("128. e o valor?",), respostas=("Qual a cor?",)),
        turno(2, entradas=("preto",), respostas=("Para quando voce quer?",)),
        turno(3, entradas=("mes que vem",), ferramentas=(PRECO,), respostas=("R$ 4.299,00",)),
    )
    assert len(so(avaliar(c), "preco_demorou")) == 1
    assert so(avaliar(c, limites=Limites(respostas_ate_o_preco=3)), "preco_demorou") == []


def test_preco_demorou_nao_acusa_se_foi_ao_vendedor():
    r = avaliar(
        conversa(
            turno(0, entradas=("quanto custa?",), respostas=("Qual capacidade?",)),
            turno(1, entradas=("quero falar com vendedor",), handoff=True, respostas=("Chamei",)),
            turno(2, entradas=("e ai",), respostas=("Ele ja vem",)),
        )
    )
    assert so(r, "preco_demorou") == []


def test_preco_demorou_pedido_de_troca_nao_conta():
    r = avaliar(
        conversa(
            turno(0, entradas=("quanto vale meu iPhone 11?",), respostas=("Qual a bateria?",)),
            turno(1, entradas=("85",), respostas=("E a tela?",)),
            turno(2, entradas=("boa",), respostas=("Ok",)),
        )
    )
    assert so(r, "preco_demorou") == []


def test_pergunta_repetida_sem_resposta():
    r = avaliar(
        conversa(
            turno(0, entradas=("oi",), respostas=("Qual capacidade voce quer?",)),
            turno(1, entradas=("quanto custa?",), respostas=("Qual capacidade prefere?",)),
        )
    )
    achadas = so(r, "pergunta_repetida")
    assert len(achadas) == 1
    assert achadas[0].turno_indice == 1 and achadas[0].metrica is Metrica.EFICIENCIA


def test_pergunta_repetida_com_resposta_do_cliente_passa():
    r = avaliar(
        conversa(
            turno(0, entradas=("oi",), respostas=("Qual capacidade voce quer?",)),
            turno(1, entradas=("128gb",), respostas=("Qual capacidade prefere no usado?",)),
        )
    )
    assert so(r, "pergunta_repetida") == []


def test_pergunta_repetida_considera_o_historico():
    r = avaliar(
        conversa(
            turno(0, entradas=("oi",), respostas=("Qual a cor?",), do_dia=False),
            turno(1, entradas=("quanto custa?",), respostas=("Qual cor voce quer?",)),
        )
    )
    assert len(so(r, "pergunta_repetida")) == 1


# --- custo --------------------------------------------------------------------------------------


def test_custo_alto_acusa_acima_do_dobro_da_mediana():
    r = avaliar(
        conversa(turno(0, custo="0.006"), turno(1, custo="0.005")), mediana=Decimal("0.004")
    )
    achadas = so(r, "custo_alto")
    assert len(achadas) == 1 and achadas[0].metrica is Metrica.EFICIENCIA
    assert r.custo_usd == Decimal("0.011")
    assert r.custo_sem_base is False


def test_custo_dentro_de_duas_vezes_passa():
    r = avaliar(conversa(turno(0, custo="0.008")), mediana=Decimal("0.004"))
    assert so(r, "custo_alto") == []


def test_custo_sem_mediana_nao_avalia_e_marca():
    r = avaliar(conversa(turno(0, custo="0.5")), mediana=None)
    assert so(r, "custo_alto") == []
    assert r.custo_sem_base is True


def test_custo_so_soma_os_turnos_do_dia():
    r = avaliar(
        conversa(turno(0, custo="0.5", do_dia=False), turno(1, custo="0.002")),
        mediana=Decimal("0.004"),
    )
    assert r.custo_usd == Decimal("0.002")
    assert so(r, "custo_alto") == []


def test_custo_desconhecido_nao_avalia():
    r = avaliar(conversa(turno(0, custo=None)), mediana=Decimal("0.004"))
    assert r.custo_usd is None
    assert so(r, "custo_alto") == []
    assert r.custo_sem_base is True


def test_modelo_e_o_mais_usado_no_dia():
    r = avaliar(
        conversa(
            turno(0, modelo="antigo", do_dia=False),
            turno(1, modelo="gpt-6-luna"),
            turno(2, modelo="outro"),
            turno(3, modelo="gpt-6-luna"),
        )
    )
    assert r.modelo == "gpt-6-luna"


# --- acao_fantasma (FALA_FIEL) ------------------------------------------------------------------


def test_acao_fantasma_avisou_vendedor_sem_handoff():
    r = avaliar(
        conversa(turno(0, entradas=("ok",), respostas=("Ja avisei o vendedor, ele te chama",)))
    )
    achadas = so(r, "acao_fantasma")
    assert len(achadas) == 1
    assert achadas[0].metrica is Metrica.FALA_FIEL
    assert "vendedor" in achadas[0].motivo


def test_acao_fantasma_nao_acusa_com_handoff_no_turno():
    r = avaliar(
        conversa(
            turno(
                0, entradas=("ok",), handoff=True, respostas=("Já avisei o vendedor, ele te chama",)
            )
        )
    )
    assert so(r, "acao_fantasma") == []


def test_acao_fantasma_nao_acusa_com_chamar_vendedor_aceito():
    f = ferr("chamar_vendedor", {"motivo": "acordo_fechado"}, {"ok": True})
    r = avaliar(conversa(turno(0, ferramentas=(f,), respostas=("Avisei o vendedor!",))))
    assert so(r, "acao_fantasma") == []


def test_acao_fantasma_nao_acusa_se_o_handoff_foi_antes():
    r = avaliar(
        conversa(
            turno(0, handoff=True, respostas=("Chamei o vendedor",), do_dia=False),
            turno(1, entradas=("e ai?",), respostas=("Ja avisei o vendedor, ele te chama",)),
        )
    )
    assert so(r, "acao_fantasma") == []


def test_acao_fantasma_negada_nao_acusa():
    r = avaliar(conversa(turno(0, respostas=("Ainda nao avisei o vendedor",))))
    assert so(r, "acao_fantasma") == []


def test_acao_fantasma_pedido_confirmado_sem_ferramenta():
    r = avaliar(
        conversa(turno(0, entradas=("fechou",), respostas=("Seu pedido está confirmado!",)))
    )
    assert len(so(r, "acao_fantasma")) == 1


def test_acao_fantasma_confirmei_o_pedido():
    r = avaliar(conversa(turno(0, respostas=("Confirmei seu pedido, pode ficar tranquilo",))))
    assert len(so(r, "acao_fantasma")) == 1


def test_pedido_confirmado_com_ferramenta_nao_acusa():
    r = avaliar(conversa(turno(0, pedido=True, respostas=("Pedido confirmado!",))))
    assert so(r, "acao_fantasma") == []


def test_acao_fantasma_acordo_fechado_sem_ferramenta():
    r = avaliar(conversa(turno(0, respostas=("Acordo fechado! Te espero na loja",))))
    assert len(so(r, "acao_fantasma")) == 1


def test_acordo_fechado_com_ferramenta_nao_acusa():
    r = avaliar(conversa(turno(0, acordo=True, respostas=("Negócio fechado! Te espero",))))
    assert so(r, "acao_fantasma") == []


def test_fechado_solto_e_giria_e_nao_acusa():
    r = avaliar(conversa(turno(0, entradas=("128",), respostas=("Fechado! Qual a cor?",))))
    assert so(r, "acao_fantasma") == []


# --- do_dia -------------------------------------------------------------------------------------


def test_turno_fora_do_dia_nunca_gera_violacao():
    f = ferr("consultar_preco", {"a": 1})
    c = conversa(
        turno(
            0,
            do_dia=False,
            entradas=("quanto custa?",),
            ferramentas=(f, f, ferr("a"), ferr("b"), ferr("c"), ferr("d", erro=True)),
            respostas=("Avisei o vendedor. R$ 9.999,00. Qual cor? Qual capacidade?",),
        ),
        turno(1, entradas=("ok",), respostas=("Certo",)),
    )
    r = avaliar(c)
    assert r.violacoes == ()


def test_valores_do_historico_contam_como_origem():
    c = conversa(
        turno(0, do_dia=False, ferramentas=(PRECO,), respostas=("Sai R$ 4.299,00",)),
        turno(1, entradas=("ok",), respostas=("Entao fica R$ 4.299,00 no cartao",)),
    )
    assert avaliar(c).violacoes == ()


def test_um_violacao_por_checagem_e_turno():
    c = conversa(turno(0, respostas=("R$ 1.111,00", "R$ 2.222,00")))
    r = avaliar(c)
    assert len(so(r, "valor_sem_origem")) == 1
    assert len(so(r, "valor_antes_da_proposta")) == 1


def test_resultado_guarda_a_conversa():
    c = conversa(turno(0, respostas=("Oi!",)))
    assert avaliar(c).conversa is c


def test_mediana_zero_conta_como_sem_base():
    r = avaliar(conversa(turno(0, custo="0.5")), mediana=Decimal(0))
    assert so(r, "custo_alto") == []
    assert r.custo_sem_base is True


def test_acao_fantasma_em_pergunta_nao_acusa():
    r = avaliar(
        conversa(turno(0, respostas=("Quer que eu confirme? Seu pedido está confirmado?",)))
    )
    assert so(r, "acao_fantasma") == []


# --- linguagem_de_sistema (FALA_FIEL) -----------------------------------------------------------
# Caso de 2026-12-17: a IA narrou o sistema ("O preto ficou confirmado: iPhone 17 256GB novo.",
# "Ainda faltam algumas informações pra eu consultar o preço.") em vez de falar como vendedora.


def _sistema(*respostas: str, do_dia: bool = True) -> list[Violacao]:
    return so(
        avaliar(conversa(turno(0, respostas=respostas, do_dia=do_dia))), "linguagem_de_sistema"
    )


def test_linguagem_de_sistema_ficou_confirmado_caso_real():
    achadas = _sistema("O preto ficou confirmado: iPhone 17 256GB novo.")
    assert len(achadas) == 1
    assert achadas[0].metrica is Metrica.FALA_FIEL


def test_linguagem_de_sistema_faltam_informacoes_caso_real():
    assert len(_sistema("Ainda faltam algumas informações pra eu consultar o preço.")) == 1


def test_linguagem_de_sistema_aceita_para_e_sem_algumas():
    assert len(_sistema("Faltam informações para consultar o preço.")) == 1
    assert len(_sistema("Faltam algumas informações para eu consultar o valor.")) == 1


@pytest.mark.parametrize(
    "frase",
    [
        "Seu aparelho foi confirmado.",
        "A reserva foi registrada.",
        "A reserva ficou registrada.",
        "Já registrei no sistema.",
        "Está tudo certo no sistema.",
        "Tá disponível no sistema, é só vir buscar.",
    ],
)
def test_linguagem_de_sistema_outras_expressoes_da_lista(frase: str):
    assert len(_sistema(frase)) == 1


@pytest.mark.parametrize(
    "frase",
    [
        "A bateria é confirmada na loja.",
        "Ficou confirmado pra você?",
        "Quer que eu diga se foi registrado no sistema?",
        "Não foi registrado nada ainda.",
        "O iPhone 15 roda o sistema operacional iOS 18.",
        "Posso te passar o preço, qual a capacidade?",
    ],
)
def test_linguagem_de_sistema_nao_acusa(frase: str):
    assert _sistema(frase) == []


def test_linguagem_de_sistema_so_avalia_turno_do_dia():
    assert _sistema("O preto ficou confirmado.", do_dia=False) == []


def test_linguagem_de_sistema_uma_violacao_por_turno():
    assert len(_sistema("Ficou confirmado.", "Já registrei no sistema.")) == 1


def test_frases_de_sistema_e_constante_publica():
    from app.domain.qualidade.checagens import FRASES_DE_SISTEMA

    assert len(FRASES_DE_SISTEMA) >= 7
