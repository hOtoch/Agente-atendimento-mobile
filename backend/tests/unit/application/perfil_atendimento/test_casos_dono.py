"""Casos de uso do dono: enviar versao, estado, ativar e desativar."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from uuid import UUID

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import ArquivoConversa
from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from app.domain.perfil_atendimento import (
    NovaVersao,
    SituacaoPerfil,
    TomPartida,
    VersaoPerfil,
    aprovar,
)
from tests.unit.application.perfil_atendimento.apoio import (
    AGORA,
    RESPOSTAS,
    VOZ,
    Ambiente,
    arquivo,
)


async def test_so_questionario_cria_versao_em_revisao_sem_enfileirar() -> None:
    amb = Ambiente()
    resultado = await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)
    assert resultado.versao.situacao is SituacaoPerfil.EM_REVISAO
    assert resultado.versao.numero == 1
    assert resultado.versao.respostas == RESPOSTAS
    assert resultado.versao.conversas is None
    assert amb.fila.enfileiradas == []
    assert resultado.aviso is None


async def test_dois_arquivos_sem_consentimento_e_erro_e_nada_e_gravado() -> None:
    amb = Ambiente()
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(
            amb.loja, RESPOSTAS, [arquivo(), arquivo()], consentimento=False
        )
    assert "consentimento" in {e.caminho for e in exc.value.erros}
    assert await amb.repo.versoes(amb.loja) == []
    assert amb.fila.enfileiradas == []


async def test_mais_de_cinco_arquivos_e_erro() -> None:
    amb = Ambiente()
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [arquivo()] * 6, consentimento=True)
    assert "arquivos" in {e.caminho for e in exc.value.erros}
    assert await amb.repo.versoes(amb.loja) == []


async def test_respostas_invalidas_sao_erro_de_validacao() -> None:
    amb = Ambiente()
    invalidas = replace(RESPOSTAS, expressoes=("a", "b", "c", "d", "e", "f"))
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, invalidas, [], consentimento=False)
    assert "expressoes" in {e.caminho for e in exc.value.erros}
    assert await amb.repo.versoes(amb.loja) == []


async def test_arquivo_que_nao_e_export_e_erro_apontando_o_arquivo() -> None:
    amb = Ambiente()
    ruim = ArquivoConversa(texto="isto não é uma conversa", participante="Loja Ana")
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [arquivo(), ruim], consentimento=True)
    assert [e.caminho for e in exc.value.erros] == ["arquivos[1]"]
    assert await amb.repo.versoes(amb.loja) == []


async def test_participante_ausente_e_erro() -> None:
    amb = Ambiente()
    errado = ArquivoConversa(texto=arquivo().texto, participante="Outra Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [errado], consentimento=True)
    assert [e.caminho for e in exc.value.erros] == ["arquivos[0]"]


async def test_com_arquivos_cria_em_leitura_anonimizada_e_enfileira() -> None:
    amb = Ambiente()
    resultado = await amb.dono.enviar_versao(
        amb.loja, RESPOSTAS, [arquivo(), arquivo(cliente="João Lima")], consentimento=True
    )
    v = resultado.versao
    assert v.situacao is SituacaoPerfil.EM_LEITURA
    assert amb.fila.enfileiradas == [v.id]
    assert v.conversas is not None and len(v.conversas) == 2
    texto_guardado = " ".join(t for conversa in v.conversas for _, t in conversa)
    for proibido in ("Maria", "Souza", "João", "Lima", "3500"):
        assert proibido not in texto_guardado
    assert v.conversas[0][0][0] == "cliente"
    assert v.conversas[0][1][0] == "loja"


async def test_aviso_quando_ha_menos_de_20_mensagens_da_loja_no_total() -> None:
    amb = Ambiente()
    resultado = await amb.dono.enviar_versao(
        amb.loja, RESPOSTAS, [arquivo(10), arquivo(9)], consentimento=True
    )
    assert resultado.aviso is not None
    assert "20" in resultado.aviso
    assert resultado.versao.situacao is SituacaoPerfil.EM_LEITURA  # nao bloqueia


async def test_sem_aviso_com_20_ou_mais_mensagens_da_loja() -> None:
    amb = Ambiente()
    resultado = await amb.dono.enviar_versao(
        amb.loja, RESPOSTAS, [arquivo(10), arquivo(10)], consentimento=True
    )
    assert resultado.aviso is None


async def test_versao_nova_substitui_a_que_estava_em_revisao_e_a_aprovada_segue() -> None:
    amb = Ambiente()
    v1 = await amb.repo.criar_versao(
        amb.loja, NovaVersao(SituacaoPerfil.EM_REVISAO, RESPOSTAS, voz=VOZ)
    )
    await amb.repo.salvar(aprovar(v1, AGORA))
    v2 = (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)).versao
    v3 = (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)).versao
    situacoes = {v.numero: v.situacao for v in await amb.repo.versoes(amb.loja)}
    assert situacoes == {
        1: SituacaoPerfil.APROVADO,
        2: SituacaoPerfil.SUBSTITUIDO,
        3: SituacaoPerfil.EM_REVISAO,
    }
    assert (v2.numero, v3.numero) == (2, 3)
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.numero == 1
    assert estado.em_andamento is not None and estado.em_andamento.numero == 3


async def test_versao_nova_substitui_a_que_estava_em_leitura_e_apaga_as_conversas() -> None:
    amb = Ambiente()
    v1 = (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [arquivo()], consentimento=True)).versao
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)
    antiga = await amb.repo.obter(v1.id)
    assert antiga is not None
    assert antiga.situacao is SituacaoPerfil.SUBSTITUIDO
    assert antiga.conversas is None


async def test_recusada_nao_e_substituida() -> None:
    amb = Ambiente()
    v1 = (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)).versao
    await amb.equipe.recusar(amb.loja, "pouco natural")
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)
    antiga = await amb.repo.obter(v1.id)
    assert antiga is not None and antiga.situacao is SituacaoPerfil.RECUSADO


async def test_sem_arquivos_reaproveita_a_voz_da_versao_vigente() -> None:
    amb = Ambiente()
    v1 = await amb.repo.criar_versao(
        amb.loja, NovaVersao(SituacaoPerfil.EM_REVISAO, RESPOSTAS, voz=VOZ)
    )
    await amb.repo.salvar(aprovar(v1, AGORA))
    novas = replace(RESPOSTAS, tom=TomPartida.FORMAL)
    v2 = (await amb.dono.enviar_versao(amb.loja, novas, [], consentimento=False)).versao
    assert v2.voz == VOZ
    # o tom observado (descontraido) agora diverge do questionario (formal)
    assert len(v2.divergencias) == 1 and v2.divergencias[0].startswith("Tom")


async def test_sem_vigente_a_voz_fica_vazia() -> None:
    amb = Ambiente()
    v = (await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)).versao
    assert v.voz is None


async def test_estado_de_loja_sem_perfil() -> None:
    amb = Ambiente()
    estado = await amb.dono.estado(amb.loja)
    assert estado.ativo is True
    assert estado.vigente is None
    assert estado.em_andamento is None


async def test_estado_mostra_recusada_com_motivo() -> None:
    amb = Ambiente()
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)
    await amb.equipe.recusar(amb.loja, "frases pouco naturais")
    estado = await amb.dono.estado(amb.loja)
    assert estado.em_andamento is not None
    assert estado.em_andamento.situacao is SituacaoPerfil.RECUSADO
    assert estado.em_andamento.motivo_recusa == "frases pouco naturais"


async def test_recusada_antiga_nao_aparece_depois_de_uma_aprovacao_mais_nova() -> None:
    amb = Ambiente()
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)
    await amb.equipe.recusar(amb.loja, "não")
    await amb.dono.enviar_versao(amb.loja, RESPOSTAS, [], consentimento=False)
    await amb.equipe.aprovar(amb.loja, forcar=True)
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


@pytest.mark.parametrize("com_arquivo", [True, False])
async def test_enviar_trava_a_loja_antes_de_ler_as_versoes_anteriores(com_arquivo: bool) -> None:
    """Revisao 1 do PR #189: com dois envios simultaneos, ler as anteriores antes da trava
    deixava as duas versoes novas vivas (nenhuma substituia a outra)."""
    amb = Ambiente(repo=_RepoQueRegistra())
    await amb.dono.enviar_versao(
        amb.loja, RESPOSTAS, [arquivo()] if com_arquivo else [], consentimento=com_arquivo
    )
    chamadas = amb.repo.chamadas  # type: ignore[attr-defined]
    assert chamadas[0] == "travar_loja"
    assert "versoes" in chamadas
    assert chamadas.index("travar_loja") < chamadas.index("versoes")
    assert chamadas.index("travar_loja") < chamadas.index("criar_versao")
    # a lista das anteriores (que decide quem e substituido) vem depois da trava
    assert chamadas[chamadas.index("criar_versao") - 1] == "versoes"


async def test_envios_simultaneos_deixam_so_a_ultima_versao_viva() -> None:
    amb = Ambiente()
    await asyncio.gather(
        amb.dono.enviar_versao(amb.loja, RESPOSTAS, [arquivo()], consentimento=True),
        amb.dono.enviar_versao(amb.loja, RESPOSTAS, [arquivo()], consentimento=True),
    )
    vivas = [
        v
        for v in await amb.repo.versoes(amb.loja)
        if v.situacao in (SituacaoPerfil.EM_LEITURA, SituacaoPerfil.EM_REVISAO)
    ]
    assert [v.numero for v in vivas] == [2]
