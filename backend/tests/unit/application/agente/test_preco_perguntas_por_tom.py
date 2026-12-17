"""As perguntas prontas de `consultar_preco` no tom da loja e a pergunta do uso (spec 050, EQ-357).

Com perfil de atendimento da loja (`fonte_estilo = loja`), o bloqueio da capacidade, da condicao e
da data e as perguntas do fim do preco (cor, troca, pagamento) saem na versao do tom da loja, com
emoji so na politica `livre`. Sem perfil, o texto de sempre. No ritmo consultivo, a primeira
pergunta e a do uso, uma vez so.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from app.application.agente.estado import EstadoAtendimento
from app.domain.estoque import Condicao
from app.domain.perfil_atendimento import Ritmo
from app.domain.valores import Capacidade, ModeloAparelho

from .apoio_ferramentas import Ambiente, criar_ambiente, item

ITENS = [
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
    item("IP15-256-PRETO", "iPhone 15", 256, "Preto", 4899),
    item("IP15-128-SEMI", "iPhone 15", 128, "Preto", 3500, condicao=Condicao.SEMINOVO, bateria=90),
]
DATA = date(2026, 12, 16)


def _estado(
    *,
    capacidade: int | None = None,
    condicao: Condicao | None = None,
    data: bool = True,
    **campos: object,
) -> EstadoAtendimento:
    ficha = EstadoAtendimento().ficha
    if data:
        ficha = ficha.com(data_prevista_compra=DATA)
    ficha = ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 15"),
        capacidade=None if capacidade is None else Capacidade(capacidade),
        condicao=condicao,
    )
    # o nome conhecido: a trava do nome (spec 048) nao e o que estes testes medem
    campos.setdefault("nome_cliente", "Ana")
    return EstadoAtendimento(ficha=ficha, **campos)  # type: ignore[arg-type]


def _loja(tom: str, emoji: str) -> dict[str, object]:
    return {"fonte_estilo": "loja", "tom_resposta": tom, "emoji_resposta": emoji}


async def _amb(ritmo: Ritmo | None = None) -> Ambiente:
    amb = await criar_ambiente(ITENS)
    return replace(amb, ctx=replace(amb.ctx, ritmo=ritmo))


async def test_bloqueio_da_capacidade_no_tom_da_loja() -> None:
    """Descontraido + 'bastante emoji': a versao descontraida, com o emoji no fim."""
    amb = await _amb()
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15"}, _estado(**_loja("informal", "livre"))
    )
    assert r.conteudo["status"] == "bloqueado"
    assert r.conteudo["proxima_pergunta"] == (
        "Pra eu te passar o valor certinho, me fala: qual capacidade você quer? 📱"
    )


async def test_bloqueio_formal_nunca_sem_emoji() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15"}, _estado(**_loja("formal", "nunca"))
    )
    assert r.conteudo["proxima_pergunta"] == (
        "Para lhe passar o valor correto, qual capacidade de armazenamento prefere?"
    )


async def test_bloqueio_da_condicao_e_da_data_no_tom_da_loja() -> None:
    amb = await _amb()
    loja = _loja("informal", "livre")
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15", "capacidade": "128GB"}, _estado(**loja)
    )
    assert r.conteudo["proxima_pergunta"] == (
        "Pra eu te passar o valor certinho, me fala: vai de novo ou seminovo? ✨"
    )
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"},
        _estado(data=False, **loja),
    )
    assert r.conteudo["proxima_pergunta"] == (
        "Pra eu te passar o valor certinho, me fala: quando você tá pensando em comprar? 📅"
    )


async def test_sem_perfil_o_texto_de_hoje() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, _estado())
    assert r.conteudo["proxima_pergunta"] == (
        "Para te passar o valor certinho, qual capacidade de armazenamento você prefere?"
    )
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15"}, _estado(registro_cliente="giria")
    )
    assert r.conteudo["proxima_pergunta"].startswith("Pra te passar o valor certinho,")


async def test_pergunta_do_fim_do_preco_no_tom_da_loja() -> None:
    """Preco com a troca ainda nao perguntada: a pergunta da troca no tom da loja, com emoji."""
    amb = await _amb()
    pedido = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    r = await amb.rodar(
        "consultar_preco",
        pedido,
        _estado(capacidade=128, condicao=Condicao.NOVO, **_loja("informal", "livre")),
    )
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["texto_pronto"].endswith("Tem algum aparelho pra dar na troca? 🔄")

    ficha = _estado().ficha.com(tem_troca=False)
    estado = EstadoAtendimento(
        ficha=ficha.com_interesse(capacidade=Capacidade(128), condicao=Condicao.NOVO),
        nome_cliente="Ana",
        **_loja("formal", "nunca"),  # type: ignore[arg-type]
    )
    r = await amb.rodar("consultar_preco", pedido, estado)
    assert r.conteudo["texto_pronto"].endswith(
        "Prefere pagar à vista ou deseja que eu faça uma simulação?"
    )


async def test_consultivo_pergunta_o_uso_uma_vez() -> None:
    """Consultivo com uso nao dito: o bloqueio e a pergunta do uso, uma vez; depois a capacidade."""
    amb = await _amb(Ritmo.CONSULTIVO)
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15"}, _estado(**_loja("informal", "livre"))
    )
    c = r.conteudo
    assert c["status"] == "bloqueado"
    assert c["faltam"] == ["uso"]
    assert c["proxima_pergunta"] == (
        "Pra eu te indicar o ideal: vai usar mais pra quê, fotos, jogos, trabalho? 🤔"
    )
    assert r.estado.uso_perguntado is True

    r2 = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, r.estado)
    assert r2.conteudo["faltam"] == ["capacidade"]


async def test_consultivo_com_uso_na_ficha_nao_pergunta() -> None:
    amb = await _amb(Ritmo.CONSULTIVO)
    estado = _estado()
    estado = replace(estado, ficha=estado.ficha.com(uso="fotos"))
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, estado)
    assert r.conteudo["faltam"] == ["capacidade"]


async def test_direto_nao_pergunta_o_uso() -> None:
    amb = await _amb(Ritmo.DIRETO)
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, _estado())
    assert r.conteudo["faltam"] == ["capacidade"]
