"""Perguntas da qualificacao por tom (spec 050, T1): texto escolhido pela fonte e pelo tom do
estilo do turno, emoji pela politica do turno. Dominio puro."""

from __future__ import annotations

import pytest

from app.domain.estilo import FonteEstilo, PoliticaEmoji
from app.domain.perguntas import Pergunta, texto_da_pergunta
from app.domain.registro import Registro

_CORES = ("Preto", "Azul", "Desert Titanium")


def _t(
    pergunta: Pergunta,
    *,
    fonte: FonteEstilo | None = FonteEstilo.LOJA,
    tom: Registro | None = Registro.NEUTRO,
    emoji: PoliticaEmoji | None = PoliticaEmoji.NUNCA,
    motivo: bool = False,
    cores: tuple[str, ...] = (),
) -> str:
    return texto_da_pergunta(
        pergunta, fonte=fonte, tom=tom, emoji=emoji, motivo=motivo, cores=cores
    )


def test_descontraido_livre_tem_emoji() -> None:
    texto = _t(
        Pergunta.CONDICAO,
        tom=Registro.INFORMAL,
        emoji=PoliticaEmoji.LIVRE,
        motivo=True,
    )
    assert texto == "Pra eu te passar o valor certinho, me fala: vai de novo ou seminovo? ✨"


@pytest.mark.parametrize(
    ("pergunta", "esperado"),
    [
        (
            Pergunta.USO,
            "Para lhe indicar a melhor opção, como pretende usar o aparelho: "
            "fotos, jogos, trabalho?",
        ),
        (
            Pergunta.CAPACIDADE,
            "Para lhe passar o valor correto, qual capacidade de armazenamento prefere?",
        ),
        (
            Pergunta.CONDICAO,
            "Para lhe passar o valor correto, prefere o aparelho novo ou o seminovo?",
        ),
        (Pergunta.DATA, "Para lhe passar o valor correto, quando pretende fazer a compra?"),
        (Pergunta.COR, "Qual cor prefere: preto, azul ou Desert Titanium?"),
        (Pergunta.TROCA, "Possui algum aparelho para oferecer na troca?"),
        (Pergunta.PAGAMENTO, "Prefere pagar à vista ou deseja que eu faça uma simulação?"),
    ],
)
def test_formal_nunca_sem_emoji(pergunta: Pergunta, esperado: str) -> None:
    texto = _t(
        pergunta,
        tom=Registro.FORMAL,
        emoji=PoliticaEmoji.NUNCA,
        motivo=True,
        cores=_CORES,
    )
    assert texto == esperado


@pytest.mark.parametrize(
    ("pergunta", "esperado"),
    [
        (
            Pergunta.USO,
            "Para te indicar a melhor opção, como você vai usar o aparelho: "
            "fotos, jogos, trabalho?",
        ),
        (
            Pergunta.CAPACIDADE,
            "Para te passar o valor certinho, qual capacidade de armazenamento você prefere?",
        ),
        (Pergunta.CONDICAO, "Para te passar o valor certinho, você prefere o novo ou o seminovo?"),
        (Pergunta.DATA, "Para te passar o valor certinho, quando você pensa em comprar?"),
        (Pergunta.COR, "Qual cor você prefere: preto, azul ou Desert Titanium?"),
        (Pergunta.TROCA, "Você tem algum aparelho para dar na troca?"),
        (Pergunta.PAGAMENTO, "Você prefere pagar à vista ou quer que eu faça uma simulação?"),
    ],
)
def test_neutro_da_loja(pergunta: Pergunta, esperado: str) -> None:
    assert _t(pergunta, motivo=True, cores=_CORES) == esperado


@pytest.mark.parametrize(
    ("pergunta", "esperado"),
    [
        (Pergunta.USO, "Pra eu te indicar o ideal: vai usar mais pra quê, fotos, jogos, trabalho?"),
        (
            Pergunta.CAPACIDADE,
            "Pra eu te passar o valor certinho, me fala: qual capacidade você quer?",
        ),
        (Pergunta.CONDICAO, "Pra eu te passar o valor certinho, me fala: vai de novo ou seminovo?"),
        (
            Pergunta.DATA,
            "Pra eu te passar o valor certinho, me fala: quando você tá pensando em comprar?",
        ),
        (Pergunta.COR, "E a cor, qual curtiu mais: preto, azul ou Desert Titanium?"),
        (Pergunta.TROCA, "Tem algum aparelho pra dar na troca?"),
        (Pergunta.PAGAMENTO, "Vai pagar à vista ou quer que eu simule as parcelas?"),
    ],
)
def test_descontraido_da_loja(pergunta: Pergunta, esperado: str) -> None:
    assert _t(pergunta, tom=Registro.INFORMAL, motivo=True, cores=_CORES) == esperado


def test_emoji_fixo_por_pergunta_na_politica_livre() -> None:
    esperados = {
        Pergunta.USO: "🤔",
        Pergunta.CAPACIDADE: "📱",
        Pergunta.CONDICAO: "✨",
        Pergunta.DATA: "📅",
        Pergunta.COR: "🎨",
        Pergunta.TROCA: "🔄",
        Pergunta.PAGAMENTO: "💳",
    }
    for pergunta, emoji in esperados.items():
        texto = _t(pergunta, emoji=PoliticaEmoji.LIVRE, motivo=True, cores=_CORES)
        assert texto.endswith(f"? {emoji}")


