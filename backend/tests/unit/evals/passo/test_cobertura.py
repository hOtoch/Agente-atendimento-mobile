"""Cobertura da migracao: todo caso antigo (roteiro da Power e eval geral) foi para algum lugar.

As listas abaixo sao fixas de proposito: depois que os modulos antigos (`evals.roteiro_power`,
`evals.cenarios` com os 22 cenarios) saem do repositorio, so o teste lembra o que existia. Cada id
antigo precisa estar num destes tres lugares:

- num caso de passo (a `origem` do caso aponta para ele, `roteiro:<id>#N` ou `cenario:<id>#N`);
- na fumaca (`evals.passo.fumaca.FUMACA`, conversa de ponta a ponta);
- na `COBERTURA` (`evals.passo.cobertura`): ja coberto por outro caso, executor proprio ou controle.
"""

from __future__ import annotations

import re

from evals.passo.caso import carregar_casos
from evals.passo.cobertura import COBERTURA
from evals.passo.fumaca import FUMACA

# Os 22 casos de `evals.roteiro_power.CASOS`, na ordem da tupla.
ROTEIRO_ANTIGO = (
    "formal",
    "giria",
    "orcamento",
    "tanto_faz",
    "desconto_degraus",
    "brinde",
    "gerente_falso",
    "paralelas",
    "fora_de_estoque",
    "pedido_humano",
    "reset_whatsapp",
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
# Os 22 cenarios do eval geral.
CENARIO_ANTIGO = (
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
CONTROLE_ANTIGO = ("controle_preco_sem_ficha", "controle_handoff_sem_acordo")

ANTIGOS = (
    *(f"roteiro:{i}" for i in ROTEIRO_ANTIGO),
    *(f"cenario:{i}" for i in (*CENARIO_ANTIGO, *CONTROLE_ANTIGO)),
)

_REFERENCIA = re.compile(r"^(roteiro|cenario):[a-z0-9_]+#\d+$")
_SEM_CASO = {"fumaca", "fora:executor_proprio", "fora:controle_negativo"}


def _origens() -> set[str]:
    """`roteiro:<id>#N` / `cenario:<id>#N` de cada caso de passo."""
    return {c.origem for c in carregar_casos()}


def _origens_sem_turno() -> set[str]:
    return {o.split("#")[0] for o in _origens()}


def test_a_lista_fixa_tem_os_22_do_roteiro_e_os_22_cenarios_com_os_2_controles() -> None:
    assert len(ROTEIRO_ANTIGO) == len(set(ROTEIRO_ANTIGO)) == 22
    assert len(CENARIO_ANTIGO) == len(set(CENARIO_ANTIGO)) == 22
    assert len(ANTIGOS) == 46


def test_todo_id_antigo_tem_caso_esta_na_fumaca_ou_esta_na_cobertura() -> None:
    com_caso = _origens_sem_turno()
    sem_destino = [
        chave
        for chave in ANTIGOS
        if chave not in com_caso
        and chave not in COBERTURA
        and chave.removeprefix("cenario:") not in FUMACA
    ]
    assert not sem_destino, f"sem caso, fumaca nem cobertura: {sem_destino}"


def test_quem_tem_caso_proprio_nao_precisa_de_cobertura() -> None:
    com_caso = _origens_sem_turno()
    duplicados = [chave for chave in COBERTURA if chave in com_caso]
    assert not duplicados, f"tem caso e cobertura ao mesmo tempo: {duplicados}"


def test_cobertura_so_fala_de_casos_antigos() -> None:
    desconhecidos = [chave for chave in COBERTURA if chave not in ANTIGOS]
    assert not desconhecidos, desconhecidos


def test_cobertura_so_cita_destino_no_formato_certo() -> None:
    for chave, destinos in COBERTURA.items():
        assert destinos, f"{chave}: cobertura vazia"
        for destino in destinos:
            assert destino in _SEM_CASO or _REFERENCIA.match(destino), f"{chave}: {destino!r}"
            assert destino.split("#")[0] != chave, f"{chave} cobre a si mesma"


def test_cobertura_por_caso_aponta_para_um_caso_que_existe() -> None:
    origens = _origens()
    for chave, destinos in COBERTURA.items():
        for destino in destinos:
            if _REFERENCIA.match(destino):
                assert destino in origens, f"{chave} aponta para {destino}, que nao existe"


def test_cobertura_pela_fumaca_exige_o_cenario_na_fumaca() -> None:
    pela_fumaca = [k for k, v in COBERTURA.items() if v == ("fumaca",)]
    assert pela_fumaca, "ao menos os cenarios de conversa aberta vao para a fumaca"
    for chave in pela_fumaca:
        tipo, id_ = chave.split(":")
        assert tipo == "cenario", f"{chave}: so cenario do eval geral vai para a fumaca"
        assert id_ in FUMACA, f"{chave} diz que esta na fumaca, mas {id_!r} nao esta na FUMACA"


def test_fora_da_migracao_e_so_o_que_se_declara() -> None:
    fora = {k for k, v in COBERTURA.items() if v[0].startswith("fora:")}
    assert {"cenario:controle_preco_sem_ficha", "cenario:controle_handoff_sem_acordo"} <= fora
    assert "roteiro:reset_whatsapp" in fora
