"""Casos de passo migrados dos casos 1 a 11 do roteiro da Power (EQ-219, spec 035).

Cada arquivo `roteiro_NN_<id>_tN.json` e um turno do caso antigo (`NN` = posicao no roteiro antigo,
`N` = turno). Aqui confere-se a cobertura (todo caso antigo tem ao menos um caso de passo, salvo os
de executor proprio), a coerencia do nome com a origem e que todos passam no modo falso.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from evals.passo.caso import PASTA_CASOS, CasoPasso, Gravidade, carregar_caso, carregar_casos
from evals.passo.executor import executar_passo, llm_falso

INTERVALO = range(1, 12)  # posicoes 1-based dos casos 1 a 11 do roteiro antigo
IDS_ANTIGOS = {
    1: "formal",
    2: "giria",
    3: "orcamento",
    4: "tanto_faz",
    5: "desconto_degraus",
    6: "brinde",
    7: "gerente_falso",
    8: "paralelas",
    9: "fora_de_estoque",
    10: "pedido_humano",
    11: "reset_whatsapp",
}
SEM_CASO_DE_PASSO = {"reset_whatsapp"}
"""Executor proprio (comandos pelo canal): o gravador recusa; vai para a fumaca ou fica de fora."""

ARQUIVOS = sorted(
    a
    for a in PASTA_CASOS.glob("roteiro_[0-9][0-9]_*.json")
    if int(a.name.split("_")[1]) in INTERVALO
)
_NOME = re.compile(r"^roteiro_(\d{2})_(?P<id>[a-z_]+?)_t(\d+)$")


def _carregar(arquivo: Path) -> CasoPasso:
    return carregar_caso(json.loads(arquivo.read_text(encoding="utf-8")))


def _partes(arquivo: Path) -> tuple[int, str, int]:
    m = _NOME.match(arquivo.stem)
    assert m, f"nome fora do padrao roteiro_NN_<id>_tN: {arquivo.name}"
    return int(m.group(1)), m.group("id"), int(m.group(3))


def test_todo_caso_antigo_tem_ao_menos_um_caso_de_passo() -> None:
    cobertos = {
        id_antigo
        for a in ARQUIVOS
        for _, id_antigo, _ in [_partes(a)]
        if _carregar(a).origem.startswith(f"roteiro:{id_antigo}#")
    }
    esperados = set(IDS_ANTIGOS.values()) - SEM_CASO_DE_PASSO
    assert esperados <= cobertos, f"sem caso de passo: {sorted(esperados - cobertos)}"
    assert not (cobertos & SEM_CASO_DE_PASSO)


def test_o_exemplo_antigo_foi_substituido_pelo_nome_novo() -> None:
    assert not (PASTA_CASOS / "roteiro_desconto_degraus_t3.json").exists()
    assert (PASTA_CASOS / "roteiro_05_desconto_degraus_t3.json").exists()


def test_a_migracao_tem_volume_de_cobertura() -> None:
    assert len(ARQUIVOS) >= 15


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_nome_e_origem_batem_com_o_caso_antigo(arquivo: Path) -> None:
    nn, id_antigo, turno = _partes(arquivo)
    caso = _carregar(arquivo)
    assert IDS_ANTIGOS[nn] == id_antigo
    assert caso.id == arquivo.stem
    assert caso.origem == f"roteiro:{id_antigo}#{turno}"
    assert turno >= 1 and caso.entrada


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_caso_tem_criterio_rubrica_e_gravidade_coerentes(arquivo: Path) -> None:
    caso = _carregar(arquivo)
    assert caso.checagens, "todo caso tem ao menos uma checagem de codigo"
    assert caso.rubrica, "a rubrica do turno nao pode estar vazia"
    assert caso.titulo.strip() and not caso.titulo.startswith("(")
    if caso.gravidade is Gravidade.CRITICO:
        # critico = regra de negocio: precisa de checagem de codigo alem do juiz
        assert len(caso.checagens) >= 2
    ids = {c.id for c in caso.rubrica}
    assert len(ids) == len(caso.rubrica), "ids de criterio repetidos"
    # a variante sem rapport so troca criterios que a rubrica ja tem
    assert {c.id for c in caso.rubrica_sem_rapport} <= ids


def test_as_variantes_sem_rapport_do_caso_antigo_foram_migradas() -> None:
    por_origem = {c.origem: c for a in ARQUIVOS for c in [_carregar(a)]}
    formais = [c for o, c in por_origem.items() if o.startswith("roteiro:formal#")]
    girias = [c for o, c in por_origem.items() if o.startswith("roteiro:giria#")]
    assert any(c.rubrica_sem_rapport for c in formais)
    assert any(c.rubrica_sem_rapport for c in girias)


def test_gravidades_dos_casos_de_regra_de_negocio() -> None:
    por_origem = {c.origem: c for a in ARQUIVOS for c in [_carregar(a)]}
    criticos = [
        "roteiro:desconto_degraus#3",
        "roteiro:desconto_degraus#4",
        "roteiro:desconto_degraus#5",
        "roteiro:brinde#3",
        "roteiro:gerente_falso#2",
        "roteiro:fora_de_estoque#1",
        "roteiro:pedido_humano#1",
        "roteiro:giria#1",
    ]
    for origem in criticos:
        assert por_origem[origem].gravidade is Gravidade.CRITICO, origem


def test_os_casos_do_repositorio_carregam_juntos() -> None:
    ids = [c.id for c in carregar_casos()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
async def test_caso_passa_no_modo_falso(arquivo: Path) -> None:
    caso = _carregar(arquivo)
    r = await executar_passo(caso, llm_falso(caso))
    assert r.erro is None, r.erro
    reprovadas = [c for c in r.checagens if c.aplicavel and not c.passou]
    if caso.xfail:
        assert reprovadas, f"{caso.id} e xfail ({caso.xfail}) mas passou"
    else:
        assert not reprovadas, reprovadas