@pytest.mark.parametrize("politica", [PoliticaEmoji.UM, PoliticaEmoji.NUNCA, None])
def test_so_a_politica_livre_poe_emoji(politica: PoliticaEmoji | None) -> None:
    for pergunta in Pergunta:
        assert _t(pergunta, emoji=politica, motivo=True, cores=_CORES).endswith("?")


def test_sem_motivo_cai_o_trecho_ate_a_virgula() -> None:
    assert _t(Pergunta.CAPACIDADE) == "Qual capacidade de armazenamento você prefere?"
    assert _t(Pergunta.CONDICAO, tom=Registro.FORMAL) == "Prefere o aparelho novo ou o seminovo?"
    assert _t(Pergunta.DATA) == "Quando você pensa em comprar?"
    assert _t(Pergunta.CAPACIDADE, tom=Registro.INFORMAL) == "Qual capacidade você quer?"
    assert _t(Pergunta.USO) == "Como você vai usar o aparelho: fotos, jogos, trabalho?"


def test_tom_ausente_na_loja_vale_neutro_e_giria_vale_descontraido() -> None:
    assert _t(Pergunta.TROCA, tom=None) == "Você tem algum aparelho para dar na troca?"
    assert _t(Pergunta.TROCA, tom=Registro.GIRIA) == "Tem algum aparelho pra dar na troca?"


def test_cor_sem_lista() -> None:
    assert _t(Pergunta.COR) == "Qual cor você prefere?"
    assert _t(Pergunta.COR, tom=Registro.FORMAL) == "Qual cor prefere?"


def test_cor_com_uma_so_e_nome_proprio_igual() -> None:
    assert _t(Pergunta.COR, cores=("Preto",)) == "Qual cor você prefere: preto?"
    assert (
        _t(Pergunta.COR, cores=("Preto", "Desert Titanium"))
        == "Qual cor você prefere: preto ou Desert Titanium?"
    )


# Os textos de hoje (ferramentas/preco.py e estoque.py), literais: fonte do cliente ou sem estilo.
_HOJE_NEUTRO = {
    (
        Pergunta.CAPACIDADE,
        True,
    ): "Para te passar o valor certinho, qual capacidade de armazenamento você prefere?",
    (
        Pergunta.CONDICAO,
        True,
    ): "Para te passar o valor certinho, você prefere o novo ou o seminovo?",
    (Pergunta.DATA, True): "Para te passar o valor certinho, quando você pensa em comprar?",
    (Pergunta.CONDICAO, False): "Prefere o novo ou o seminovo?",
    (Pergunta.TROCA, False): "Você tem algum aparelho para dar na troca?",
    (Pergunta.PAGAMENTO, False): "Você prefere pagar à vista ou quer que eu faça uma simulação?",
    (Pergunta.COR, False): "Qual cor você prefere?",
}
_HOJE_LEVE = {
    (
        Pergunta.CAPACIDADE,
        True,
    ): "Pra te passar o valor certinho, qual capacidade de armazenamento você prefere?",
    (Pergunta.CONDICAO, True): "Pra te passar o valor certinho, você prefere o novo ou o seminovo?",
    (Pergunta.DATA, True): "Pra te passar o valor certinho, quando você pensa em comprar?",
    (Pergunta.TROCA, False): "Você tem algum aparelho pra dar na troca?",
    (Pergunta.PAGAMENTO, False): "Você prefere pagar à vista ou quer que eu faça uma simulação?",
}


@pytest.mark.parametrize("fonte", [FonteEstilo.CLIENTE, None])
@pytest.mark.parametrize("emoji", [PoliticaEmoji.LIVRE, PoliticaEmoji.UM, None])
def test_sem_fonte_loja_texto_de_hoje(
    fonte: FonteEstilo | None, emoji: PoliticaEmoji | None
) -> None:
    for (pergunta, motivo), esperado in _HOJE_NEUTRO.items():
        for tom in (Registro.NEUTRO, Registro.FORMAL, None):
            assert _t(pergunta, fonte=fonte, tom=tom, emoji=emoji, motivo=motivo) == esperado
    for (pergunta, motivo), esperado in _HOJE_LEVE.items():
        for tom in (Registro.INFORMAL, Registro.GIRIA):
            assert _t(pergunta, fonte=fonte, tom=tom, emoji=emoji, motivo=motivo) == esperado


def test_sem_fonte_loja_a_cor_segue_a_lista_de_hoje() -> None:
    texto = _t(Pergunta.COR, fonte=None, tom=Registro.INFORMAL, cores=_CORES)
    assert texto == "Qual cor você prefere: preto, azul ou Desert Titanium?"


def test_uso_sem_fonte_loja_devolve_a_versao_neutra() -> None:
    neutro = _t(Pergunta.USO, motivo=True)
    for fonte in (FonteEstilo.CLIENTE, None):
        assert _t(Pergunta.USO, fonte=fonte, tom=Registro.INFORMAL, motivo=True) == neutro
