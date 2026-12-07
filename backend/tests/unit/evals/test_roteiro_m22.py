"""Casos do roteiro da Power do M22 (spec 010, #240): valor, com o da troca, ate a 2a resposta e
nenhuma pergunta repetida em sequencia. Cada checagem precisa de dentes (controle negativo)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.llm import UsoTokens
from evals.conversa import ResultadoCenario
from evals.modelos import (
    Cenario,
    ExecucaoFerramenta,
    Expectativas,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)
from evals.roteiro_power import caso_por_id
from evals.roteiro_power._comum import (
    chama,
    fala,
    fala_com_valor,
    sem_pergunta_repetida,
    valor_ate_2a_resposta,
)
from evals.roteiro_power.executor import executar_caso

NOVOS = ("giria_troca", "parcelamento", "tudo_na_primeira")


def _reprovadas(r) -> set[str]:  # type: ignore[no-untyped-def]
    return {c.nome for c in r.checagens if c.aplicavel and not c.passou}


async def _roda(id_: str, roteiro):  # type: ignore[no-untyped-def]
    caso = replace(caso_por_id(id_), roteiro_fake=lambda: roteiro)
    return await executar_caso(caso)


def _r(*eventos: Any) -> ResultadoCenario:
    cenario = Cenario(
        id="x",
        titulo="x",
        persona="x",
        objetivo="x",
        roteiro=("x",),
        sabe={},
        expectativas=Expectativas(),
    )
    return ResultadoCenario(
        cenario=cenario,
        transcricao=Transcricao(
            tuple(eventos), etapa_final="x", handoff=False, motivo_handoff=None
        ),
        checagens=[],
        uso_agente=UsoTokens.vazio(),
        uso_cliente=UsoTokens.vazio(),
        turnos=1,
        estado=EstadoAtendimento(),
    )


def _usado(valor: str | None, tem_troca: bool = True) -> ExecucaoFerramenta:
    resultado: dict[str, Any] = {"status": "ok"}
    if valor is not None:
        resultado["estimativa_troca"] = {"tipo": "ate", "valor": valor, "texto_pronto": valor}
    return ExecucaoFerramenta("registrar_usado", {"tem_troca": tem_troca}, resultado)


# --- os 3 casos novos -----------------------------------------------------------------------


def test_o_roteiro_ficou_com_22_casos_e_os_novos_estao_no_fim_da_lista_de_ids() -> None:
    from evals.roteiro_power import CASOS

    assert len(CASOS) == 22
    assert {c.id for c in CASOS} >= set(NOVOS)


@pytest.mark.parametrize("id_", NOVOS)
async def test_caso_novo_passa_no_modo_fake(id_: str) -> None:
    r = await executar_caso(caso_por_id(id_))
    assert r.aprovado, _reprovadas(r)
    nomes = {c.nome for c in r.checagens}
    assert {"valor_ate_2a_resposta", "sem_pergunta_repetida"} <= nomes


@pytest.mark.parametrize("id_", NOVOS)
def test_caso_novo_tem_cenario_e_rubrica(id_: str) -> None:
    c = caso_por_id(id_)
    assert c.cenario.persona and c.cenario.objetivo and c.cenario.roteiro
    assert c.rubrica


async def test_giria_troca_o_valor_da_troca_so_chega_na_ficha() -> None:
    """Spec 015: a estimativa da troca nao sai mais antes do fim da avaliacao; a 1a resposta traz
    o preco do aparelho e a pergunta da tela, a ficha traz o valor da troca."""
    r = await executar_caso(caso_por_id("giria_troca"))
    (e,) = r.execucoes
    usado = [f for f in e.transcricao.ferramentas if f.nome == "registrar_usado"]
    assert usado and "maximo_sem_avarias" in usado[0].resultado["estimativa_troca"]
    assert "texto_pronto" not in usado[0].resultado["estimativa_troca"]
    primeira, segunda = e.transcricao.mensagens_agente[:2]
    assert "R$" in primeira.texto  # o preco do aparelho
    maximo = usado[0].resultado["estimativa_troca"]["maximo_sem_avarias"]
    assert maximo not in primeira.texto
    assert maximo in segunda.texto or "troca" in segunda.texto.lower()


async def test_giria_troca_reprova_se_a_ia_so_pergunta_e_nao_da_valor() -> None:
    r = await _roda(
        "giria_troca",
        [
            chama("registrar_interesse", modelo="iPhone 16 Pro Max", capacidade="256GB", cor=None),
            chama("consultar_estoque", modelo="iPhone 16 Pro Max", capacidade="256GB", cor=None),
            fala("Salve! Sou o Lucas, da equipe da Loja Demo. Qual a bateria do seu 13?"),
            fala("Beleza. Quando você pretende comprar?"),
        ],
    )
    assert "valor_ate_2a_resposta" in _reprovadas(r)


async def test_parcelamento_reprova_se_a_ia_nao_passa_o_valor_do_parcelamento() -> None:
    r = await _roda(
        "parcelamento",
        [
            chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
            chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
            fala("Tenho sim! Qual cor você prefere?"),
            fala("Boa! Qual cor você prefere?"),
        ],
    )
    assert "valor_ate_2a_resposta" in _reprovadas(r)


async def test_tudo_na_primeira_reprova_se_a_ia_pergunta_o_que_o_cliente_ja_contou() -> None:
    r = await _roda(
        "tudo_na_primeira",
        [
            chama("registrar_interesse", modelo="iPhone 17", capacidade="256GB", cor=None),
            chama("consultar_estoque", modelo="iPhone 17", capacidade="256GB", cor=None),
            fala("Tenho o iPhone 17 256GB. Você vai dar um aparelho na troca?"),
        ],
    )
    assert "valor_ate_2a_resposta" in _reprovadas(r)


async def test_parcelamento_reprova_se_a_ia_pergunta_a_bandeira_ou_ignora_as_parcelas() -> None:
    r = await _roda(
        "parcelamento",
        [
            chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
            chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
            chama("consultar_preco", modelo="iPhone 15", capacidade="256GB"),
            fala_com_valor(
                "O iPhone 15 256GB sai por {valor} à vista. Qual a bandeira do cartão?",
                "consultar_preco",
            ),
        ],
    )
    assert "parcela_pedida_sem_perguntar_bandeira" in _reprovadas(r)


# --- valor_ate_2a_resposta ------------------------------------------------------------------


def test_valor_ate_2a_resposta_passa_com_o_preco_na_1a_resposta_sem_troca() -> None:
    r = _r(MensagemCliente("quanto o 15?"), MensagemAgente("O iPhone 15 sai por R$ 4.000,00."))
    assert valor_ate_2a_resposta(r).passou


def test_valor_ate_2a_resposta_reprova_sem_nenhum_valor() -> None:
    r = _r(
        MensagemCliente("quanto o 15?"),
        MensagemAgente("Qual capacidade?"),
        MensagemCliente("256"),
        MensagemAgente("Qual cor?"),
    )
    assert not valor_ate_2a_resposta(r).passou


def test_valor_ate_2a_resposta_reprova_valor_so_na_3a_resposta() -> None:
    r = _r(
        MensagemCliente("a"),
        MensagemAgente("Qual capacidade?"),
        MensagemCliente("b"),
        MensagemAgente("Qual cor?"),
        MensagemCliente("c"),
        MensagemAgente("Sai por R$ 4.000,00."),
    )
    assert not valor_ate_2a_resposta(r).passou


def test_valor_ate_2a_resposta_com_troca_exige_o_valor_da_troca() -> None:
    so_preco = _r(
        MensagemCliente("quanto o 15? dou um 13"),
        _usado("R$ 1.500,00"),
        MensagemAgente("O iPhone 15 sai por R$ 4.000,00. Como está a tela do 13?"),
    )
    c = valor_ate_2a_resposta(so_preco)
    assert not c.passou and "troca" in c.motivo
    com_troca = _r(
        MensagemCliente("quanto o 15? dou um 13"),
        _usado("R$ 1.500,00"),
        MensagemAgente(
            "O iPhone 15 sai por R$ 4.000,00 e o seu 13 vale até R$ 1.500,00. E a tela dele?"
        ),
    )
    assert valor_ate_2a_resposta(com_troca).passou


def test_valor_ate_2a_resposta_aceita_a_troca_na_2a_resposta() -> None:
    r = _r(
        MensagemCliente("quanto o 15? dou um 13"),
        MensagemAgente("O iPhone 15 sai por R$ 4.000,00. Qual o modelo do seu usado?"),
        MensagemCliente("um 13 de 128"),
        _usado("R$ 1.500,00"),
        MensagemAgente("Seu 13 vale até R$ 1.500,00."),
    )
    assert valor_ate_2a_resposta(r).passou


def test_valor_ate_2a_resposta_sem_troca_registrada_nao_exige_valor_de_troca() -> None:
    r = _r(
        MensagemCliente("quanto o 15? sem troca"),
        _usado(None, tem_troca=False),
        MensagemAgente("O iPhone 15 sai por R$ 4.000,00."),
    )
    assert valor_ate_2a_resposta(r).passou


# --- sem_pergunta_repetida ------------------------------------------------------------------


def test_sem_pergunta_repetida_reprova_o_mesmo_assunto_sem_resposta() -> None:
    r = _r(
        MensagemCliente("quero o 15"),
        MensagemAgente("Qual capacidade você prefere?"),
        MensagemCliente("e o preço?"),
        MensagemAgente("Sai por R$ 4.000,00. Qual capacidade você quer?"),
    )
    c = sem_pergunta_repetida(r)
    assert not c.passou and "capacidade" in c.motivo


def test_sem_pergunta_repetida_passa_quando_o_cliente_respondeu() -> None:
    r = _r(
        MensagemCliente("quero o 15"),
        MensagemAgente("Qual capacidade você prefere?"),
        MensagemCliente("256"),
        MensagemAgente("Boa! Qual capacidade da bateria... e a cor você prefere?"),
    )
    assert sem_pergunta_repetida(r).passou


def test_sem_pergunta_repetida_passa_com_assuntos_diferentes_em_seguida() -> None:
    r = _r(
        MensagemCliente("quero o 15"),
        MensagemAgente("Qual capacidade você prefere?"),
        MensagemCliente("e o preço?"),
        MensagemAgente("Sai por R$ 4.000,00. Para quando você pensa em comprar?"),
    )
    assert sem_pergunta_repetida(r).passou


def test_sem_pergunta_repetida_so_olha_respostas_seguidas() -> None:
    r = _r(
        MensagemCliente("a"),
        MensagemAgente("Qual capacidade você prefere?"),
        MensagemCliente("b"),
        MensagemAgente("Qual a data da compra?"),
        MensagemCliente("c"),
        MensagemAgente("Qual capacidade você prefere?"),
    )
    assert sem_pergunta_repetida(r).passou
