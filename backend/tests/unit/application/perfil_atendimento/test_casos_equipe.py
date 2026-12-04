"""Casos de uso da equipe: listar, ver, registrar teste, aprovar e recusar."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import (
    AprovacaoBloqueada,
    VersaoNaoEncontrada,
)
from app.domain.perfil_atendimento import SituacaoPerfil, TransicaoPerfilInvalida, VersaoPerfil
from tests.unit.application.perfil_atendimento.apoio import AGORA, Ambiente

TESTE_OK = {"custo_us": 0.07, "quebrados": [], "casos": {"giria": "ok"}}
TESTE_QUEBRADO = {"custo_us": 0.07, "quebrados": ["troca_com_diferenca"], "casos": {}}


async def _em_revisao(amb: Ambiente) -> VersaoPerfil:
    """Versao que a equipe analisa (falha nossa do teste automatico)."""
    return await amb.criar(SituacaoPerfil.EM_REVISAO, conta_no_limite=False)


async def test_listar_em_revisao_traz_todas_as_lojas() -> None:
    amb = Ambiente()
    outra = uuid4()
    va = await _em_revisao(amb)
    vb = await amb.criar(SituacaoPerfil.EM_REVISAO, outra)
    await amb.criar(SituacaoPerfil.EM_TESTE, uuid4())  # testando: nao e da equipe ainda
    achadas = await amb.equipe.listar_em_revisao()
    assert {(loja, v.id) for loja, v in achadas} == {(amb.loja, va.id), (outra, vb.id)}


async def test_ver_mostra_a_versao_em_andamento_com_o_teste() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(v.id, TESTE_OK)
    estado = await amb.equipe.ver(amb.loja)
    assert estado.em_andamento is not None
    assert estado.em_andamento.teste == TESTE_OK


async def test_registrar_teste_grava_o_resultado() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(v.id, TESTE_OK)
    lida = await amb.repo.obter(v.id)
    assert lida is not None and lida.teste == TESTE_OK


async def test_registrar_teste_de_versao_inexistente() -> None:
    amb = Ambiente()
    with pytest.raises(VersaoNaoEncontrada):
        await amb.equipe.registrar_teste(uuid4(), TESTE_OK)


async def test_registrar_teste_so_em_revisao() -> None:
    amb = Ambiente()
    v = await amb.criar(SituacaoPerfil.EM_TESTE)
    with pytest.raises(TransicaoPerfilInvalida):
        await amb.equipe.registrar_teste(v.id, TESTE_OK)


async def test_aprovar_sem_teste_recusa_salvo_forcar() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    with pytest.raises(AprovacaoBloqueada) as exc:
        await amb.equipe.aprovar(amb.loja, forcar=False)
    assert exc.value.casos == ()
    lida = await amb.repo.obter(v.id)
    assert lida is not None and lida.situacao is SituacaoPerfil.EM_REVISAO
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=True)
    assert aprovada.situacao is SituacaoPerfil.APROVADO


async def test_aprovar_com_caso_quebrado_cita_o_caso_e_forcar_aprova() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(v.id, TESTE_QUEBRADO)
    with pytest.raises(AprovacaoBloqueada) as exc:
        await amb.equipe.aprovar(amb.loja, forcar=False)
    assert exc.value.casos == ("troca_com_diferenca",)
    assert "troca_com_diferenca" in str(exc.value)
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=True)
    assert aprovada.situacao is SituacaoPerfil.APROVADO
    assert aprovada.decidido_em == AGORA


async def test_aprovar_com_teste_limpo_aprova_sem_forcar() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(v.id, TESTE_OK)
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=False)
    assert aprovada.id == v.id


async def test_aprovar_teste_incompleto_bloqueia_salvo_forcar() -> None:
    """O teto de custo parou o teste no meio: nao da para aprovar sem olhar."""
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(
        v.id, {**TESTE_OK, "completo": False, "interrompido": "gasto passou do teto"}
    )
    with pytest.raises(AprovacaoBloqueada) as exc:
        await amb.equipe.aprovar(amb.loja, forcar=False)
    assert exc.value.casos == ()
    assert "incompleto" in str(exc.value)
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=True)
    assert aprovada.situacao is SituacaoPerfil.APROVADO


async def test_aprovar_com_controle_do_juiz_reprovado_bloqueia_salvo_forcar() -> None:
    """O juiz aprovou a resposta ruim de proposito: os vereditos dele nao valem."""
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(v.id, {**TESTE_OK, "completo": True, "controle_ok": False})
    with pytest.raises(AprovacaoBloqueada) as exc:
        await amb.equipe.aprovar(amb.loja, forcar=False)
    assert "controle" in str(exc.value)
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=True)
    assert aprovada.situacao is SituacaoPerfil.APROVADO


async def test_aprovar_teste_completo_com_controle_ok_aprova() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    await amb.equipe.registrar_teste(v.id, {**TESTE_OK, "completo": True, "controle_ok": True})
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=False)
    assert aprovada.situacao is SituacaoPerfil.APROVADO


async def test_aprovar_substitui_a_aprovada_anterior() -> None:
    amb = Ambiente()
    v1 = await _em_revisao(amb)
    await amb.equipe.aprovar(amb.loja, forcar=True)
    v2 = await _em_revisao(amb)
    await amb.equipe.aprovar(amb.loja, forcar=True)
    antiga = await amb.repo.obter(v1.id)
    nova = await amb.repo.obter(v2.id)
    assert antiga is not None and antiga.situacao is SituacaoPerfil.SUBSTITUIDO
    assert nova is not None and nova.situacao is SituacaoPerfil.APROVADO


async def test_aprovar_aceita_a_recusada_com_forcar_e_limpa_o_motivo() -> None:
    """A equipe reverte a recusa automatica: o aprovado anterior deixa de valer."""
    amb = Ambiente()
    anterior = await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    recusada = await amb.criar(
        SituacaoPerfil.RECUSADO, motivo_recusa="quebrou", teste=TESTE_QUEBRADO
    )
    with pytest.raises(AprovacaoBloqueada):
        await amb.equipe.aprovar(amb.loja, forcar=False)
    aprovada = await amb.equipe.aprovar(amb.loja, forcar=True)
    assert aprovada.id == recusada.id and aprovada.situacao is SituacaoPerfil.APROVADO
    assert aprovada.motivo_recusa is None and aprovada.aprovado_em == AGORA
    velha = await amb.repo.obter(anterior.id)
    assert velha is not None and velha.situacao is SituacaoPerfil.SUBSTITUIDO


async def test_aprovar_nao_pega_recusada_mais_velha_que_a_aprovada() -> None:
    amb = Ambiente()
    await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="quebrou")
    await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    with pytest.raises(VersaoNaoEncontrada):
        await amb.equipe.aprovar(amb.loja, forcar=True)


async def test_aprovar_sem_versao_em_revisao() -> None:
    amb = Ambiente()
    with pytest.raises(VersaoNaoEncontrada):
        await amb.equipe.aprovar(amb.loja, forcar=True)


async def test_recusar_grava_motivo_e_o_dono_ve() -> None:
    amb = Ambiente()
    await _em_revisao(amb)
    recusada = await amb.equipe.recusar(amb.loja, "  frases pouco naturais ")
    assert recusada.situacao is SituacaoPerfil.RECUSADO
    assert recusada.decidido_em == AGORA
    estado = await amb.dono.estado(amb.loja)
    assert estado.em_andamento is not None
    assert estado.em_andamento.situacao is SituacaoPerfil.RECUSADO
    assert estado.em_andamento.motivo_recusa == "frases pouco naturais"


async def test_recusar_aprovado_restaura_anterior() -> None:
    """A equipe recusa o perfil que ja vale: volta a valer a aprovada anterior."""
    amb = Ambiente()
    v1 = await amb.criar(
        SituacaoPerfil.SUBSTITUIDO, aprovado_em=AGORA - timedelta(days=2), decidido_em=AGORA
    )
    await amb.criar(SituacaoPerfil.SUBSTITUIDO)  # nunca aprovada: nao serve
    v3 = await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    recusada = await amb.equipe.recusar(amb.loja, "tom errado")
    assert recusada.id == v3.id and recusada.situacao is SituacaoPerfil.RECUSADO
    assert recusada.motivo_recusa == "tom errado"
    restaurada = await amb.repo.obter(v1.id)
    assert restaurada is not None and restaurada.situacao is SituacaoPerfil.APROVADO
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.id == v1.id
    assert estado.em_andamento is not None and estado.em_andamento.id == v3.id  # o dono ve o motivo


async def test_recusar_aprovado_sem_anterior_volta_ao_padrao() -> None:
    amb = Ambiente()
    await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    await amb.equipe.recusar(amb.loja, "tom errado")
    assert (await amb.dono.estado(amb.loja)).vigente is None


async def test_recusar_em_revisao_nao_mexe_na_aprovada_em_uso() -> None:
    amb = Ambiente()
    em_uso = await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    revisao = await amb.criar(SituacaoPerfil.EM_REVISAO, conta_no_limite=False)
    recusada = await amb.equipe.recusar(amb.loja, "x")
    assert recusada.id == revisao.id
    lida = await amb.repo.obter(em_uso.id)
    assert lida is not None and lida.situacao is SituacaoPerfil.APROVADO


async def test_recusar_sem_motivo_e_erro_de_validacao() -> None:
    amb = Ambiente()
    v = await _em_revisao(amb)
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.equipe.recusar(amb.loja, "   ")
    assert [e.caminho for e in exc.value.erros] == ["motivo"]
    lida = await amb.repo.obter(v.id)
    assert lida is not None and lida.situacao is SituacaoPerfil.EM_REVISAO


async def test_recusar_sem_versao_em_revisao() -> None:
    amb = Ambiente()
    with pytest.raises(VersaoNaoEncontrada):
        await amb.equipe.recusar(amb.loja, "x")
