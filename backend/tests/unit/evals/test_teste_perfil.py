"""`testar_perfil`: os casos com o perfil, a repeticao e a comparacao com o padrao (M18, #185).

Tudo com falsos (`AgenteFalso`, `JuizFalso`): nenhuma chamada paga.
"""

from __future__ import annotations

import json
from decimal import Decimal

from app.domain.perfil_atendimento import PerfilAtendimento
from evals.roteiro_power.base import RUBRICA_COMUM, RUBRICA_COMUM_SEM_RAPPORT
from evals.roteiro_power.perfis import PERFIL_DESCONTRAIDO, PERFIL_FORMAL, PERFIL_SEM_RAPPORT
from evals.roteiro_power.teste_perfil import ClassificacaoCaso, ResultadoTestePerfil
from evals.roteiro_power.teste_perfil import (
    testar_perfil as rodar_teste_do_perfil,
)  # nao e teste do pytest
from tests.unit.evals._perfil_falsos import (
    MODELOS,
    AgenteFalso,
    Fabrica,
    JuizFalso,
    caso,
    sempre,
)

TETO = Decimal("0.50")
CASOS = (caso("abertura"), caso("desconto_degraus"), caso("troca"))


async def _testar(
    fabrica: Fabrica, teto: Decimal = TETO, perfil: PerfilAtendimento = PERFIL_FORMAL
) -> ResultadoTestePerfil:
    return await rodar_teste_do_perfil(perfil, fabrica, teto, casos=CASOS, modelos=MODELOS)


async def test_reprova_com_o_perfil_duas_vezes_e_passa_no_padrao_e_quebrado_pelo_perfil() -> None:
    agente = AgenteFalso(sempre(("desconto_degraus", True)))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["desconto_degraus"].classificacao is ClassificacaoCaso.QUEBRADO_PELO_PERFIL
    assert r.quebrados == ["desconto_degraus"]
    # 1a rodada + repeticao com o perfil, e o padrao so nele
    assert agente.rodadas_de("desconto_degraus", com_perfil=True) == 2
    assert agente.rodadas_de("desconto_degraus", com_perfil=False) == 1
    for ok in ("abertura", "troca"):
        assert por_id[ok].classificacao is ClassificacaoCaso.OK
        assert agente.rodadas_de(ok, com_perfil=True) == 1
        assert agente.rodadas_de(ok, com_perfil=False) == 0


async def test_reprova_com_o_perfil_e_no_padrao_ja_falhava_e_nao_bloqueia() -> None:
    agente = AgenteFalso(sempre(("troca", True), ("troca", False)))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["troca"].classificacao is ClassificacaoCaso.JA_FALHAVA_NO_PADRAO
    assert r.quebrados == []


async def test_reprovou_uma_vez_e_passou_na_repeticao_e_ok_sem_rodar_o_padrao() -> None:
    agente = AgenteFalso({("troca", True): 1})
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["troca"].classificacao is ClassificacaoCaso.OK
    assert agente.rodadas_de("troca", com_perfil=True) == 2
    assert agente.rodadas_de("troca", com_perfil=False) == 0
    assert r.quebrados == []


async def test_estimativa_acima_do_teto_nao_chama_a_llm() -> None:
    agente = AgenteFalso()
    fabrica = Fabrica(agente)
    r = await _testar(fabrica, teto=Decimal("0.0001"))
    assert fabrica.modelos == []
    assert agente.rodadas == []
    assert r.interrompido and "estimativa" in r.interrompido
    assert r.quebrados == []
    assert not r.completo
    assert all(c.classificacao is ClassificacaoCaso.NAO_AVALIADO for c in r.casos)
    assert r.custo_usd == Decimal(0)


