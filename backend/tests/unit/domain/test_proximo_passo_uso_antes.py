"""O uso vem antes do orcamento (e da marca) para quem ainda nao sabe o aparelho (spec 063, EQ-490).

Decisao do dono (2026-12-18, apontamento sobre as conversas modelo): "Para casos em que o cliente
nao tem certeza do aparelho, devemos iniciar esse comportamento mais questionativo com o cliente.
Quando o cliente ja informa o aparelho que deseja, nao precisamos seguir nesse caminho." Antes, quem
dizia so a marca ("um iPhone") ouvia direto a pergunta do orcamento.

O `decidir` e o unico ponto da decisao: a regra vale em qualquer ritmo e perde para a parada e para
o valor do concorrente.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import (
    Candidato,
    MotivoSemPergunta,
    Passo,
    SituacaoTurno,
    decidir,
)
from app.domain.valores import Dinheiro, ModeloAparelho

SO_MARCA = Candidato(Passo.ORCAMENTO, "so_marca")
RECOMENDACAO = Candidato(Passo.ORCAMENTO, "recomendacao")
MARCA = Candidato(Passo.MARCA, "recomendacao")
FORA_DO_ESTOQUE = Candidato(Passo.ORCAMENTO, "estoque")


def _situacao(**campos: object) -> SituacaoTurno:
    base: dict[str, object] = {
        "ficha": Ficha(),
        "nome_conhecido": True,
        "nome_perguntado": False,
        "ritmo": Ritmo.DIRETO,
        "uso_perguntado": False,
        "pular": frozenset(),
        "formas_aceitas": (),
        "estilo": None,
        "candidatos": (),
    }
    base.update(campos)
    return SituacaoTurno(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize("candidato", [SO_MARCA, RECOMENDACAO, MARCA])
@pytest.mark.parametrize("ritmo", [Ritmo.DIRETO, Ritmo.CONSULTIVO])
def test_sem_modelo_o_uso_vem_antes_e_o_candidato_fica_adiado(
    candidato: Candidato, ritmo: Ritmo
) -> None:
    o = decidir(_situacao(candidatos=(candidato,), ritmo=ritmo))

    assert o.passo is Passo.USO
    assert o.adiado == candidato
    assert o.pergunta_modelo  # a pergunta-modelo do uso


def test_modelo_fora_do_estoque_segue_para_o_orcamento() -> None:
    """O cliente sabia o aparelho (a loja que nao tem): nada de investigar o uso."""
    o = decidir(_situacao(candidatos=(FORA_DO_ESTOQUE,)))

    assert o.passo is Passo.ORCAMENTO
    assert o.adiado is None


def test_modelo_na_ficha_nao_pergunta_o_uso() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 17 Pro"))

    for candidato in (SO_MARCA, RECOMENDACAO, MARCA):
        o = decidir(_situacao(ficha=ficha, candidatos=(candidato,)))
        assert o.passo is candidato.passo


def test_uso_na_ficha_vale_o_candidato_original() -> None:
    ficha = Ficha().com(uso="trabalho")

    assert decidir(_situacao(ficha=ficha, candidatos=(SO_MARCA,))).passo is Passo.ORCAMENTO
    assert decidir(_situacao(ficha=ficha, candidatos=(MARCA,))).passo is Passo.MARCA


def test_uso_ja_perguntado_vale_o_candidato_original() -> None:
    o = decidir(_situacao(uso_perguntado=True, candidatos=(SO_MARCA,)))
    assert o.passo is Passo.ORCAMENTO
    assert o.adiado is None


@pytest.mark.parametrize(
    "motivo",
    [MotivoSemPergunta.AMEACA, MotivoSemPergunta.HANDOFF, MotivoSemPergunta.DESPEDIDA],
)
def test_a_parada_ganha_do_uso(motivo: MotivoSemPergunta) -> None:
    parada = Candidato(Passo.NENHUM, "teste", motivo=motivo)

    o = decidir(_situacao(candidatos=(SO_MARCA, parada)))

    assert o.passo is Passo.NENHUM
    assert o.motivo is motivo


def test_o_valor_do_concorrente_ganha_do_uso_e_o_orcamento_fica_adiado() -> None:
    concorrente = Candidato(Passo.VALOR_CONCORRENTE, "desconto_pedido")

    o = decidir(_situacao(candidatos=(SO_MARCA, concorrente)))

    assert o.passo is Passo.VALOR_CONCORRENTE
    assert o.adiado == SO_MARCA


def test_o_orcamento_dito_derruba_o_candidato_antes_do_uso() -> None:
    """`ja_resolvido` roda antes: quem ja disse o valor nao ouve orcamento nem o uso por ele."""
    ficha = Ficha().com(orcamento_max=Dinheiro(Decimal("3000")))

    o = decidir(_situacao(ficha=ficha, candidatos=(SO_MARCA,)))

    assert o.passo is not Passo.ORCAMENTO
    assert o.adiado is None


def test_turno_seguinte_ao_uso_perguntado_o_orcamento_volta_da_ferramenta() -> None:
    o = decidir(
        _situacao(uso_perguntado=True, ficha=Ficha().com(uso="trabalho"), candidatos=(SO_MARCA,))
    )

    assert o.passo is Passo.ORCAMENTO


def test_turno_seguinte_ao_uso_perguntado_o_orcamento_volta_do_adiado() -> None:
    o = decidir(_situacao(uso_perguntado=True, adiado=SO_MARCA))

    assert o.passo is Passo.ORCAMENTO
