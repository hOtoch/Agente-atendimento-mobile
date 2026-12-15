"""Casos de uso da equipe: ver, derrubar (recusar a versao em uso) e a versao de uma mensagem."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import SemPerfilEmUso
from app.application.perfil_atendimento.portas import MensagemNaoEncontrada
from app.domain.perfil_atendimento import SituacaoPerfil
from tests.unit.application.perfil_atendimento.apoio import AGORA, Ambiente


async def test_ver_sem_numero_e_a_versao_em_uso() -> None:
    amb = Ambiente()
    await amb.enviar()
    await amb.enviar()
    v = await amb.equipe.ver(amb.loja)
    assert v is not None and v.numero == 2 and v.situacao is SituacaoPerfil.APROVADO
    assert v.enviado_por_email == "dono@x.com" and v.aceite_em == AGORA


async def test_ver_por_numero_traz_a_versao_antiga() -> None:
    amb = Ambiente()
    await amb.enviar()
    await amb.enviar()
    v1 = await amb.equipe.ver(amb.loja, 1)
    assert v1 is not None and v1.situacao is SituacaoPerfil.SUBSTITUIDO
    assert await amb.equipe.ver(amb.loja, 9) is None


async def test_ver_sem_perfil_em_uso_e_none() -> None:
    amb = Ambiente()
    assert await amb.equipe.ver(amb.loja) is None
    await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="x")
    assert await amb.equipe.ver(amb.loja) is None


async def test_listar_em_uso_traz_a_aprovada_mais_recente_de_cada_loja() -> None:
    amb = Ambiente()
    outra = uuid4()
    await amb.enviar()
    await amb.enviar()
    await amb.enviar(loja=outra)
    sem_perfil = uuid4()
    await amb.criar(SituacaoPerfil.RECUSADO, sem_perfil, motivo_recusa="x")
    em_uso = {loja: v.numero for loja, v in await amb.equipe.listar_em_uso()}
    assert em_uso == {amb.loja: 2, outra: 1}


async def test_derrubar_restaura_anterior() -> None:
    """A equipe derruba o perfil que ja vale: volta a valer a aprovada anterior."""
    amb = Ambiente()
    v1 = await amb.criar(
        SituacaoPerfil.SUBSTITUIDO, aprovado_em=AGORA - timedelta(days=2), decidido_em=AGORA
    )
    await amb.criar(SituacaoPerfil.SUBSTITUIDO)  # nunca aprovada: nao serve
    v3 = await amb.criar(SituacaoPerfil.APROVADO)
    estado = await amb.equipe.derrubar(amb.loja, "  tom errado ")
    derrubada = await amb.repo.obter(v3.id)
    assert derrubada is not None and derrubada.situacao is SituacaoPerfil.RECUSADO
    assert derrubada.motivo_recusa == "tom errado"
    assert derrubada.decidido_em == AGORA
    restaurada = await amb.repo.obter(v1.id)
    assert restaurada is not None and restaurada.situacao is SituacaoPerfil.APROVADO
    assert estado.vigente is not None and estado.vigente.id == v1.id
    assert estado.recusada is not None and estado.recusada.id == v3.id  # o dono ve o motivo


async def test_derrubar_sem_anterior_volta_ao_padrao() -> None:
    amb = Ambiente()
    await amb.enviar()
    estado = await amb.equipe.derrubar(amb.loja, "tom errado")
    assert estado.vigente is None
    assert estado.recusada is not None and estado.recusada.motivo_recusa == "tom errado"
    assert (await amb.dono.estado(amb.loja)).vigente is None


async def test_derrubar_sem_motivo() -> None:
    amb = Ambiente()
    v = (await amb.enviar()).vigente
    assert v is not None
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.equipe.derrubar(amb.loja, "   ")
    assert [e.caminho for e in exc.value.erros] == ["motivo"]
    lida = await amb.repo.obter(v.id)
    assert lida is not None and lida.situacao is SituacaoPerfil.APROVADO


async def test_derrubar_sem_perfil_em_uso() -> None:
    amb = Ambiente()
    with pytest.raises(SemPerfilEmUso):
        await amb.equipe.derrubar(amb.loja, "x")
    await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="ja derrubada")
    with pytest.raises(SemPerfilEmUso):
        await amb.equipe.derrubar(amb.loja, "x")


async def test_versao_da_mensagem_traz_o_formulario_e_o_aceite() -> None:
    amb = Ambiente()
    v = (await amb.enviar()).vigente
    assert v is not None
    mensagem = uuid4()
    amb.repo.registrar_mensagem(mensagem, v.id)
    achada = await amb.equipe.versao_da_mensagem(mensagem)
    assert achada is not None and achada.id == v.id
    assert achada.respostas == v.respostas and achada.aceite_texto == v.aceite_texto


async def test_versao_da_mensagem_sem_perfil_e_none() -> None:
    amb = Ambiente()
    mensagem = uuid4()
    amb.repo.registrar_mensagem(mensagem, None)
    assert await amb.equipe.versao_da_mensagem(mensagem) is None


async def test_versao_da_mensagem_inexistente() -> None:
    amb = Ambiente()
    with pytest.raises(MensagemNaoEncontrada):
        await amb.equipe.versao_da_mensagem(uuid4())