async def test_para_quando_o_gasto_medido_chega_ao_teto() -> None:
    # 400 mil tokens de entrada = US$ 0,80 na 1a conversa: passa do teto de US$ 0,50
    agente = AgenteFalso(uso=(400_000, 100))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["abertura"].classificacao is ClassificacaoCaso.OK
    assert por_id["desconto_degraus"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert por_id["troca"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert r.interrompido and "teto" in r.interrompido
    assert agente.rodadas == [("abertura", True)]
    assert not r.completo


async def test_nao_roda_repeticao_nem_padrao_se_o_gasto_ja_passou_do_teto() -> None:
    agente = AgenteFalso(sempre(("abertura", True)), uso=(400_000, 100))
    r = await _testar(Fabrica(agente))
    abertura = {c.id: c for c in r.casos}["abertura"]
    assert abertura.classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert r.quebrados == []  # sem comparar com o padrao nao se acusa o perfil
    assert agente.rodadas_de("abertura", com_perfil=False) == 0


async def test_resultado_serializa_em_dict_no_formato_que_o_aprovar_le() -> None:
    agente = AgenteFalso(sempre(("desconto_degraus", True)))
    r = await _testar(Fabrica(agente))
    dado = json.loads(json.dumps(r.para_dict()))
    assert dado["quebrados"] == ["desconto_degraus"]
    assert dado["casos"] == {
        "abertura": "ok",
        "desconto_degraus": "quebrado_pelo_perfil",
        "troca": "ok",
    }
    assert Decimal(dado["custo_us"]) == r.custo_usd > 0
    assert dado["teto_us"] == "0.50"
    assert dado["completo"] is True
    assert dado["interrompido"] is None
    assert dado["avisos_voz"] == {}


async def test_custo_soma_perfil_repeticao_padrao_e_controles() -> None:
    simples = await _testar(Fabrica(AgenteFalso()))
    com_quebra = await _testar(Fabrica(AgenteFalso(sempre(("troca", True)))))
    # a quebra gasta mais: repeticao com o perfil + o caso no padrao
    assert com_quebra.custo_usd > simples.custo_usd > 0


async def test_aviso_de_voz_do_juiz_vai_a_parte_e_nao_bloqueia() -> None:
    juiz = JuizFalso(reprova={"voz_da_loja"}, aprova=())
    # o controle de voz precisa reprovar (reprova por id) e o caso real tambem recebe o aviso
    r = await _testar(Fabrica(AgenteFalso(), juiz))
    assert r.controle_voz_ok
    assert set(r.avisos_voz) == {"abertura", "desconto_degraus", "troca"}
    assert all(c.classificacao is ClassificacaoCaso.OK for c in r.casos)
    assert r.quebrados == []
    assert "motivo de voz_da_loja" in r.avisos_voz["troca"][0]


async def test_controle_de_voz_frouxo_ignora_os_vereditos_de_voz() -> None:
    juiz = JuizFalso(reprova={"voz_da_loja"}, aprova={"voz_da_loja"})  # aprova vence: frouxo
    r = await _testar(Fabrica(AgenteFalso(), juiz))
    assert not r.controle_voz_ok
    assert r.avisos_voz == {}
    # so o controle usou o criterio de voz: nos casos o juiz nem foi perguntado
    assert sum("voz_da_loja" in p for p in juiz.pedidos) == 1
    assert any("controle de voz" in a for a in r.avisos_gerais)


async def test_controle_negativo_geral_frouxo_tira_o_juiz_dos_casos() -> None:
    juiz = JuizFalso(frouxo=True)
    r = await _testar(Fabrica(AgenteFalso(), juiz))
    assert not r.controle_ok
    assert len(juiz.pedidos) == 2  # so os dois controles
    assert r.quebrados == []


async def test_juiz_reprovando_o_caso_com_o_perfil_e_no_padrao_e_ja_falhava() -> None:
    # o juiz reprova o criterio "rapport" sempre: o caso reprova com o perfil e no padrao
    r = await _testar(Fabrica(AgenteFalso(), JuizFalso(reprova={"rapport"})))
    assert all(c.classificacao is ClassificacaoCaso.JA_FALHAVA_NO_PADRAO for c in r.casos)
    assert r.quebrados == []


async def test_perfil_descontraido_tambem_roda() -> None:
    agente = AgenteFalso()
    r = await _testar(Fabrica(agente), perfil=PERFIL_DESCONTRAIDO)
    assert r.quebrados == []
    # a voz da loja foi para o prompt do agente em todas as rodadas com o perfil
    assert agente.sistemas and all("# Voz da loja" in s[1] for s in agente.sistemas)
    assert all(PERFIL_DESCONTRAIDO.respostas.expressoes[0] in s[1] for s in agente.sistemas)


async def test_perfil_sem_rapport_manda_ao_juiz_a_rubrica_sem_rapport_e_o_padrao_a_comum() -> None:
    agente = AgenteFalso(
        sempre(("desconto_degraus", True))
    )  # reprova com o perfil: roda a repeticao e o padrao
    juiz = JuizFalso(aprova={"rapport"})
    r = await _testar(Fabrica(agente, juiz), perfil=PERFIL_SEM_RAPPORT)
    assert r.quebrados == ["desconto_degraus"]
    sem = RUBRICA_COMUM_SEM_RAPPORT[0].descricao
    comum = RUBRICA_COMUM[0].descricao
    do_caso = [p for p in juiz.pedidos if "teste desconto_degraus" in p]
    com_perfil = [p for p in do_caso if sem in p]
    no_padrao = [p for p in do_caso if comum in p]
    assert len(com_perfil) == 2 and len(no_padrao) == 1  # 1a rodada e repeticao; padrao
    assert all(comum not in p for p in com_perfil) and all(sem not in p for p in no_padrao)


async def test_caso_em_que_a_llm_cai_nas_tres_rodadas_nao_e_avaliado() -> None:
    """Revisao 1 do PR do M19 (2026-12-04): numa queda parcial da LLM, o caso que dava erro com o
    perfil e no padrao virava "ja falhava no padrao", e o perfil era aprovado sem ele."""
    agente = AgenteFalso(quedas=sempre(("troca", True), ("troca", False)))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["troca"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert "ErroLLM" in por_id["troca"].motivo
    assert r.quebrados == []
    assert r.completo is False
    assert r.interrompido and "troca" in r.interrompido
    for ok in ("abertura", "desconto_degraus"):
        assert por_id[ok].classificacao is ClassificacaoCaso.OK


async def test_queda_na_repeticao_com_o_perfil_nao_gasta_o_padrao() -> None:
    agente = AgenteFalso(quedas=sempre(("troca", True)))
    r = await _testar(Fabrica(agente))
    assert {c.id: c for c in r.casos}["troca"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert agente.rodadas_de("troca", com_perfil=False) == 0
    assert r.completo is False


async def test_queda_so_no_padrao_nao_vira_ja_falhava() -> None:
    # com o perfil reprovou pelas checagens, mas o padrao nao rodou: nao ha com que comparar
    agente = AgenteFalso(sempre(("troca", True)), quedas=sempre(("troca", False)))
    r = await _testar(Fabrica(agente))
    caso_troca = {c.id: c for c in r.casos}["troca"]
    assert caso_troca.classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert caso_troca.rodou_no_padrao is True
    assert r.completo is False


async def test_queda_na_primeira_rodada_e_passou_na_repeticao_e_ok() -> None:
    agente = AgenteFalso(quedas={("troca", True): 1})
    r = await _testar(Fabrica(agente))
    assert {c.id: c for c in r.casos}["troca"].classificacao is ClassificacaoCaso.OK
    assert r.completo is True
