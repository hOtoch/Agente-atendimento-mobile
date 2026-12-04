"""`TestadorPerfilRoteiro`: traduz o `testar_perfil` do roteiro da Power para o dominio.

Tudo com `FabricaLLM` falsa (agente, cliente e juiz de mentira): nenhuma chamada paga.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.application.llm import ErroLLM, LLMPort
from app.application.perfil_atendimento.portas import ErroTeste
from app.domain.perfil_atendimento import PerfilAtendimento, ResultadoTeste
from app.infra.teste_perfil import TestadorPerfilRoteiro as Testador  # nao e teste do pytest
from evals.roteiro_power.perfis import PERFIL_FORMAL
from tests.unit.evals._perfil_falsos import (
    MODELOS,
    AgenteFalso,
    Fabrica,
    caso,
    sempre,
)

TETO = Decimal("0.50")
CASOS = (caso("abertura"), caso("desconto_degraus"), caso("troca"))
PERFIL: PerfilAtendimento = PERFIL_FORMAL


def _testador(fabrica: Fabrica, modelos: tuple[str, str, str] = MODELOS) -> Testador:
    return Testador(fabrica, resolver_modelos=lambda: modelos, casos=CASOS)


async def test_aprovado_traduz_completo_controle_custo_e_detalhes() -> None:
    r = await _testador(Fabrica(AgenteFalso())).testar(PERFIL, TETO)
    assert isinstance(r, ResultadoTeste)
    assert r.completo is True
    assert r.controle_ok is True
    assert r.quebrados == ()
    assert r.custo_usd > 0
    # o que vai para a coluna `teste` e o `para_dict()` do roteiro (o `--aprovar` le as chaves)
    assert r.detalhes["quebrados"] == []
    assert r.detalhes["completo"] is True
    assert r.detalhes["casos"] == {"abertura": "ok", "desconto_degraus": "ok", "troca": "ok"}
    assert Decimal(r.detalhes["custo_us"]) == r.custo_usd


async def test_quebrado_pelo_perfil_vira_id_em_quebrados() -> None:
    agente = AgenteFalso(sempre(("desconto_degraus", True)))
    r = await _testador(Fabrica(agente)).testar(PERFIL, TETO)
    assert r.quebrados == ("desconto_degraus",)
    assert r.detalhes["quebrados"] == ["desconto_degraus"]
    assert agente.rodadas_de("desconto_degraus", com_perfil=False) == 1  # comparou com o padrao


async def test_teto_e_custo_gravados() -> None:
    """O teto vai para o roteiro (ele para antes de gastar mais) e o gasto fica no resultado."""
    fabrica = Fabrica(AgenteFalso())
    r = await _testador(fabrica).testar(PERFIL, Decimal("0.0001"))
    assert fabrica.modelos == []  # estimativa acima do teto: nenhuma LLM foi criada
    assert r.completo is False
    assert r.quebrados == ()
    assert r.custo_usd == Decimal(0)
    assert r.detalhes["teto_us"] == "0.0001"
    assert r.detalhes["interrompido"] and "estimativa" in r.detalhes["interrompido"]


async def test_controle_do_juiz_falho_vem_no_resultado() -> None:
    from tests.unit.evals._perfil_falsos import JuizFalso

    r = await _testador(Fabrica(AgenteFalso(), JuizFalso(frouxo=True))).testar(PERFIL, TETO)
    assert r.controle_ok is False


async def test_sem_chave_e_erro_de_teste() -> None:
    from evals.rodar import ChaveAusente

    def sem_chave(modelo: str) -> LLMPort:
        raise ChaveAusente("ANTHROPIC_API_KEY nao configurada")

    testador = Testador(sem_chave, resolver_modelos=lambda: MODELOS, casos=CASOS)
    with pytest.raises(ErroTeste, match="ANTHROPIC_API_KEY"):
        await testador.testar(PERFIL, TETO)


async def test_modelo_sem_preco_e_erro_de_teste() -> None:
    fabrica = Fabrica(AgenteFalso())
    testador = _testador(fabrica, ("modelo-que-nao-existe", *MODELOS[1:]))
    with pytest.raises(ErroTeste, match="modelo-que-nao-existe"):
        await testador.testar(PERFIL, TETO)
    assert fabrica.modelos == []


class _AgenteForaDoAr:
    async def responder(self, *args: object, **kwargs: object) -> object:
        raise ErroLLM("fora do ar")


class _FabricaComAgenteForaDoAr(Fabrica):
    """O agente cai, o cliente simulado e o juiz seguem de pe (o que o roteiro nao acusa)."""

    def __call__(self, modelo: str) -> LLMPort:
        if modelo == MODELOS[0]:
            return _AgenteForaDoAr()  # type: ignore[return-value]
        return super().__call__(modelo)


async def test_llm_do_agente_fora_do_ar_nao_aprova() -> None:
    """O roteiro registra o erro no caso e segue: sem a trava, os 14 casos "ja falhavam no
    padrao" e o teste ficava completo e sem caso quebrado, ou seja, aprovaria o perfil."""
    r = await _testador(_FabricaComAgenteForaDoAr(AgenteFalso())).testar(PERFIL, TETO)
    assert r.quebrados == ()
    assert r.completo is False
    assert r.detalhes["completo"] is False
    # o roteiro ja marca o caso em que a LLM caiu como nao avaliado; a trava de "nenhum caso
    # passou" fica de segunda rede (as duas mensagens citam a LLM)
    assert "LLM" in r.detalhes["interrompido"]


async def test_erro_da_llm_que_sobe_e_erro_de_teste() -> None:
    def fabrica(modelo: str) -> LLMPort:
        raise ErroLLM("fora do ar")

    testador = Testador(fabrica, resolver_modelos=lambda: MODELOS, casos=CASOS)
    with pytest.raises(ErroTeste, match="fora do ar"):
        await testador.testar(PERFIL, TETO)


def test_padrao_usa_os_modelos_do_roteiro_e_os_14_casos() -> None:
    from evals.roteiro_power import CASOS as TODOS

    testador = Testador()
    assert len(testador.modelos()) == 3
    assert testador.casos == TODOS
