"""Casos de uso da equipe: listar, ver, registrar teste, aprovar e recusar."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import (
    AprovacaoBloqueada,
    VersaoNaoEncontrada,
)
from app.domain.perfil_atendimento import SituacaoPerfil, TransicaoPerfilInvalida, VersaoPerfil
from tests.unit.application.perfil_atendimento.apoio import (
    AGORA,
    RESPOSTAS,
    Ambiente,
    arquivo,
)

TESTE_OK = {"custo_us": 0.07, "quebrados": [], "casos": {"giria": "ok"}}
TESTE_QUEBRADO = {"custo_us": 0.07, "quebrados": ["troca_com_diferenca"], "casos": {}}


async def _em_revisao(amb: Ambiente) -> VersaoPerfil:
    return (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)).versao


async def test_listar_em_revisao_traz_todas_as_lojas() -> None:
    amb = Ambiente()
    outra = uuid4()
    va = await _em_revisao(amb)
    vb = (await amb.dono.enviar_versao(outra, RESPOSTAS, [], consentimento=False)).versao
    await amb.dono.enviar_versao(uuid4(), RESPOSTAS, [arquivo()], consentimento=True)  # em leitura
    achadas = await amb.equipe.listar_em_revisao()
    assert {(loja, v.id) for loja, v in achadas} == {(amb.loja, va.id), (outra, vb.id)}


async def test_ver_mostra_a_versao_em_andamento_com_divergencias_e_teste() -> None:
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
    v = (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [arquivo()], consentimento=True)).versao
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
