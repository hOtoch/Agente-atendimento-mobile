"""Decisor do proximo passo do turno (spec 052, EQ-390): uma unica decisao por turno.

Caso real de 2026-12-17 (anonimizado): loja no ritmo "direto", sem nome no WhatsApp, o cliente
perguntou pelo iPhone 18 Pro Max; o estoque quis oferecer o 17 Pro "terminando com uma pergunta" e
o gancho do nome mandou perguntar o nome. A IA juntou as duas ordens numa frase so. Agora so o
`decidir` escolhe, e a ordem de prioridade abaixo resolve qualquer disputa.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.domain import proximo_passo as modulo
from app.domain.estilo import EstiloTurno, FonteEstilo, PoliticaEmoji
from app.domain.ficha import Ficha, Pendencia, TipoPagamento
from app.domain.perfil_atendimento import Ritmo
from app.domain.pergunta_pendente import NUNCA_PERGUNTADAS
from app.domain.perguntas import Pergunta, texto_da_pergunta
from app.domain.proximo_passo import (
    Candidato,
    ModoResposta,
    MotivoSemPergunta,
    Objetivo,
    Passo,
    SituacaoTurno,
    candidato_da_ficha,
    decidir,
    texto_do_objetivo,
)
from app.domain.registro import Registro
from app.domain.valores import Capacidade, ModeloAparelho

EQUIVALENTE = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})


def _situacao(**campos: object) -> SituacaoTurno:
    base: dict[str, object] = {
        "ficha": Ficha(),
        "nome_conhecido": True,
        "nome_perguntado": False,
        "primeira_resposta": False,
        "ritmo": Ritmo.DIRETO,
        "uso_perguntado": False,
        "pular": frozenset(),
        "formas_aceitas": (),
        "estilo": None,
        "candidatos": (),
    }
    base.update(campos)
    return SituacaoTurno(**base)  # type: ignore[arg-type]


def _ficha_so_falta_data() -> Ficha:
    return (
        Ficha()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"),
            capacidade=Capacidade(256),
            sku_estoque_confirmado="IP16-256-WHITE",
        )
        .com(tem_troca=False)
        .com_pagamento(tipo=TipoPagamento.PIX)
    )


def _ficha_completa() -> Ficha:
    return _ficha_so_falta_data().com(data_prevista_compra=date(2026, 12, 20))


def _estilo(tom: Registro, fonte: FonteEstilo = FonteEstilo.LOJA) -> EstiloTurno:
    return EstiloTurno(tom=tom, emoji=PoliticaEmoji.NUNCA, fonte=fonte, espelha_vocativo=False)


# --- o caso de 2026-12-17 --------------------------------------------------------------------


def test_caso_2026_12_17_direto() -> None:
    o = decidir(
        _situacao(
            nome_conhecido=False,
            primeira_resposta=True,
            ritmo=Ritmo.DIRETO,
            candidatos=(EQUIVALENTE,),
        )
    )
    assert o.passo is Passo.NOME
    assert o.modo is ModoResposta.FATOS_E_NOME
    assert o.cobra_pergunta
    assert o.pergunta_modelo == "Como posso te chamar?"


def test_caso_2026_12_17_consultivo() -> None:
    o = decidir(
        _situacao(
            nome_conhecido=False,
            primeira_resposta=True,
            ritmo=Ritmo.CONSULTIVO,
            candidatos=(EQUIVALENTE,),
        )
    )
    assert o.passo is Passo.NOME
    assert o.modo is ModoResposta.SO_CUMPRIMENTO


def test_nome_do_perfil_nao_pergunta() -> None:
    for ritmo in Ritmo:
        o = decidir(
            _situacao(
                nome_conhecido=True,
                primeira_resposta=True,
                ritmo=ritmo,
                uso_perguntado=True,
                candidatos=(EQUIVALENTE,),
            )
        )
        assert o.passo is not Passo.NOME
    assert decidir(_situacao(primeira_resposta=True, candidatos=(EQUIVALENTE,))).passo is (
        Passo.OFERECER_EQUIVALENTE
    )


def test_nome_ja_perguntado_nunca_mais_nome() -> None:
    sit = _situacao(
        nome_conhecido=False,
        nome_perguntado=True,
        primeira_resposta=True,
        ficha=_ficha_so_falta_data(),
    )
    assert decidir(sit).passo is Passo.DATA
    sem_pendencia = _situacao(nome_conhecido=False, nome_perguntado=True, ficha=_ficha_completa())
    assert decidir(sem_pendencia).passo is Passo.NENHUM


def test_nome_adiado_volta_no_primeiro_turno_livre() -> None:
    # depois do concorrente sem valor (regra 2), o nome vem no proximo turno sem candidato
    sem_candidato = _situacao(
        nome_conhecido=False, primeira_resposta=False, ficha=_ficha_so_falta_data()
    )
    o = decidir(sem_candidato)
    assert o.passo is Passo.NOME
    assert o.modo is ModoResposta.NORMAL


def test_nome_adiado_perde_para_candidato_de_ferramenta() -> None:
    sit = _situacao(nome_conhecido=False, primeira_resposta=False, candidatos=(EQUIVALENTE,))
    assert decidir(sit).passo is Passo.OFERECER_EQUIVALENTE


def test_sem_nome_e_sem_nada_a_perguntar_nao_cobra_nome() -> None:
    # ficha completa: nada a perguntar, e o nome nao e cobrado fora da 1a resposta
    sit = _situacao(nome_conhecido=False, ficha=_ficha_completa())
    assert decidir(sit).passo is Passo.NENHUM


# --- prioridade ------------------------------------------------------------------------------


def test_valor_do_concorrente_na_primeira_resposta_sem_nome() -> None:
    concorrente = Candidato(Passo.VALOR_CONCORRENTE, "concorrente")
    sit = _situacao(
        nome_conhecido=False,
        primeira_resposta=True,
        candidatos=(EQUIVALENTE, concorrente),
    )
    o = decidir(sit)
    assert o.passo is Passo.VALOR_CONCORRENTE
    assert o.modo is ModoResposta.NORMAL
    # e o nome vem no proximo turno livre
    proximo = decidir(_situacao(nome_conhecido=False, ficha=_ficha_so_falta_data()))
    assert proximo.passo is Passo.NOME


def test_ameaca_nao_pergunta_nada() -> None:
    ameaca = Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA)
    sit = _situacao(
        nome_conhecido=False,
        primeira_resposta=True,
        ficha=_ficha_so_falta_data(),
        candidatos=(EQUIVALENTE, Candidato(Passo.VALOR_CONCORRENTE, "concorrente"), ameaca),
    )
    o = decidir(sit)
    assert o.passo is Passo.NENHUM
    assert o.proibe_pergunta
    assert not o.cobra_pergunta
    assert o.pergunta_modelo is None
    assert o.motivo is MotivoSemPergunta.AMEACA


@pytest.mark.parametrize(
    ("motivo", "proibe"),
    [
        (MotivoSemPergunta.AMEACA, True),
        (MotivoSemPergunta.CONTRAPROPOSTA, True),
        (MotivoSemPergunta.HANDOFF, True),
        (MotivoSemPergunta.DOCUMENTO, True),
        (MotivoSemPergunta.ACORDO, False),
        (MotivoSemPergunta.DESPEDIDA, False),
    ],
)
def test_motivos_que_proibem_pergunta(motivo: MotivoSemPergunta, proibe: bool) -> None:
    o = decidir(_situacao(candidatos=(Candidato(Passo.NENHUM, "x", motivo=motivo),)))
    assert o.passo is Passo.NENHUM
    assert o.proibe_pergunta is proibe
    assert not o.cobra_pergunta


def test_ultimo_candidato_do_turno_vale() -> None:
    primeiro = Candidato(Passo.ACEITA_COR, "desconto_pedido", {"cor": "Azul"})
    sit = _situacao(candidatos=(primeiro, EQUIVALENTE))
    assert decidir(sit).passo is Passo.OFERECER_EQUIVALENTE
    assert decidir(_situacao(candidatos=(EQUIVALENTE, primeiro))).passo is Passo.ACEITA_COR


def test_candidato_vence_a_pendencia_da_ficha() -> None:
    sit = _situacao(ficha=_ficha_so_falta_data(), candidatos=(EQUIVALENTE,))
    o = decidir(sit)
    assert o.passo is Passo.OFERECER_EQUIVALENTE
    assert o.detalhe == {"modelo": "iPhone 17 Pro"}
    assert o.pergunta_modelo is not None and "iPhone 17 Pro" in o.pergunta_modelo


def test_uso_no_consultivo_vem_antes_da_pendencia() -> None:
    sit = _situacao(ritmo=Ritmo.CONSULTIVO, ficha=Ficha())
    o = decidir(sit)
    assert o.passo is Passo.USO
    assert o.pergunta_modelo is not None


def test_uso_nao_repete_nem_vale_no_direto_nem_com_uso_na_ficha() -> None:
    assert decidir(_situacao(ritmo=Ritmo.DIRETO)).passo is Passo.MODELO
    assert decidir(_situacao(ritmo=Ritmo.CONSULTIVO, uso_perguntado=True)).passo is Passo.MODELO
    ficha_com_uso = Ficha().com(uso="fotos")
    assert decidir(_situacao(ritmo=Ritmo.CONSULTIVO, ficha=ficha_com_uso)).passo is Passo.MODELO


def test_uso_so_com_aparelho_ainda_nao_escolhido() -> None:
    sit = _situacao(ritmo=Ritmo.CONSULTIVO, ficha=_ficha_so_falta_data())
    assert decidir(sit).passo is Passo.DATA


def test_consultivo_com_nome_depois_do_nome_pergunta_o_uso() -> None:
    sit = _situacao(ritmo=Ritmo.CONSULTIVO, nome_conhecido=True, nome_perguntado=True)
    assert decidir(sit).passo is Passo.USO


def test_pendencia_da_ficha_ordem_natural() -> None:
    assert decidir(_situacao(ficha=Ficha())).passo is Passo.MODELO
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    assert decidir(_situacao(ficha=ficha)).passo is Passo.CAPACIDADE
    ficha = ficha.com_interesse(capacidade=Capacidade(256))
    o = decidir(_situacao(ficha=ficha))
    assert o.passo is Passo.COR
    ficha = ficha.com_interesse(cor="Preto")
    assert decidir(_situacao(ficha=ficha)).passo is Passo.ESCOLHER_OPCAO


def test_pular_ignora_a_pendencia_e_vai_para_a_seguinte() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(256))
    assert decidir(_situacao(ficha=ficha)).passo is Passo.COR
    sit = _situacao(ficha=ficha, pular=frozenset({Pendencia.ESTOQUE_CONFIRMADO}))
    assert decidir(sit).passo is Passo.DATA


def test_sem_pendencia_nenhum_sem_motivo() -> None:
    o = decidir(_situacao(ficha=_ficha_completa()))
    assert o.passo is Passo.NENHUM
    assert o.motivo is None
    assert not o.cobra_pergunta
    assert not o.proibe_pergunta


def test_nunca_perguntadas_sao_puladas(monkeypatch: pytest.MonkeyPatch) -> None:
    bandeira = next(iter(NUNCA_PERGUNTADAS))
    monkeypatch.setattr(modulo, "pendencias", lambda _ficha: [bandeira])
    assert decidir(_situacao()).passo is Passo.NENHUM
    monkeypatch.setattr(modulo, "pendencias", lambda _ficha: [bandeira, Pendencia.DATA_COMPRA])
    assert decidir(_situacao()).passo is Passo.DATA


# --- a pergunta-modelo e o tom ---------------------------------------------------------------


def test_data_pendente_com_a_pergunta_no_tom_do_estilo() -> None:
    ficha = _ficha_so_falta_data()
    esperado = {
        Registro.FORMAL: "Quando pretende fazer a compra?",
        Registro.NEUTRO: "Quando você pensa em comprar?",
        Registro.INFORMAL: "Quando você tá pensando em comprar?",
    }
    for tom, frase in esperado.items():
        o = decidir(_situacao(ficha=ficha, estilo=_estilo(tom)))
        assert o.passo is Passo.DATA
        assert o.pergunta_modelo == frase
        assert o.pergunta_modelo == texto_da_pergunta(
            Pergunta.DATA, fonte=FonteEstilo.LOJA, tom=tom, emoji=PoliticaEmoji.NUNCA
        )


def test_sem_estilo_usa_o_texto_de_sempre() -> None:
    o = decidir(_situacao(ficha=_ficha_so_falta_data(), estilo=None))
    assert o.pergunta_modelo == texto_da_pergunta(Pergunta.DATA, fonte=None, tom=None, emoji=None)


def test_candidato_de_data_com_motivo_do_preco() -> None:
    cand = Candidato(Passo.DATA, "preco", {"motivo": "preco"})
    o = decidir(_situacao(candidatos=(cand,), estilo=_estilo(Registro.NEUTRO)))
    assert o.pergunta_modelo == "Para te passar o valor certinho, quando você pensa em comprar?"


def test_cor_com_a_lista_das_cores_do_candidato() -> None:
    cand = Candidato(Passo.COR, "estoque", {"cores": "preto, azul, branco"})
    o = decidir(_situacao(candidatos=(cand,), estilo=_estilo(Registro.NEUTRO)))
    assert o.pergunta_modelo == "Qual cor você prefere: preto, azul ou branco?"


def test_pagamento_lista_so_as_formas_aceitas() -> None:
    ficha = (
        _ficha_so_falta_data().com_pagamento(tipo=None).com(data_prevista_compra=date(2026, 12, 20))
    )
    o = decidir(_situacao(ficha=ficha, formas_aceitas=("Pix", "cartão de crédito")))
    assert o.passo is Passo.PAGAMENTO_TIPO
    assert o.pergunta_modelo == "Como prefere pagar: Pix ou cartão de crédito?"


def test_toda_pergunta_do_objetivo_tem_so_um_interrogativo() -> None:
    for passo in Passo:
        if passo is Passo.NENHUM:
            continue
        o = decidir(_situacao(candidatos=(Candidato(passo, "teste"),)))
        assert o.pergunta_modelo is not None, passo
        assert o.pergunta_modelo.count("?") == 1, passo


# --- o texto que o LLM le --------------------------------------------------------------------


def test_texto_fatos_e_nome() -> None:
    o = decidir(_situacao(nome_conhecido=False, primeira_resposta=True, candidatos=(EQUIVALENTE,)))
    texto = texto_do_objetivo(o)
    assert texto.startswith("OBJETIVO DO TURNO:")
    assert "responda com fatos ao que o cliente perguntou" in texto
    assert "a única pergunta é o nome" in texto
    assert '"Como posso te chamar?"' in texto
    assert "adapte as palavras sem mudar o assunto e não faça outra pergunta" in texto


def test_texto_so_cumprimento() -> None:
    o = decidir(_situacao(nome_conhecido=False, primeira_resposta=True, ritmo=Ritmo.CONSULTIVO))
    texto = texto_do_objetivo(o)
    assert "só cumprimente e pergunte o nome" in texto
    assert "não trate do aparelho ainda" in texto


def test_texto_nenhum_que_proibe() -> None:
    o = decidir(
        _situacao(candidatos=(Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA),))
    )
    texto = texto_do_objetivo(o)
    assert "não faça nenhuma pergunta nesta resposta" in texto
    assert "Pergunta (modelo" not in texto


def test_texto_nenhum_sem_motivo() -> None:
    texto = texto_do_objetivo(decidir(_situacao(ficha=_ficha_completa())))
    assert "não há pergunta obrigatória" in texto
    assert "Pergunta (modelo" not in texto


def test_texto_traz_o_detalhe_do_candidato() -> None:
    texto = texto_do_objetivo(decidir(_situacao(candidatos=(EQUIVALENTE,))))
    assert "iPhone 17 Pro" in texto
    assert "Pergunta (modelo; adapte as palavras" in texto


def test_objetivo_e_imutavel() -> None:
    o = decidir(_situacao())
    assert isinstance(o, Objetivo)
    with pytest.raises(AttributeError):
        o.passo = Passo.NOME  # type: ignore[misc]


# --- candidato da ficha (atalho das ferramentas) ---------------------------------------------


def test_candidato_da_ficha_e_a_primeira_pendencia_que_vale_perguntar() -> None:
    c = candidato_da_ficha(Ficha(), "teste")
    assert c is not None and c.passo is Passo.MODELO and c.origem == "teste"
