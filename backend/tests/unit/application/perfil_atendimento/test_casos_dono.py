"""Casos de uso do dono: enviar versao (vale na hora, com o aceite), estado, ativar e desativar."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilDono
from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from app.domain.perfil_atendimento import (
    TEXTO_ACEITE,
    NovaVersao,
    SituacaoPerfil,
    VersaoPerfil,
)
from tests.unit.application.perfil_atendimento.apoio import AGORA, RESPOSTAS, Ambiente


async def test_envio_com_aceite_vira_vigente_e_substitui_a_anterior() -> None:
    amb = Ambiente()
    primeira = (await amb.enviar()).vigente
    estado = await amb.enviar(replace(RESPOSTAS, expressoes=("beleza",)))
    assert primeira is not None and estado.vigente is not None
    assert estado.vigente.numero == 2
    assert estado.vigente.situacao is SituacaoPerfil.APROVADO
    assert estado.vigente.respostas.expressoes == ("beleza",)
    assert estado.vigente.aprovado_em == AGORA
    anterior = await amb.repo.obter(primeira.id)
    assert anterior is not None and anterior.situacao is SituacaoPerfil.SUBSTITUIDO
    assert estado.recusada is None


async def test_envio_grava_quem_enviou_e_o_aceite() -> None:
    amb = Ambiente()
    estado = await amb.enviar()
    v = estado.vigente
    assert v is not None
    assert v.enviado_por == amb.dono_id
    assert v.enviado_por_email == "dono@x.com"
    assert v.aceite_em == AGORA
    assert v.aceite_texto == TEXTO_ACEITE


async def test_o_aceite_gravado_e_o_texto_que_valia_no_envio() -> None:
    amb = Ambiente()
    v = (await amb.enviar()).vigente
    assert v is not None
    gravada = await amb.repo.obter(v.id)
    assert gravada is not None and gravada.aceite_texto == TEXTO_ACEITE


async def test_envio_sem_aceite_nao_grava() -> None:
    amb = Ambiente()
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS, aceite=False, enviado_por=amb.dono_id)
    assert [(e.caminho, e.mensagem) for e in exc.value.erros] == [
        ("aceite", "Marque o aceite para enviar.")
    ]
    assert await amb.repo.versoes(amb.loja) == []


async def test_aceite_ausente_e_erros_do_formulario_vem_juntos() -> None:
    amb = Ambiente()
    invalidas = replace(RESPOSTAS, expressoes=("a", "b", "c", "d", "e", "f"))
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, invalidas, aceite=False, enviado_por=amb.dono_id)
    assert {e.caminho for e in exc.value.erros} == {"expressoes", "aceite"}


async def test_envio_nao_enfileira_nada() -> None:
    """A fabrica dos casos do dono nao recebe fila nem testador: a assinatura nao tem mais essas
    portas (o teste automatico saiu na spec 045)."""
    amb = Ambiente()
    CasosPerfilDono(amb.repo, amb.relogio)  # repositorio e relogio, so
    with pytest.raises(TypeError):
        CasosPerfilDono(amb.repo, object(), amb.relogio)  # type: ignore[call-arg]
    assert (await amb.enviar()).vigente is not None


async def test_sem_limite_diario() -> None:
    amb = Ambiente()
    for _ in range(4):
        estado = await amb.enviar()
    assert estado.vigente is not None and estado.vigente.numero == 4  # o 4o do dia vale


async def test_envio_grava_o_texto_repetido_uma_vez_so() -> None:
    """Revisao 1 do PR do M19 (2026-12-04): 5 cumprimentos com 3 distintos passavam na
    validacao e os 5 iam para a versao (e para o prompt)."""
    amb = Ambiente()
    repetidas = replace(
        RESPOSTAS,
        cumprimentos=("Opa, tudo certo?", "opa, tudo certo?", "Opa, tudo certo?", "Olá", "Oi"),
        frases=("Opa, tudo certo?", "Bora fechar?"),
    )
    estado = await amb.enviar(repetidas)
    (gravada,) = await amb.repo.versoes(amb.loja)
    for versao in (estado.vigente, gravada):
        assert versao is not None
        assert versao.respostas.cumprimentos == ("Opa, tudo certo?", "Olá", "Oi")
        assert versao.respostas.frases == ("Bora fechar?",)


async def test_respostas_invalidas_sao_erro_de_validacao_e_nada_e_gravado() -> None:
    amb = Ambiente()
    invalidas = replace(RESPOSTAS, expressoes=("a", "b", "c", "d", "e", "f"))
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.enviar(invalidas)
    assert "expressoes" in {e.caminho for e in exc.value.erros}
    assert await amb.repo.versoes(amb.loja) == []


async def test_palavrao_e_erro_com_o_caminho_do_campo() -> None:
    amb = Ambiente()
    ruim = replace(RESPOSTAS, frases=("Tudo certo", "Seu merda, volta aqui"))
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.enviar(ruim)
    assert [e.caminho for e in exc.value.erros] == ["frases.1"]


async def test_recusada_nao_e_substituida_e_some_do_estado_com_o_envio_novo() -> None:
    amb = Ambiente()
    v1 = await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="pouco natural")
    estado = await amb.enviar()
    antiga = await amb.repo.obter(v1.id)
    assert antiga is not None and antiga.situacao is SituacaoPerfil.RECUSADO
    assert estado.vigente is not None and estado.recusada is None


async def test_estado_de_loja_sem_perfil() -> None:
    amb = Ambiente()
    estado = await amb.dono.estado(amb.loja)
    assert estado.ativo is True
    assert estado.vigente is None
    assert estado.recusada is None


async def test_estado_mostra_a_recusada_pela_equipe_com_motivo() -> None:
    amb = Ambiente()
    await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="não deu")
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is None
    assert estado.recusada is not None
    assert estado.recusada.motivo_recusa == "não deu"


async def test_recusada_antiga_nao_aparece_depois_de_uma_aprovacao_mais_nova() -> None:
    amb = Ambiente()
    await amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="não")
    await amb.criar(SituacaoPerfil.APROVADO)
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.numero == 2
    assert estado.recusada is None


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
    deixava as duas versoes novas vivas (nenhuma substituia a outra)."""
    amb = Ambiente()
    amb.repo = _RepoQueRegistra()
    await amb.enviar()
    chamadas = amb.repo.chamadas  # type: ignore[attr-defined]
    assert chamadas[0] == "travar_loja"
    assert chamadas.index("travar_loja") < chamadas.index("versoes")
    assert chamadas.index("travar_loja") < chamadas.index("criar_versao")


async def test_envios_simultaneos_deixam_so_a_ultima_versao_em_uso() -> None:
    amb = Ambiente()
    await asyncio.gather(amb.enviar(), amb.enviar())
    em_uso = [v for v in await amb.repo.versoes(amb.loja) if v.situacao is SituacaoPerfil.APROVADO]
    assert [v.numero for v in em_uso] == [2]


async def test_o_dia_seguinte_nao_muda_nada() -> None:
    amb = Ambiente()
    await amb.enviar()
    amb.relogio.definir(AGORA + timedelta(days=1))
    estado = await amb.enviar()
    assert estado.vigente is not None and estado.vigente.numero == 2
    assert estado.vigente.aceite_em == AGORA + timedelta(days=1)
