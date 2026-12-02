"""`ExecutarComandoCliente`: `/reset` e `/ia` sobre o painel em memoria."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.canal import Canal, MensagemEntrada, TipoMensagem
from app.application.comandos_cliente import (
    EVENTO_COMANDO_CLIENTE,
    RESPOSTA_IA,
    RESPOSTA_IA_JA_ATENDENDO,
    RESPOSTA_RESET,
    ExecutarComandoCliente,
)
from app.application.handoff import CasosHandoff
from app.application.painel.casos_de_uso import CasosPainel
from app.application.painel.eventos import EventoDonoMudou, EventoLeadRemovido
from app.application.painel.memoria import PublicadorEmMemoria, RepositorioPainelEmMemoria
from app.application.painel.portas import DONO_IA, DONO_VENDEDOR
from app.domain.comandos import ComandoCliente

AGORA = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


class LeadsFalsos:
    """`obter_ou_criar` sobre o mesmo repositorio do painel (o lead ja existe)."""

    def __init__(self, repo: RepositorioPainelEmMemoria) -> None:
        self._repo = repo

    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        for lead in self._repo.leads.values():
            if (lead.loja_id, lead.canal, lead.telefone) == (loja_id, canal, contato):
                assert lead.conversa_id is not None
                return lead.id, lead.conversa_id
        raise AssertionError("lead inexistente no cenario")


class Cenario:
    def __init__(self) -> None:
        self.loja = uuid4()
        self.repo = RepositorioPainelEmMemoria()
        self.publicador = PublicadorEmMemoria()
        self.casos = CasosPainel(
            repo=self.repo,
            publicador=self.publicador,
            handoff=CasosHandoff(
                repo=self.repo,
                publicador=self.publicador,
                transcricao=RepositorioTranscricaoEmMemoria(),
                atendimento=RepositorioAtendimentoEmMemoria(),
                agora=lambda: AGORA,
            ),
            canais={},
            agora=lambda: AGORA,
        )
        self.executar = ExecutarComandoCliente(
            leads=LeadsFalsos(self.repo), casos=self.casos, eventos=self.repo
        )

    def lead(self, *, dono: str = DONO_IA, canal: Canal = Canal.WHATSAPP) -> UUID:
        lead_id = self.repo.adicionar_lead(
            self.loja, telefone="5511999990000", canal=canal, dono=dono, estado=EstadoAtendimento()
        )
        self.repo.adicionar_mensagem(lead_id, autor="cliente", texto="oi")
        return lead_id

    def msg(self, texto: str, canal: Canal = Canal.WHATSAPP) -> MensagemEntrada:
        return MensagemEntrada(
            loja_id=self.loja,
            canal=canal,
            id_externo="m1",
            remetente="5511999990000",
            tipo=TipoMensagem.TEXTO,
            texto=texto,
            midia_url=None,
            recebida_em=AGORA,
        )


async def test_reset_apaga_o_lead_publica_a_remocao_e_responde() -> None:
    c = Cenario()
    lead_id = c.lead()
    resposta = await c.executar(c.msg("/reset"), ComandoCliente.RESET)
    assert resposta == RESPOSTA_RESET == "Conversa reiniciada. Como posso te ajudar?"
    assert lead_id not in c.repo.leads
    assert [type(e) for _, e in c.publicador.publicados] == [EventoLeadRemovido]


async def test_reset_grava_o_evento_antes_de_apagar() -> None:
    c = Cenario()
    lead_id = c.lead()
    await c.executar(c.msg("/reset"), ComandoCliente.RESET)
    # o repositorio em memoria guarda os eventos por lead; no banco o lead_id vira NULL
    [evento] = [e for e in c.repo.eventos_de(lead_id) if e.tipo == EVENTO_COMANDO_CLIENTE]
    assert evento.payload == {"comando": "reset", "canal": "whatsapp"}


async def test_ia_devolve_a_conversa_do_vendedor_e_responde() -> None:
    c = Cenario()
    lead_id = c.lead(dono=DONO_VENDEDOR)
    resposta = await c.executar(c.msg("/ia"), ComandoCliente.IA)
    assert resposta == RESPOSTA_IA
    assert c.repo.leads[lead_id].dono == DONO_IA
    assert any(isinstance(e, EventoDonoMudou) for _, e in c.publicador.publicados)
    [evento] = [e for e in c.repo.eventos_de(lead_id) if e.tipo == EVENTO_COMANDO_CLIENTE]
    assert evento.payload == {"comando": "ia", "canal": "whatsapp"}


async def test_ia_zera_o_pedido_de_handoff_da_conversa_aguardando_vendedor() -> None:
    c = Cenario()
    lead_id = c.lead(dono=DONO_VENDEDOR)  # dono vendedor sem vendedor atribuido
    assert c.repo.leads[lead_id].vendedor_id is None
    await c.executar(c.msg("/ia"), ComandoCliente.IA)
    assert c.repo.leads[lead_id].dono == DONO_IA


async def test_ia_com_a_conversa_ja_na_ia_nao_falha() -> None:
    c = Cenario()
    lead_id = c.lead(dono=DONO_IA)
    resposta = await c.executar(c.msg("/ia"), ComandoCliente.IA)
    assert resposta == RESPOSTA_IA_JA_ATENDENDO
    assert c.repo.leads[lead_id].dono == DONO_IA


@pytest.mark.parametrize("canal", [Canal.WEBCHAT, Canal.WHATSAPP])
async def test_mesmo_comportamento_nos_canais(canal: Canal) -> None:
    c = Cenario()
    lead_id = c.lead(canal=canal)
    resposta = await c.executar(c.msg("/reset", canal), ComandoCliente.RESET)
    assert resposta == RESPOSTA_RESET
    assert lead_id not in c.repo.leads
