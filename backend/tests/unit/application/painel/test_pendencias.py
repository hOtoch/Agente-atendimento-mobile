"""Pendencia por login no painel (spec 047): ordem, Nova, nao vistas e "Precisa de voce".

Repositorio e "vistos" em memoria; o relogio e controlado para dizer o que veio antes e depois
do visto. O recorte do vendedor e o da 046 (`pode_ver_lead`).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.auth.modelos import Solicitante
from app.application.canal import Canal
from app.application.handoff import CasosHandoff, LeadNaoEncontrado
from app.application.painel.casos_de_uso import CardLead, CasosPainel
from app.application.painel.memoria import (
    PublicadorEmMemoria,
    RepositorioPainelEmMemoria,
    VistosEmMemoria,
)
from app.domain.acesso import Papel

T0 = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)


def _min(n: int) -> datetime:
    return T0 + timedelta(minutes=n)


class Cenario:
    def __init__(self) -> None:
        self.loja = uuid4()
        self.ana, self.bruno = uuid4(), uuid4()
        self.u_ana, self.u_bruno, self.u_gerente = uuid4(), uuid4(), uuid4()
        self.agora = _min(60)
        self.repo = RepositorioPainelEmMemoria()
        self.repo.adicionar_vendedor(self.loja, self.ana, "Ana")
        self.repo.adicionar_vendedor(self.loja, self.bruno, "Bruno")
        self.repo.adicionar_login(self.loja, self.u_ana, nome="Ana", vendedor_id=self.ana)
        self.repo.adicionar_login(self.loja, self.u_bruno, nome="Bruno", vendedor_id=self.bruno)
        self.repo.adicionar_login(self.loja, self.u_gerente, nome="Carlos")
        self.vistos = VistosEmMemoria(self.repo)
        publicador = PublicadorEmMemoria()
        self.casos = CasosPainel(
            repo=self.repo,
            publicador=publicador,
            handoff=CasosHandoff(
                repo=self.repo,
                publicador=publicador,
                transcricao=RepositorioTranscricaoEmMemoria(),
                atendimento=RepositorioAtendimentoEmMemoria(),
                agora=lambda: self.agora,
            ),
            canais={},
            agora=lambda: self.agora,
            vistos=self.vistos,
        )

    def lead(self, tel: str, **kw: object) -> UUID:
        return self.repo.adicionar_lead(self.loja, telefone=tel, canal=Canal.WHATSAPP, **kw)  # type: ignore[arg-type]

    def msg(self, lead: UUID, autor: str, quando: datetime) -> None:
        self.repo.adicionar_mensagem(lead, autor=autor, texto="oi", em=quando)

    def ana_logada(self) -> Solicitante:
        return Solicitante(Papel.VENDEDOR, self.u_ana, self.ana, None, False)

    def bruno_logado(self) -> Solicitante:
        return Solicitante(Papel.VENDEDOR, self.u_bruno, self.bruno, None, False)

    def gerente(self) -> Solicitante:
        return Solicitante(Papel.GERENTE, self.u_gerente, None, None, False)

    def admin(self) -> Solicitante:
        return Solicitante(Papel.GERENTE, uuid4(), None, None, True)

    async def cards(self, quem: Solicitante) -> dict[UUID, CardLead]:
        colunas = await self.casos.kanban(self.loja, solicitante=quem)
        return {card.id: card for col in colunas for card in col.leads}


@pytest.fixture
def c() -> Cenario:
    return Cenario()


# --- ultima mensagem -------------------------------------------------------------------------


async def test_card_traz_a_ultima_mensagem_de_qualquer_autor(c: Cenario) -> None:
    lead = c.lead("1")
    c.msg(lead, "cliente", _min(1))
    c.msg(lead, "ia", _min(2))
    c.msg(lead, "vendedor", _min(7))
    sem_mensagem = c.lead("2")

    cards = await c.cards(c.gerente())

    assert cards[lead].ultima_mensagem_em == _min(7)
    assert cards[sem_mensagem].ultima_mensagem_em is None


# --- Nova, contador e bloco -----------------------------------------------------------------


async def test_conversa_atribuida_e_nunca_aberta_e_nova_para_a_ana(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))

    p = (await c.cards(c.ana_logada()))[lead].pendencia

    assert p.nova and p.nao_vistas == 0 and not p.aguardando_sem_vendedor


async def test_abrir_zera_o_nova_e_mensagem_nova_do_cliente_vira_contador(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    c.agora = _min(10)
    await c.casos.marcar_visto(c.loja, lead, solicitante=c.ana_logada())
    assert (await c.cards(c.ana_logada()))[lead].pendencia.nova is False

    for n in (11, 12, 13):
        c.msg(lead, "cliente", _min(n))
    c.msg(lead, "ia", _min(14))  # a IA nao conta

    p = (await c.cards(c.ana_logada()))[lead].pendencia
    assert not p.nova and p.nao_vistas == 3


async def test_visto_de_outro_login_nao_conta_para_a_ana(c: Cenario) -> None:
    """O gerente (ou o Bruno) abrir a conversa da Ana nao a tira do Nova dela."""
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    await c.casos.marcar_visto(c.loja, lead, solicitante=c.gerente())

    assert (await c.cards(c.ana_logada()))[lead].pendencia.nova


async def test_visto_vale_por_login_e_nao_por_aparelho(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    await c.casos.marcar_visto(c.loja, lead, solicitante=c.ana_logada())  # "no celular"

    # outra requisicao do mesmo login ("no computador"): mesmo usuario_id
    outra_sessao = Solicitante(Papel.VENDEDOR, c.u_ana, c.ana, None, False)
    assert not (await c.cards(outra_sessao))[lead].pendencia.nova


async def test_visto_nao_volta_no_tempo(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    c.agora = _min(20)
    await c.casos.marcar_visto(c.loja, lead, solicitante=c.ana_logada())
    c.agora = _min(5)  # relogio atrasado
    await c.casos.marcar_visto(c.loja, lead, solicitante=c.ana_logada())
    c.msg(lead, "cliente", _min(10))  # antes do visto mais novo

    assert (await c.cards(c.ana_logada()))[lead].pendencia.nao_vistas == 0


async def test_atribuicao_antiga_nao_vira_nova(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuicao_antiga=True)
    c.msg(lead, "cliente", _min(5))

    p = (await c.cards(c.ana_logada()))[lead].pendencia
    assert not p.nova and p.nao_vistas == 0


async def test_aguardando_sem_vendedor_pede_a_todos_menos_ao_admin(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor")

    for quem in (c.ana_logada(), c.bruno_logado(), c.gerente()):
        assert (await c.cards(quem))[lead].pendencia.aguardando_sem_vendedor
    assert (await c.cards(c.admin()))[lead].pendencia.aguardando_sem_vendedor is False


async def test_conversa_com_a_ia_sem_vendedor_nao_pede_nada(c: Cenario) -> None:
    lead = c.lead("1")
    c.msg(lead, "cliente", _min(5))

    assert not (await c.cards(c.ana_logada()))[lead].pendencia.nao_vistas


async def test_gerente_ve_nova_da_ana_mas_nao_precisa_de_voce(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))

    p = (await c.cards(c.gerente()))[lead].pendencia
    assert p.nova_do_vendedor and not p.nova
    resumo = await c.casos.pendencias(c.loja, solicitante=c.gerente())
    assert resumo.total == 0

    # quando a Ana abre, o selo some para o gerente
    await c.casos.marcar_visto(c.loja, lead, solicitante=c.ana_logada())
    assert not (await c.cards(c.gerente()))[lead].pendencia.nova_do_vendedor


async def test_vendedor_nao_ve_nova_do_vendedor(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.bruno, atribuido_em=_min(0))
    # a Ana nem ve a conversa do Bruno; o Bruno ve como Nova dele
    assert lead not in await c.cards(c.ana_logada())
    p = (await c.cards(c.bruno_logado()))[lead].pendencia
    assert p.nova and not p.nova_do_vendedor


async def test_gerente_com_vendedor_ligado_recebe_as_dele(c: Cenario) -> None:
    ligado = Cenario()
    ligado.repo.adicionar_login(
        ligado.loja, ligado.u_gerente, nome="Carlos", vendedor_id=ligado.bruno
    )
    lead = ligado.lead("1", dono="vendedor", vendedor_id=ligado.bruno, atribuido_em=_min(0))
    ligado.msg(lead, "cliente", _min(3))

    p = (await ligado.cards(ligado.gerente()))[lead].pendencia

    assert p.nova and p.nao_vistas == 1 and not p.nova_do_vendedor


async def test_admin_tem_pendencia_vazia_em_tudo(c: Cenario) -> None:
    c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    c.lead("2", dono="vendedor")

    cards = (await c.cards(c.admin())).values()
    assert len(cards) == 2 and all(not x.pendencia.nova for x in cards)
    assert all(x.pendencia.nova_do_vendedor is False for x in cards)
    assert (await c.casos.pendencias(c.loja, solicitante=c.admin())).total == 0


# --- pendencias (menu e aba) ----------------------------------------------------------------


async def test_pendencias_lista_so_o_que_pede_o_login_da_mais_recente_para_a_mais_antiga(
    c: Cenario,
) -> None:
    nova = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    aberta = c.lead("2", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    aguardando = c.lead("3", dono="vendedor")
    c.lead("4")  # IA sem vendedor
    c.lead("5", dono="vendedor", vendedor_id=c.bruno, atribuido_em=_min(0))  # do Bruno
    c.msg(nova, "cliente", _min(2))
    c.msg(aguardando, "cliente", _min(9))
    c.agora = _min(30)
    await c.casos.marcar_visto(c.loja, aberta, solicitante=c.ana_logada())

    resumo = await c.casos.pendencias(c.loja, solicitante=c.ana_logada())

    assert resumo.total == 2
    assert resumo.leads == [aguardando, nova]


async def test_pendencias_sem_vistos_configurado_e_vazio() -> None:
    repo = RepositorioPainelEmMemoria()
    publicador = PublicadorEmMemoria()
    casos = CasosPainel(
        repo=repo,
        publicador=publicador,
        handoff=CasosHandoff(
            repo=repo,
            publicador=publicador,
            transcricao=RepositorioTranscricaoEmMemoria(),
            atendimento=RepositorioAtendimentoEmMemoria(),
        ),
        canais={},
    )
    loja = uuid4()
    repo.adicionar_lead(loja, telefone="1", canal=Canal.WHATSAPP, dono="vendedor")

    assert (await casos.pendencias(loja, solicitante=None)).total == 0
    colunas = await casos.kanban(loja)
    assert colunas[0].leads[0].pendencia.aguardando_sem_vendedor is False


# --- marcar_visto ---------------------------------------------------------------------------


async def test_marcar_visto_de_conversa_alheia_e_404(c: Cenario) -> None:
    da_bruno = c.lead("1", dono="vendedor", vendedor_id=c.bruno, atribuido_em=_min(0))
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.marcar_visto(c.loja, da_bruno, solicitante=c.ana_logada())
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.marcar_visto(c.loja, uuid4(), solicitante=c.gerente())
    assert c.vistos.registros == {}


async def test_admin_nao_grava_visto(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))

    await c.casos.marcar_visto(c.loja, lead, solicitante=c.admin())

    assert c.vistos.registros == {}
    assert (await c.cards(c.ana_logada()))[lead].pendencia.nova


# --- assumir e responder contam como ter visto ---------------------------------------------


async def test_quem_assume_nao_fica_com_nova_na_propria_conversa(c: Cenario) -> None:
    lead = c.lead("1")

    await c.casos.assumir(c.loja, lead, solicitante=c.ana_logada())

    p = (await c.cards(c.ana_logada()))[lead].pendencia
    assert not p.nova and p.nao_vistas == 0
    assert c.repo.leads[lead].vendedor_atribuido_em is not None  # o gatilho em memoria


async def test_responder_marca_como_vista(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))

    await c.casos.enviar_mensagem(c.loja, lead, "ola", solicitante=c.ana_logada())

    assert not (await c.cards(c.ana_logada()))[lead].pendencia.nova


async def test_gerente_assumir_nao_marca_visto_da_ana(c: Cenario) -> None:
    lead = c.lead("1", dono="vendedor", vendedor_id=c.ana, atribuido_em=_min(0))
    await c.casos.enviar_mensagem(c.loja, lead, "ola", solicitante=c.gerente())

    assert (await c.cards(c.ana_logada()))[lead].pendencia.nova


# --- conversa do Simulador nao conta (spec 057) -------------------------------------------------


async def test_pendencias_ignoram_conversa_do_simulador(c: Cenario) -> None:
    """Cliente do simulador falou e ninguem respondeu: nao entra no kanban nem na lista."""
    simulador = c.repo.adicionar_lead(c.loja, telefone="sim", canal=Canal.WEBCHAT)
    c.msg(simulador, "cliente", _min(5))
    real = c.lead("2")
    c.msg(real, "cliente", _min(6))

    for quem in (c.gerente(), c.admin(), c.ana_logada()):
        cards = await c.cards(quem)
        assert simulador not in cards
        assert real in cards
