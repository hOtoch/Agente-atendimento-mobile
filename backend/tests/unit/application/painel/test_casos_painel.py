"""Casos do painel por papel (spec 046): recorte, 404, assumir pelo login e vendedor do gerente."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.auth.modelos import Solicitante
from app.application.canal import Canal, MensagemSaida
from app.application.handoff import CasosHandoff, ConflitoDono, LeadNaoEncontrado
from app.application.painel.casos_de_uso import CasosPainel
from app.application.painel.memoria import PublicadorEmMemoria, RepositorioPainelEmMemoria
from app.domain.acesso import Papel
from app.domain.kanban import Etapa

AGORA = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)


class CanalFalso:
    async def enviar(self, msg: MensagemSaida) -> None:
        return None


class Cenario:
    def __init__(self) -> None:
        self.loja = uuid4()
        self.carla = uuid4()
        self.bia = uuid4()
        self.repo = RepositorioPainelEmMemoria()
        self.repo.adicionar_vendedor(self.loja, self.carla, "Carla")
        self.repo.adicionar_vendedor(self.loja, self.bia, "Bia")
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
            canais={Canal.WEBCHAT: CanalFalso()},
            agora=lambda: AGORA,
        )
        # tres conversas: da Carla, da Bia e da IA sem vendedor; mais uma aguardando vendedor
        self.da_carla = self.repo.adicionar_lead(
            self.loja, telefone="1", canal=Canal.WHATSAPP, dono="vendedor", vendedor_id=self.carla
        )
        self.da_bia = self.repo.adicionar_lead(
            self.loja, telefone="2", canal=Canal.WHATSAPP, dono="vendedor", vendedor_id=self.bia
        )
        self.da_ia = self.repo.adicionar_lead(self.loja, telefone="3", canal=Canal.WHATSAPP)
        self.aguardando = self.repo.adicionar_lead(
            self.loja, telefone="4", canal=Canal.WHATSAPP, dono="vendedor"
        )

    def vendedor(self, vendedor_id: UUID | None) -> Solicitante:
        return Solicitante(
            papel=Papel.VENDEDOR,
            usuario_id=uuid4(),
            vendedor_id=vendedor_id,
            nome=None,
            admin=False,
        )

    def gerente(self, usuario_id: UUID | None = None) -> Solicitante:
        return Solicitante(
            papel=Papel.GERENTE,
            usuario_id=usuario_id or uuid4(),
            vendedor_id=None,
            nome=None,
            admin=False,
        )

    def admin(self) -> Solicitante:
        return Solicitante(
            papel=Papel.GERENTE, usuario_id=uuid4(), vendedor_id=None, nome=None, admin=True
        )


@pytest.fixture
def c() -> Cenario:
    return Cenario()


async def _ids_do_kanban(c: Cenario, solicitante: Solicitante) -> set[UUID]:
    colunas = await c.casos.kanban(c.loja, solicitante=solicitante)
    return {card.id for col in colunas for card in col.leads}


# --- recorte e 404 ----------------------------------------------------------------------------


async def test_kanban_do_vendedor_so_tem_as_dele_as_da_ia_e_as_aguardando(c: Cenario) -> None:
    ids = await _ids_do_kanban(c, c.vendedor(c.carla))
    assert ids == {c.da_carla, c.da_ia, c.aguardando}


async def test_gerente_e_admin_veem_tudo(c: Cenario) -> None:
    todos = {c.da_carla, c.da_bia, c.da_ia, c.aguardando}
    assert await _ids_do_kanban(c, c.gerente()) == todos
    assert await _ids_do_kanban(c, c.admin()) == todos


async def test_sem_solicitante_e_chamada_interna_e_ve_tudo(c: Cenario) -> None:
    colunas = await c.casos.kanban(c.loja)
    assert sum(len(col.leads) for col in colunas) == 4


async def test_detalhe_de_conversa_alheia_e_404_e_o_gerente_abre(c: Cenario) -> None:
    carla = c.vendedor(c.carla)
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.detalhe(c.loja, c.da_bia, solicitante=carla)
    assert (await c.casos.detalhe(c.loja, c.da_carla, solicitante=carla)).card.id == c.da_carla
    assert (await c.casos.detalhe(c.loja, c.da_bia, solicitante=c.gerente())).card.id == c.da_bia


async def test_exigir_visivel_levanta_404_para_alheia(c: Cenario) -> None:
    carla = c.vendedor(c.carla)
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.exigir_visivel(c.loja, c.da_bia, carla)
    await c.casos.exigir_visivel(c.loja, c.da_ia, carla)


async def test_mover_etapa_devolver_e_mensagem_de_alheia_sao_404(c: Cenario) -> None:
    carla = c.vendedor(c.carla)
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.mover_etapa(c.loja, c.da_bia, Etapa.COM_O_VENDEDOR, solicitante=carla)
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.devolver(c.loja, c.da_bia, solicitante=carla)
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.enviar_mensagem(c.loja, c.da_bia, "oi", solicitante=carla)
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.resetar(c.loja, c.da_bia, solicitante=carla)
    assert c.repo.leads[c.da_bia].dono == "vendedor"  # nada mudou


async def test_vendedor_mexe_na_conversa_que_ve(c: Cenario) -> None:
    carla = c.vendedor(c.carla)
    card = await c.casos.mover_etapa(c.loja, c.da_carla, Etapa.COM_O_VENDEDOR, solicitante=carla)
    assert card.etapa is Etapa.COM_O_VENDEDOR
    envio = await c.casos.enviar_mensagem(c.loja, c.da_carla, "oi", solicitante=carla)
    assert envio.mensagem.texto == "oi"
    assert (await c.casos.devolver(c.loja, c.da_carla, solicitante=carla)).dono == "ia"


# --- assumir ----------------------------------------------------------------------------------


async def test_vendedor_assume_como_ele_mesmo_e_ignora_o_vendedor_do_corpo(c: Cenario) -> None:
    carla = c.vendedor(c.carla)
    card = await c.casos.assumir(c.loja, c.da_ia, c.bia, solicitante=carla)  # corpo manda a Bia
    assert card.dono == f"vendedor:{c.carla}"
    assert card.vendedor_id == c.carla


async def test_vendedor_assume_a_aguardando(c: Cenario) -> None:
    card = await c.casos.assumir(c.loja, c.aguardando, None, solicitante=c.vendedor(c.carla))
    assert card.vendedor_id == c.carla


async def test_vendedor_nao_assume_conversa_de_outro_vendedor(c: Cenario) -> None:
    with pytest.raises(LeadNaoEncontrado):
        await c.casos.assumir(c.loja, c.da_bia, None, solicitante=c.vendedor(c.carla))


async def test_gerente_assume_conversa_de_vendedor_ocupada_da_conflito(c: Cenario) -> None:
    gerente = c.gerente()
    c.repo.adicionar_login(c.loja, gerente.usuario_id, nome="Carlos")
    with pytest.raises(ConflitoDono):
        await c.casos.assumir(c.loja, c.da_bia, None, solicitante=gerente)


async def test_gerente_sem_vendedor_ganha_vendedor_com_zero_por_cento(c: Cenario) -> None:
    gerente = c.gerente()
    c.repo.adicionar_login(c.loja, gerente.usuario_id, nome="Carlos")

    card = await c.casos.assumir(c.loja, c.da_ia, None, solicitante=gerente)

    criado = c.repo.vendedor_ligado_ao_login(gerente.usuario_id)
    assert criado is not None
    assert c.repo.peso_do_vendedor(criado) == 0
    assert c.repo.nome_do_vendedor(criado) == "Carlos"
    assert card.vendedor_id == criado
    assert card.vendedor_nome == "Carlos"
    assert card.dono == f"vendedor:{criado}"


async def test_gerente_sem_nome_vira_vendedor_chamado_gerente(c: Cenario) -> None:
    gerente = c.gerente()
    c.repo.adicionar_login(c.loja, gerente.usuario_id, nome=None)
    card = await c.casos.assumir(c.loja, c.da_ia, None, solicitante=gerente)
    assert card.vendedor_nome == "Gerente"


async def test_gerente_com_vinculo_assume_por_ele_sem_criar_outro(c: Cenario) -> None:
    gerente = c.gerente()
    c.repo.adicionar_login(c.loja, gerente.usuario_id, nome="Carlos", vendedor_id=c.bia)
    card = await c.casos.assumir(c.loja, c.da_ia, None, solicitante=gerente)
    assert card.vendedor_id == c.bia
    assert c.repo.vendedores_criados == []


async def test_gerente_assume_duas_vezes_usa_sempre_o_mesmo_vendedor(c: Cenario) -> None:
    gerente = c.gerente()
    c.repo.adicionar_login(c.loja, gerente.usuario_id, nome="Carlos")
    um = await c.casos.assumir(c.loja, c.da_ia, None, solicitante=gerente)
    dois = await c.casos.assumir(c.loja, c.aguardando, None, solicitante=gerente)
    assert um.vendedor_id == dois.vendedor_id
    assert len(c.repo.vendedores_criados) == 1


async def test_sessao_do_gerente_com_vendedor_velho_nao_vale_le_o_vinculo_do_banco(
    c: Cenario,
) -> None:
    """A sessao guarda `vendedor_id` nulo; o vinculo criado depois vale na proxima chamada."""
    gerente = c.gerente()  # vendedor_id None na sessao
    c.repo.adicionar_login(c.loja, gerente.usuario_id, nome="Carlos", vendedor_id=c.carla)
    card = await c.casos.assumir(c.loja, c.da_ia, None, solicitante=gerente)
    assert card.vendedor_id == c.carla


async def test_chamada_interna_sem_vendedor_exige_o_vendedor(c: Cenario) -> None:
    from app.application.config.modelos import ErrosDeValidacao

    with pytest.raises(ErrosDeValidacao):
        await c.casos.assumir(c.loja, c.da_ia, None)
    card = await c.casos.assumir(c.loja, c.da_ia, c.bia)
    assert card.vendedor_id == c.bia


# --- conversa do Simulador fora do painel (spec 057) -------------------------------------------


def _lead_do_simulador(c: Cenario) -> UUID:
    return c.repo.adicionar_lead(c.loja, telefone="sim-1", canal=Canal.WEBCHAT)


async def test_kanban_ignora_conversa_do_simulador(c: Cenario) -> None:
    simulador = _lead_do_simulador(c)
    for quem in (c.gerente(), c.admin(), c.vendedor(c.carla), None):
        colunas = await c.casos.kanban(c.loja, solicitante=quem)
        assert simulador not in {card.id for col in colunas for card in col.leads}


async def test_lista_ignora_conversa_do_simulador(c: Cenario) -> None:
    simulador = _lead_do_simulador(c)
    visiveis = await c.casos._visiveis(c.loja, c.gerente())
    ids = {lead.id for lead in visiveis}
    assert simulador not in ids
    assert {c.da_carla, c.da_bia, c.da_ia, c.aguardando} <= ids


async def test_detalhe_do_simulador_continua(c: Cenario) -> None:
    simulador = _lead_do_simulador(c)
    detalhe = await c.casos.detalhe(c.loja, simulador, solicitante=c.gerente())
    assert detalhe.card.id == simulador
    assert (await c.casos.detalhe(c.loja, simulador)).card.canal is Canal.WEBCHAT
