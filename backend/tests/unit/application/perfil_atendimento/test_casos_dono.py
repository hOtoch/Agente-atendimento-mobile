"""Casos de uso do dono: enviar versao (formulario, limite diario), estado, ativar e desativar."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import LimiteDeTestesAtingido
from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from app.domain.perfil_atendimento import (
    LIMITE_TESTES_DIA,
    NovaVersao,
    SituacaoPerfil,
    VersaoPerfil,
)
from tests.unit.application.perfil_atendimento.apoio import AGORA, RESPOSTAS, Ambiente


async def test_envio_cria_em_teste_e_enfileira() -> None:
    amb = Ambiente()
    v = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    assert v.situacao is SituacaoPerfil.EM_TESTE
    assert v.numero == 1
    assert v.respostas == RESPOSTAS
    assert v.tentativas_teste == 0 and v.conta_no_limite is True
    assert amb.fila.ids == [v.id]
    assert amb.fila.enfileirados[0].atraso_s == 0 and amb.fila.enfileirados[0].tentativa == 0


async def test_envio_grava_o_texto_repetido_uma_vez_so() -> None:
    """Revisao 1 do PR do M19 (2026-12-04): 5 cumprimentos com 3 distintos passavam na
    validacao e os 5 iam para a versao (e para o prompt)."""
    amb = Ambiente()
    repetidas = replace(
        RESPOSTAS,
        cumprimentos=("Opa, tudo certo?", "opa, tudo certo?", "Opa, tudo certo?", "Olá", "Oi"),
        frases=("Opa, tudo certo?", "Bora fechar?"),
    )
    v = await amb.dono.enviar_versao(amb.loja, repetidas)
    (gravada,) = await amb.repo.versoes(amb.loja)
    for versao in (v, gravada):
        assert versao.respostas.cumprimentos == ("Opa, tudo certo?", "Olá", "Oi")
        assert versao.respostas.frases == ("Bora fechar?",)


async def test_respostas_invalidas_sao_erro_de_validacao_e_nada_e_gravado() -> None:
    amb = Ambiente()
    invalidas = replace(RESPOSTAS, expressoes=("a", "b", "c", "d", "e", "f"))
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, invalidas)
    assert "expressoes" in {e.caminho for e in exc.value.erros}
    assert await amb.repo.versoes(amb.loja) == []
    assert amb.fila.ids == []


async def test_palavrao_e_erro_com_o_caminho_do_campo() -> None:
    amb = Ambiente()
    ruim = replace(RESPOSTAS, frases=("Tudo certo", "Seu merda, volta aqui"))
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, ruim)
    assert [e.caminho for e in exc.value.erros] == ["frases.1"]


async def test_limite_diario() -> None:
    amb = Ambiente()
    for _ in range(LIMITE_TESTES_DIA):
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    enfileirados = len(amb.fila.enfileirados)
    with pytest.raises(LimiteDeTestesAtingido) as exc:
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    assert str(exc.value) == "Você já enviou 3 perfis hoje. Pode reenviar amanhã."
    assert len(await amb.repo.versoes(amb.loja)) == LIMITE_TESTES_DIA  # nada criado
    assert len(amb.fila.enfileirados) == enfileirados  # nada enfileirado


async def test_limite_e_por_loja() -> None:
    amb = Ambiente()
    for _ in range(LIMITE_TESTES_DIA):
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    v = await amb.dono.enviar_versao(uuid4(), RESPOSTAS)
    assert v.situacao is SituacaoPerfil.EM_TESTE


async def test_limite_recomeca_no_dia_seguinte_em_brasilia() -> None:
    amb = Ambiente()
    for _ in range(LIMITE_TESTES_DIA):
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    # 02:59 UTC do dia 5 ainda e 23:59 do dia 4 em Brasilia: segue no mesmo dia
    amb.relogio.definir(AGORA.replace(day=5, hour=2, minute=59))
    with pytest.raises(LimiteDeTestesAtingido):
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    amb.relogio.definir(AGORA.replace(day=5, hour=3, minute=0))
    assert (await amb.dono.enviar_versao(amb.loja, RESPOSTAS)).numero == LIMITE_TESTES_DIA + 1


async def test_falha_nossa_nao_conta_no_limite() -> None:
    amb = Ambiente()
    ultima = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    for _ in range(LIMITE_TESTES_DIA - 1):
        ultima = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    await amb.repo.salvar(
        replace(ultima, situacao=SituacaoPerfil.EM_REVISAO, conta_no_limite=False)
    )
    assert (await amb.dono.enviar_versao(amb.loja, RESPOSTAS)).numero == LIMITE_TESTES_DIA + 1


async def test_reenvio_substitui_a_que_estava_em_teste_ou_em_revisao_e_a_aprovada_segue() -> None:
    amb = Ambiente()
    v1 = await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    v2 = await amb.criar(SituacaoPerfil.EM_REVISAO, conta_no_limite=False)
    v3 = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    v4 = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    situacoes = {v.numero: v.situacao for v in await amb.repo.versoes(amb.loja)}
    assert situacoes == {
        v1.numero: SituacaoPerfil.APROVADO,
        v2.numero: SituacaoPerfil.SUBSTITUIDO,
        v3.numero: SituacaoPerfil.SUBSTITUIDO,
        v4.numero: SituacaoPerfil.EM_TESTE,
    }
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.numero == v1.numero
    assert estado.em_andamento is not None and estado.em_andamento.numero == v4.numero


async def test_recusada_nao_e_substituida() -> None:
    amb = Ambiente()
    v1 = await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="pouco natural")
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    antiga = await amb.repo.obter(v1.id)
    assert antiga is not None and antiga.situacao is SituacaoPerfil.RECUSADO


async def test_estado_de_loja_sem_perfil() -> None:
    amb = Ambiente()
    estado = await amb.dono.estado(amb.loja)
    assert estado.ativo is True
    assert estado.vigente is None
    assert estado.em_andamento is None


async def test_estado_mostra_em_teste_em_revisao_e_recusada_com_motivo() -> None:
    amb = Ambiente()
    v = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    assert (await amb.dono.estado(amb.loja)).em_andamento == v
    recusada = replace(v, situacao=SituacaoPerfil.RECUSADO, motivo_recusa="não deu")
    await amb.repo.salvar(recusada)
    estado = await amb.dono.estado(amb.loja)
    assert estado.em_andamento is not None
    assert estado.em_andamento.situacao is SituacaoPerfil.RECUSADO
    assert estado.em_andamento.motivo_recusa == "não deu"


async def test_recusada_antiga_nao_aparece_depois_de_uma_aprovacao_mais_nova() -> None:
    amb = Ambiente()
    await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="não")
    await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.numero == 2
    assert estado.em_andamento is None


async def test_desativar_e_ativar() -> None:
    amb = Ambiente()
    assert (await amb.dono.desativar(amb.loja)).ativo is False
    assert await amb.repo.ativo(amb.loja) is False
    assert (await amb.dono.ativar(amb.loja)).ativo is True


class _RepoQueRegistra(RepositorioPerfisEmMemoria):
    def __init__(self) -> None:
        super().__init__()
        self.chamadas: list[str] = []

    async def travar_loja(self, loja_id: UUID) -> None:
        self.chamadas.append("travar_loja")
        await super().travar_loja(loja_id)

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        self.chamadas.append("versoes")
        return await super().versoes(loja_id)

    async def criar_versao(self, loja_id: UUID, nova: NovaVersao) -> VersaoPerfil:
        self.chamadas.append("criar_versao")
        return await super().criar_versao(loja_id, nova)


async def test_enviar_trava_a_loja_antes_de_ler_as_versoes_anteriores() -> None:
    """Revisao 1 do PR #189: com dois envios simultaneos, ler as anteriores antes da trava
    deixava as duas versoes novas vivas (nenhuma substituia a outra). Agora tambem protege o
    limite diario: a contagem tem de vir depois da trava."""
    amb = Ambiente()
    amb.repo = _RepoQueRegistra()
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    chamadas = amb.repo.chamadas  # type: ignore[attr-defined]
    assert chamadas[0] == "travar_loja"
    assert chamadas.index("travar_loja") < chamadas.index("versoes")
    assert chamadas.index("travar_loja") < chamadas.index("criar_versao")


async def test_envios_simultaneos_deixam_so_a_ultima_versao_viva() -> None:
    amb = Ambiente()
    await asyncio.gather(
        amb.dono.enviar_versao(amb.loja, RESPOSTAS), amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    )
    vivas = [
        v
        for v in await amb.repo.versoes(amb.loja)
        if v.situacao in (SituacaoPerfil.EM_TESTE, SituacaoPerfil.EM_REVISAO)
    ]
    assert [v.numero for v in vivas] == [2]
