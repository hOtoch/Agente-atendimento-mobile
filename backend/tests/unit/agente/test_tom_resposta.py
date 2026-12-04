"""O tom efetivo da resposta (`tom_resposta`) governa os textos montados pelo codigo (#196).

Elogio da aprovacao, frase de apresentacao e frase do preco seguem o tom da resposta, e nao o jeito
do cliente, quando a loja nao espelha. Estado antigo (sem `tom_resposta`) cai no registro do
cliente, como antes.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.ferramentas import preco as ferramenta_preco
from app.application.agente.turno import ContextoTurno, apresentacao, aprovacao
from app.application.config.modelos import PerfilLoja
from app.domain.elogio import elogio_do_item

_PERFIL = PerfilLoja("Loja Demo", "", "Rua A, 1", {}, "", nome_atendente="Ana")


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=_PERFIL,
        textos=("oi",),
        hoje=date(2026, 12, 4),
        agora=datetime(2026, 12, 4, 12, 0, tzinfo=UTC),
    )


def test_estado_antigo_sem_tom_resposta_le_none_e_cai_no_registro_do_cliente() -> None:
    estado = EstadoAtendimento.de_dict({"registro_cliente": "giria"})
    assert estado.tom_resposta is None
    assert tom_da_resposta(estado) == "giria"
    assert tom_da_resposta(EstadoAtendimento()) is None


def test_tom_resposta_vence_o_registro_do_cliente_e_vai_e_volta_no_dict() -> None:
    estado = EstadoAtendimento(registro_cliente="giria", tom_resposta="formal")
    assert tom_da_resposta(estado) == "formal"
    assert EstadoAtendimento.de_dict(estado.para_dict()).tom_resposta == "formal"


_ITEM: dict[str, Any] = {
    "sku": "x",
    "capacidade": "128GB",
    "condicao": "novo",
    "bateria_pct": None,
    "cor": "preto",
}


def _elogio(leve: bool) -> str:
    return elogio_do_item(
        capacidade_gb=128, condicao="novo", bateria_pct=None, cor="preto", leve=leve
    )


async def test_aprovacao_leve_segue_o_tom_da_resposta() -> None:
    resultados = [{"nome": "confirmar_item", "saida": {"item": _ITEM}}]
    leve = EstadoAtendimento(registro_cliente="formal", tom_resposta="giria")
    formal = EstadoAtendimento(registro_cliente="giria", tom_resposta="formal")
    saida_leve = await aprovacao.processar(_ctx(), leve, "Qual a cor?", resultados)
    saida_formal = await aprovacao.processar(_ctx(), formal, "Qual a cor?", resultados)
    assert saida_leve.texto.startswith(_elogio(True))
    assert saida_formal.texto.startswith(_elogio(False))


async def test_apresentacao_leve_segue_o_tom_da_resposta() -> None:
    def estado(registro: str, tom: str | None) -> EstadoAtendimento:
        return EstadoAtendimento(mensagens_cliente=1, registro_cliente=registro, tom_resposta=tom)

    texto = "Oi, tudo bem? Qual aparelho você procura?"
    leve = await apresentacao.processar(_ctx(), estado("formal", "giria"), texto, [])
    formal = await apresentacao.processar(_ctx(), estado("giria", "formal"), texto, [])
    sem_tom = await apresentacao.processar(_ctx(), estado("giria", None), texto, [])
    assert "Aqui é Ana da Loja Demo!" in leve.texto
    assert "Aqui é Ana, da equipe da Loja Demo." in formal.texto
    assert "Aqui é Ana da Loja Demo!" in sem_tom.texto  # estado antigo: segue o registro


def test_frase_do_preco_leve_segue_o_tom_da_resposta() -> None:
    assert ferramenta_preco._leve(
        EstadoAtendimento(registro_cliente="formal", tom_resposta="informal")
    )
    assert not ferramenta_preco._leve(
        replace(EstadoAtendimento(registro_cliente="giria"), tom_resposta="neutro")
    )
    assert ferramenta_preco._leve(EstadoAtendimento(registro_cliente="giria"))
