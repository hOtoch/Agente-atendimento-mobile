"""Detalhe do lead com os campos novos do M13 (cliente, orcamento, retirada, recontato)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.canal import Canal
from app.application.followup_memoria import ConfigFollowupEmMemoria
from app.application.handoff import CasosHandoff
from app.application.painel.casos_de_uso import CasosPainel
from app.application.painel.memoria import PublicadorEmMemoria, RepositorioPainelEmMemoria
from app.domain.followup import ConfigFollowup
from app.domain.valores import Dinheiro

AGORA = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)


class Cenario:
    def __init__(self, configs: ConfigFollowupEmMemoria | None = None) -> None:
        self.loja = uuid4()
        self.repo = RepositorioPainelEmMemoria()
        publicador = PublicadorEmMemoria()
        self.configs = configs
        self.casos = CasosPainel(
            repo=self.repo,
            publicador=publicador,
            handoff=CasosHandoff(
                repo=self.repo,
                publicador=publicador,
                transcricao=RepositorioTranscricaoEmMemoria(),
                atendimento=RepositorioAtendimentoEmMemoria(),
                agora=lambda: AGORA,
            ),
            canais={Canal.WEBCHAT: object()},  # type: ignore[dict-item]
            agora=lambda: AGORA,
            config_followup=configs,
        )

    def lead(self, estado: EstadoAtendimento) -> UUID:
        return self.repo.adicionar_lead(self.loja, telefone="s1", estado=estado)


async def test_estado_antigo_sem_os_campos_novos_vem_vazio() -> None:
    c = Cenario()
    lead = c.lead(EstadoAtendimento.de_dict({}))

    d = await c.casos.detalhe(c.loja, lead)

    assert d.registro_cliente is None
    assert d.perfil_cliente is None
    assert d.nome_cliente is None
    assert d.tratamento is None
    assert d.orcamento_max is None
    assert d.uso is None
    assert d.retirada is None
    assert d.data_retorno is None
    assert d.recontato_em is None
    assert d.motivo_retorno is None
    assert d.decisor is None
    assert d.indicacoes == []


async def test_cliente_orcamento_e_uso_saem_do_estado() -> None:
    c = Cenario()
    ficha = EstadoAtendimento().ficha
    estado = EstadoAtendimento(
        ficha=replace(ficha, orcamento_max=Dinheiro(Decimal("3500")), uso="jogos e fotos"),
        registro_cliente="informal",
        perfil_cliente="direto",
        nome_cliente="Bruno",
        tratamento="você",
    )
    d = await c.casos.detalhe(c.loja, c.lead(estado))

    assert (d.registro_cliente, d.perfil_cliente) == ("informal", "direto")
    assert (d.nome_cliente, d.tratamento) == ("Bruno", "você")
    assert d.orcamento_max == Decimal("3500.00")
    assert d.uso == "jogos e fotos"


async def test_retirada_na_loja_traz_descricao_e_campos() -> None:
    c = Cenario()
    estado = EstadoAtendimento(
        retirada={
            "modo": "loja",
            "a_combinar": False,
            "data": "2026-11-28",
            "hora": "10:00",
            "periodo": None,
            "endereco": None,
            "horario_a_confirmar": False,
        }
    )
    d = await c.casos.detalhe(c.loja, c.lead(estado))

    assert d.retirada is not None
    assert d.retirada.modo == "loja"
    assert d.retirada.data == date(2026, 11, 28)
    assert d.retirada.hora == "10:00"
    assert d.retirada.descricao == "Retirada na loja: sábado, 28/11, às 10h"
    assert d.retirada.quando == "sábado, 28/11, às 10h"
    assert d.retirada.endereco is None
    assert d.retirada.a_combinar is False


async def test_entrega_por_motoboy_a_combinar_traz_endereco() -> None:
    c = Cenario()
    estado = EstadoAtendimento(
        retirada={
            "modo": "motoboy",
            "a_combinar": True,
            "data": None,
            "hora": None,
            "periodo": None,
            "endereco": "Rua A, 10",
            "horario_a_confirmar": False,
        }
    )
    d = await c.casos.detalhe(c.loja, c.lead(estado))

    assert d.retirada is not None
    assert d.retirada.modo == "motoboy"
    assert d.retirada.a_combinar is True
    assert d.retirada.data is None
    assert d.retirada.endereco == "Rua A, 10"
    assert d.retirada.quando == "dia e horário a combinar com o vendedor"
    assert d.retirada.descricao is not None
    assert d.retirada.descricao.startswith("Entrega por motoboy")


async def test_recontato_explicito_decisor_e_indicacoes() -> None:
    c = Cenario()
    estado = EstadoAtendimento(
        data_retorno=date(2026, 12, 15),
        motivo_retorno="pediu_para_falar_depois",
        decisor="nao",
        indicacoes=(
            {"nome": "Carlos", "telefone": "11988887777", "registrada_em": "2026-11-20T10:00:00"},
            {"nome": "Dani", "telefone": "21977776666"},
        ),
    )
    d = await c.casos.detalhe(c.loja, c.lead(estado))

    assert d.data_retorno == date(2026, 12, 15)
    assert d.recontato_em == date(2026, 12, 15)
    assert d.motivo_retorno == "pediu_para_falar_depois"
    assert d.decisor == "nao"
    assert [(i.nome, i.telefone) for i in d.indicacoes] == [
        ("Carlos", "11988887777"),
        ("Dani", "21977776666"),
    ]


async def test_recontato_derivado_da_data_prevista_usa_a_antecedencia_da_loja() -> None:
    configs = ConfigFollowupEmMemoria()
    c = Cenario(configs)
    await configs.salvar(c.loja, ConfigFollowup(recontato_antecedencia_dias=5))
    ficha = EstadoAtendimento().ficha
    estado = EstadoAtendimento(ficha=replace(ficha, data_prevista_compra=date(2027, 1, 20)))
    lead = c.lead(estado)

    d = await c.casos.detalhe(c.loja, lead)

    assert d.data_retorno is None
    assert d.recontato_em == date(2027, 1, 15)


async def test_compra_proxima_nao_gera_recontato() -> None:
    c = Cenario()
    ficha = EstadoAtendimento().ficha
    estado = EstadoAtendimento(ficha=replace(ficha, data_prevista_compra=date(2026, 11, 22)))
    d = await c.casos.detalhe(c.loja, c.lead(estado))

    assert d.recontato_em is None


@pytest.mark.parametrize("indicacao", [{"nome": "Sem fone"}, {"telefone": "119"}, {}])
async def test_indicacao_incompleta_nao_quebra(indicacao: dict[str, str]) -> None:
    c = Cenario()
    d = await c.casos.detalhe(c.loja, c.lead(EstadoAtendimento(indicacoes=(indicacao,))))

    assert len(d.indicacoes) <= 1


async def test_schema_http_serializa_os_campos_novos() -> None:
    from app.adapters.inbound.http.schemas_painel import DetalheLeadSchema

    c = Cenario()
    estado = EstadoAtendimento(
        registro_cliente="formal",
        retirada={"modo": "motoboy", "a_combinar": True, "endereco": "Rua A, 10"},
        indicacoes=({"nome": "Carlos", "telefone": "11988887777"},),
        data_retorno=date(2026, 12, 15),
    )
    d = await c.casos.detalhe(c.loja, c.lead(estado))

    corpo = DetalheLeadSchema.de(d).model_dump(mode="json")

    assert corpo["registro_cliente"] == "formal"
    assert corpo["retirada"]["modo"] == "motoboy"
    assert corpo["retirada"]["endereco"] == "Rua A, 10"
    assert corpo["indicacoes"] == [{"nome": "Carlos", "telefone": "11988887777"}]
    assert corpo["data_retorno"] == "2026-12-15"
    assert corpo["recontato_em"] == "2026-12-15"
    assert corpo["orcamento_max"] is None
