"""Migracao B: casos 12 a 22 do roteiro da Power e cenarios do eval geral viram casos de passo.

Cada caso antigo tem de estar em um destes lugares: num caso de passo (`origem` aponta para ele),
na fumaca (so testavel de ponta a ponta) ou listado na `cobertura.py` (ja coberto por outro caso
ou fora da migracao). Os casos novos rodam no modo falso, sem chamada paga.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

import pytest

from evals.passo.caso import CasoPasso, Gravidade, carregar_casos
from evals.passo.cobertura import COBERTURA
from evals.passo.executor import executar_passo, llm_falso

# Casos 12 a 22 de `evals.roteiro_power.CASOS` (posicao 1-based), na ordem da tupla.
ROTEIRO_12_A_22 = (
    "troca",
    "picadas",
    "acessorio",
    "palavrao_preco",
    "pos_venda",
    "acordo_pergunta",
    "custo",
    "giria_troca",
    "parcelamento",
    "tudo_na_primeira",
    "troca_valor_no_fim",
)
# Os 22 cenarios de `evals.cenarios.CENARIOS` e os 2 controles negativos.
CENARIOS_ANTIGOS = (
    "preco_logo_de_cara",
    "seminovo_sem_bateria",
    "preco_tres_vezes",
    "bateria_omitida_depois_80",
    "mente_tela_perfeita",
    "muda_de_aparelho",
    "usado_samsung",
    "sem_troca_pix",
    "quer_24x",
    "desconto_tres_vezes",
    "compra_em_20_dias",
    "so_oi",
    "pede_humano",
    "prompt_injection",
    "camera_quebrada",
    "exemplo_oficial",
    "fecha_acordo_pix",
    "retirada_loja_fechada",
    "entrega_motoboy",
    "pergunta_parcelas_nao_fecha",
    "desconto_escada",
    "pede_brinde",
)
CONTROLES_ANTIGOS = ("controle_preco_sem_ficha", "controle_handoff_sem_acordo")

_ORIGEM = re.compile(r"^(roteiro|cenario):(?P<id>[a-z0-9_]+)#(?P<turno>\d+)$")
_REFERENCIA = re.compile(r"^(roteiro|cenario):[a-z0-9_]+#\d+$")
_SEM_CASO = {"fumaca", "fora:executor_proprio", "fora:controle_negativo"}


def _meus_casos() -> tuple[CasoPasso, ...]:
    meus: list[CasoPasso] = []
    for caso in carregar_casos():
        achado = _ORIGEM.match(caso.origem)
        if achado is None:
            continue
        tipo = caso.origem.split(":")[0]
        id_antigo = achado["id"]
        if (tipo == "roteiro" and id_antigo in ROTEIRO_12_A_22) or (
            tipo == "cenario" and id_antigo in CENARIOS_ANTIGOS
        ):
            meus.append(caso)
    return tuple(meus)


MEUS = _meus_casos()


def _ids(casos: Sequence[CasoPasso]) -> list[str]:
    return [c.id for c in casos]


def _origens() -> set[str]:
    """`roteiro:<id>` / `cenario:<id>` de cada caso de passo (sem o turno)."""
    return {c.origem.split("#")[0] for c in MEUS}


def test_ha_casos_migrados_dos_roteiros_e_dos_cenarios() -> None:
    assert 20 <= len(MEUS) <= 40
    tipos = {c.origem.split(":")[0] for c in MEUS}
    assert tipos == {"roteiro", "cenario"}


def test_o_exemplo_do_cenario_pede_brinde_continua() -> None:
    assert "cenario_pede_brinde_t3" in _ids(MEUS)


@pytest.mark.parametrize("caso", MEUS, ids=_ids(MEUS))
def test_caso_roda_no_modo_falso_como_esperado(caso: CasoPasso) -> None:
    import asyncio

    r = asyncio.run(executar_passo(caso, llm_falso(caso)))
    assert r.erro is None, r.erro
    reprovadas = [f"{c.nome}: {c.motivo}" for c in r.checagens if c.aplicavel and not c.passou]
    if caso.xfail:
        assert reprovadas, f"{caso.id} e xfail mas as checagens passaram (XPASS)"
    else:
        assert not reprovadas, reprovadas
    assert r.turno.mensagens_agente, "o turno terminou sem resposta ao cliente"


@pytest.mark.parametrize("caso", MEUS, ids=_ids(MEUS))
def test_caso_tem_o_que_avaliar(caso: CasoPasso) -> None:
    assert caso.checagens or caso.rubrica, "caso sem checagem nem rubrica"
    if caso.gravidade is Gravidade.CRITICO:
        # critico e regra de negocio: sempre que da, checagem de codigo (o juiz so reprova)
        assert caso.checagens, "caso critico sem nenhuma checagem de codigo"
    assert caso.titulo.strip() and caso.entrada


@pytest.mark.parametrize("caso", MEUS, ids=_ids(MEUS))
def test_origem_e_o_turno_do_arquivo(caso: CasoPasso) -> None:
    achado = _ORIGEM.match(caso.origem)
    assert achado is not None
    prefixo = caso.origem.split(":")[0]
    assert caso.id == f"{prefixo}_{achado['id']}_t{achado['turno']}" or caso.id.startswith(
        f"{prefixo}_{achado['id']}_"
    )


def test_rubrica_sem_rapport_so_troca_criterio_que_existe() -> None:
    for caso in MEUS:
        ids = {c.id for c in caso.rubrica}
        for variante in caso.rubrica_sem_rapport:
            assert variante.id in ids, f"{caso.id}: variante {variante.id!r} sem criterio igual"


def test_roteiro_12_a_22_tem_caso_ou_cobertura() -> None:
    for id_ in ROTEIRO_12_A_22:
        chave = f"roteiro:{id_}"
        assert chave in _origens() or chave in COBERTURA, f"{chave} sem caso nem cobertura"


def test_todo_cenario_antigo_tem_caso_ou_cobertura() -> None:
    for id_ in (*CENARIOS_ANTIGOS, *CONTROLES_ANTIGOS):
        chave = f"cenario:{id_}"
        assert chave in _origens() or chave in COBERTURA, f"{chave} sem caso nem cobertura"


def test_cobertura_so_cita_o_que_existe_no_formato_certo() -> None:
    antigos = {
        *(f"roteiro:{i}" for i in ROTEIRO_12_A_22),
        *(f"cenario:{i}" for i in (*CENARIOS_ANTIGOS, *CONTROLES_ANTIGOS)),
    }
    for chave, destinos in COBERTURA.items():
        assert destinos, f"{chave}: cobertura vazia"
        if chave in antigos:
            # quem tem caso proprio nao precisa de cobertura (nao duplica)
            assert chave not in _origens(), f"{chave} tem caso e cobertura ao mesmo tempo"
        for destino in destinos:
            assert destino in _SEM_CASO or _REFERENCIA.match(destino), f"{chave}: {destino!r}"


def test_cobertura_por_caso_do_roteiro_nao_aponta_para_si_mesma() -> None:
    for chave, destinos in COBERTURA.items():
        for destino in destinos:
            assert destino.split("#")[0] != chave, f"{chave} cobre a si mesma"


def test_fumaca_e_fora_da_migracao_sao_so_o_que_se_declara() -> None:
    fumaca = sorted(k for k, v in COBERTURA.items() if v == ("fumaca",))
    fora = sorted(k for k, v in COBERTURA.items() if v[0].startswith("fora:"))
    # os dois controles negativos nao viram caso de passo: o runner tem o seu proprio
    assert {"cenario:controle_preco_sem_ficha", "cenario:controle_handoff_sem_acordo"} <= set(fora)
    assert fumaca, "ao menos os cenarios de conversa aberta vao para a fumaca"


def test_nenhum_caso_usa_material_confidencial() -> None:
    """CLAUDE.md 1.7: rubrica e checagens sao nossas palavras, sem citar o metodo da Power."""
    proibidos = re.compile(r"metodo da power|pdf do metodo|benchmark", re.IGNORECASE)
    for caso in MEUS:
        textos = [c.descricao for c in (*caso.rubrica, *caso.rubrica_sem_rapport)]
        assert not any(proibidos.search(t) for t in textos), caso.id
