"""`rodar_rodada`: o callback `ao_concluir_item` (a gravacao item a item da tela de curadoria)."""

from __future__ import annotations

from evals.passo.fumaca import cenarios_da_fumaca
from evals.passo.runner import ResultadoItem, rodar_rodada

from ._apoio import caso_basico


async def test_callback_e_chamado_uma_vez_por_item_no_modo_falso() -> None:
    chamados: list[tuple[str, int]] = []

    async def ao_concluir(item: ResultadoItem) -> None:
        # o item chega pronto: todas as tentativas ja rodaram
        chamados.append((item.id, len(item.tentativas)))

    fumaca = cenarios_da_fumaca(modo_falso=True)[:1]
    casos = [caso_basico(id="a"), caso_basico(id="b")]
    rodada = await rodar_rodada(casos, fumaca, repeticoes=2, ao_concluir_item=ao_concluir)

    assert [i.id for i in rodada.itens] == ["a", "b", f"fumaca:{fumaca[0].id}"]
    assert chamados == [("a", 2), ("b", 2), (f"fumaca:{fumaca[0].id}", 2)]


async def test_sem_callback_continua_igual() -> None:
    rodada = await rodar_rodada([caso_basico()], repeticoes=1)
    assert len(rodada.itens) == 1
