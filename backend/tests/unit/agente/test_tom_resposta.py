"""O tom efetivo da resposta (`tom_resposta`) governa os textos montados pelo codigo (#196).

A frase do preco segue o tom da resposta, e nao o jeito do cliente, quando a loja nao espelha
(elogio e apresentacao saíram do codigo na spec 017: sao da IA). Estado antigo (sem `tom_resposta`)
cai no registro do cliente, como antes.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.ferramentas import preco as ferramenta_preco


def test_estado_antigo_sem_tom_resposta_le_none_e_cai_no_registro_do_cliente() -> None:
    estado = EstadoAtendimento.de_dict({"registro_cliente": "giria"})
    assert estado.tom_resposta is None
    assert tom_da_resposta(estado) == "giria"
    assert tom_da_resposta(EstadoAtendimento()) is None


def test_tom_resposta_vence_o_registro_do_cliente_e_vai_e_volta_no_dict() -> None:
    estado = EstadoAtendimento(registro_cliente="giria", tom_resposta="formal")
    assert tom_da_resposta(estado) == "formal"
    assert EstadoAtendimento.de_dict(estado.para_dict()).tom_resposta == "formal"


def test_frase_do_preco_leve_segue_o_tom_da_resposta() -> None:
    assert ferramenta_preco._leve(
        EstadoAtendimento(registro_cliente="formal", tom_resposta="informal")
    )
    assert not ferramenta_preco._leve(
        replace(EstadoAtendimento(registro_cliente="giria"), tom_resposta="neutro")
    )
    assert ferramenta_preco._leve(EstadoAtendimento(registro_cliente="giria"))
