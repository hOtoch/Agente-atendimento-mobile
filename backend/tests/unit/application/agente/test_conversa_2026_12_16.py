"""Regressao da conversa real de 2026-12-16 (WhatsApp, loja demo; spec 050, EQ-356), anonimizada.

O cliente perguntou "o seminovo tem quanto de % de bateria?" quando a IA ainda esperava a escolha
entre novo e seminovo. A LLM chamou `consultar_estoque` com `condicao: seminovo` e `ver_bateria`, e
o codigo gravou o seminovo na ficha como se ele o tivesse escolhido. A bateria saiu anonima
(`baterias_seminovos`, "deste seminovo"): a IA negou o dado e, na mensagem seguinte, deu 90% do
White Titanium.

Estoque do caso: iPhone 16 Pro Max 256GB em 4 cores; as 3 primeiras com seminovo e bateria, a
Desert Titanium com seminovo sem o dado. As ferramentas sao as reais.
"""

from __future__ import annotations

import json
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao
from app.domain.pergunta_pendente import PERGUNTA_CONDICAO

from .apoio_ferramentas import Ambiente, criar_ambiente, item, na_rodada

S = Condicao.SEMINOVO
MODELO = "iPhone 16 Pro Max"
ITENS = [
    item("N-WHITE", MODELO, 256, "White Titanium", 9000, qtd=3),
    item("S-WHITE", MODELO, 256, "White Titanium", 7600, qtd=1, condicao=S, bateria=90),
    item("N-NATURAL", MODELO, 256, "Natural Titanium", 9000, qtd=2),
    item("S-NATURAL", MODELO, 256, "Natural Titanium", 7500, qtd=1, condicao=S, bateria=87),
    item("N-BLACK", MODELO, 256, "Black Titanium", 9000, qtd=2),
    item("S-BLACK", MODELO, 256, "Black Titanium", 7700, qtd=1, condicao=S, bateria=100),
    item("N-DESERT", MODELO, 256, "Desert Titanium", 9000, qtd=1),
    item("S-DESERT", MODELO, 256, "Desert Titanium", 7400, qtd=1, condicao=S),
]
BASE = {"modelo": MODELO, "capacidade": "256GB"}
PERGUNTA = "o seminovo tem quanto de % de bateria?"


async def _no_turno_da_pergunta(
    fala: str, entrada: dict[str, Any]
) -> tuple[ResultadoFerramenta, Ambiente]:
    amb = na_rodada(await criar_ambiente(ITENS), "rodada-1", fala)
    estado, _ = await amb.seq(
        EstadoAtendimento(), ("registrar_interesse", {**BASE, "cor": None, "condicao": None})
    )
    return await amb.rodar("consultar_estoque", entrada, estado), amb


async def test_pergunta_da_bateria_nao_escolhe_o_seminovo() -> None:
    """A LLM passou `condicao: seminovo` com `ver_bateria`: a condicao filtra, mas nao e gravada."""
    r, _ = await _no_turno_da_pergunta(
        PERGUNTA, {**BASE, "condicao": "seminovo", "ver_bateria": True}
    )
    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.condicao is None
    assert r.conteudo["etapa"] == "cores"  # a consulta continua so com os seminovos


async def test_escolher_o_seminovo_grava_a_condicao() -> None:
    r, _ = await _no_turno_da_pergunta(
        "quero o seminovo", {**BASE, "condicao": "seminovo", "ver_bateria": True}
    )
    assert r.estado.ficha.interesse.condicao is Condicao.SEMINOVO


async def test_sem_ver_bateria_a_condicao_grava_como_antes() -> None:
    r, _ = await _no_turno_da_pergunta("sim", {**BASE, "condicao": "seminovo"})
    assert r.estado.ficha.interesse.condicao is Condicao.SEMINOVO


async def test_bateria_por_cor_na_etapa_da_condicao() -> None:
    """Sem `condicao` (o prompt manda omitir com `ver_bateria`): as 4 cores, cada uma com a sua
    bateria, e a pergunta da condicao repetida no fim."""
    r, _ = await _no_turno_da_pergunta(PERGUNTA, {**BASE, "ver_bateria": True})
    assert r.conteudo["etapa"] == "condicoes"
    assert r.conteudo["baterias_por_cor"] == [
        {"cor": "White Titanium", "baterias": [90]},
        {"cor": "Natural Titanium", "baterias": [87]},
        {"cor": "Black Titanium", "baterias": [100]},
        {"cor": "Desert Titanium", "baterias": []},
    ]
    assert "baterias_seminovos" not in r.conteudo
    linhas = r.conteudo["texto_pronto"].splitlines()
    assert "• White Titanium: bateria 90%" in linhas
    assert "• Natural Titanium: bateria 87%" in linhas
    assert "• Black Titanium: bateria 100%" in linhas
    assert "• Desert Titanium: bateria confirmada na loja" in linhas
    assert linhas[-1] == PERGUNTA_CONDICAO
    assert r.estado.ficha.interesse.condicao is None


async def test_bateria_por_cor_na_etapa_das_cores() -> None:
    r, _ = await _no_turno_da_pergunta(
        PERGUNTA, {**BASE, "condicao": "seminovo", "ver_bateria": True}
    )
    linhas = r.conteudo["texto_pronto"].splitlines()
    assert "• White Titanium: bateria 90%" in linhas
    assert "• Desert Titanium: bateria confirmada na loja" in linhas
    assert linhas[-1] == "Qual cor você prefere?"


async def test_sem_aviso_de_bateria_quando_a_cor_tem_o_dado() -> None:
    """A IA negou a bateria de uma cor que a tinha: com o dado em alguma cor nao sai a instrucao
    de "o vendedor confirma", e so a cor sem o dado diz "confirmada na loja"."""
    r, _ = await _no_turno_da_pergunta(PERGUNTA, {**BASE, "ver_bateria": True})
    assert "instrucao_bateria" not in r.conteudo
    texto = r.conteudo["texto_pronto"]
    assert texto.count("confirmada na loja") == 1
    assert "White Titanium: bateria confirmada" not in texto
    assert r.estado.bateria_avisada == ()


async def test_nenhuma_cor_com_o_dado_manda_avisar_no_plural() -> None:
    sem_dado = [i for i in ITENS if i.condicao is not S] + [
        item(f"S-{n}", MODELO, 256, c, 7500, qtd=1, condicao=S)
        for n, c in enumerate(["White Titanium", "Black Titanium"])
    ]
    amb = na_rodada(await criar_ambiente(sem_dado), "rodada-1", PERGUNTA)
    r = await amb.rodar("consultar_estoque", {**BASE, "ver_bateria": True}, EstadoAtendimento())
    assert "seminovos" in r.conteudo["instrucao_bateria"]
    assert "deste seminovo" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert len(r.estado.bateria_avisada) == 2
