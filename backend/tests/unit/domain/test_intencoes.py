"""Extracao de perguntas do cliente e respostas de FAQ da loja (dominio puro, sem LLM)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pytest

from app.application.config.modelos import PerfilLoja
from app.domain.estoque import Condicao
from app.domain.intencoes import (
    Pergunta,
    TipoPergunta,
    extrair_perguntas,
    responder_faq,
    resposta_cobre,
)

T = TipoPergunta

HORARIOS_DEMO = {
    "seg": "09:00-18:00",
    "ter": "09:00-18:00",
    "qua": "09:00-18:00",
    "qui": "09:00-18:00",
    "sex": "09:00-18:00",
    "sab": "09:00-14:00",
}


def _perfil(**kw: object) -> PerfilLoja:
    base: dict[str, object] = {
        "nome_exibicao": "Loja Demo",
        "tom_de_voz": "",
        "endereco": "Rua das Palmeiras, 123, Centro",
        "horarios": HORARIOS_DEMO,
        "whatsapp_contato": "",
    }
    base.update(kw)
    return PerfilLoja(**base)  # type: ignore[arg-type]


def _tipos(texto: str) -> list[tuple[TipoPergunta, str | None]]:
    return [(p.tipo, p.dia) for p in extrair_perguntas(texto)]


# --- extrair_perguntas ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("dá para buscar domingo? tem brinde?", [(T.HORARIO_DIA, "domingo"), (T.BRINDE, None)]),
        ("dá pra buscar domingo e tem brinde", [(T.HORARIO_DIA, "domingo"), (T.BRINDE, None)]),
        ("vocês abrem sábado?", [(T.HORARIO_DIA, "sabado")]),
        ("Funciona na segunda-feira?", [(T.HORARIO_DIA, "segunda")]),
        ("posso passar hoje?", [(T.HORARIO_DIA, "hoje")]),
        ("que horas vocês abrem?", [(T.HORARIO_DIA, None)]),
        ("qual o horário de funcionamento?", [(T.HORARIO_DIA, None)]),
        ("onde fica a loja?", [(T.ENDERECO, None)]),
        ("me passa o endereço", [(T.ENDERECO, None)]),
        ("tem garantia?", [(T.GARANTIA, None)]),
        ("vocês entregam em casa?", [(T.ENTREGA, None)]),
        ("tem motoboy?", [(T.ENTREGA, None)]),
        ("tem desconto?", [(T.DESCONTO, None)]),
        ("faz mais barato à vista?", [(T.DESCONTO, None)]),
        ("quanto custa o iphone 15?", [(T.PRECO, None)]),
        ("qual o preço do 256?", [(T.PRECO, None)]),
        ("aceita meu iphone 12 na troca?", [(T.TROCA, None)]),
        ("vem com algum mimo de brinde?", [(T.BRINDE, None)]),
    ],
)
def test_extrai_o_tipo_certo(texto: str, esperado: list[tuple[TipoPergunta, str | None]]) -> None:
    assert _tipos(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "não tenho troca, vou pagar no Pix, compro hoje",
        "entrega",
        "retirada na loja",
        "quero um iphone 15 de 256gb",
        "domingo eu consigo",
        "oi, bom dia",
        "",
    ],
)
def test_afirmacao_nao_e_pergunta(texto: str) -> None:
    assert extrair_perguntas(texto) == []


def test_pergunta_sem_tipo_conhecido_vira_outra() -> None:
    assert _tipos("o iphone tem face id?") == [(T.OUTRA, None)]


def test_duas_perguntas_na_mesma_frase_e_dois_dias() -> None:
    assert _tipos("dá para buscar sábado ou domingo?") == [
        (T.HORARIO_DIA, "sabado"),
        (T.HORARIO_DIA, "domingo"),
    ]


def test_sem_repeticao() -> None:
    assert _tipos("tem brinde? e brinde, tem?") == [(T.BRINDE, None)]


# --- responder_faq -------------------------------------------------------------------------


def _faq(
    tipo: TipoPergunta, perfil: PerfilLoja, dia: str | None = None, **kw: object
) -> str | None:
    return responder_faq(Pergunta(tipo, dia), perfil, **kw)  # type: ignore[arg-type]


def test_domingo_fechado() -> None:
    assert _faq(T.HORARIO_DIA, _perfil(), "domingo") == "No domingo a loja não abre."


def test_sabado_aberto() -> None:
    assert _faq(T.HORARIO_DIA, _perfil(), "sabado") == "No sábado nosso horário é das 9h às 14h."


@pytest.mark.parametrize(
    ("horarios", "dia", "aberto"),
    [
        ({"Segunda a sexta": "9h às 18h", "Sábado": "9h às 13h"}, "quarta", True),
        ({"Segunda a sexta": "9h às 18h", "Sábado": "9h às 13h"}, "sabado", True),
        ({"Segunda a sexta": "9h às 18h", "Sábado": "9h às 13h"}, "domingo", False),
        ({"Segunda a sexta": "9h às 18h", "Domingo e feriados": "Fechado"}, "domingo", False),
        ({"seg-sex": "9h às 18h"}, "sexta", True),
        ({"seg-sex": "9h às 18h"}, "sabado", False),
        ({"Todos os dias": "10h às 20h"}, "domingo", True),
        ({"Segunda-feira a sexta-feira": "9h às 18h"}, "terca", True),
        ({"Segunda e quarta": "9h às 12h"}, "terca", False),
    ],
)
def test_horario_com_chaves_livres(horarios: dict[str, str], dia: str, aberto: bool) -> None:
    resposta = _faq(T.HORARIO_DIA, _perfil(horarios=horarios), dia)
    assert resposta is not None
    assert ("não abre" not in resposta) is aberto


def test_hoje_resolve_pelo_dia_da_semana() -> None:
    domingo = date(2026, 11, 22)
    resposta = _faq(T.HORARIO_DIA, _perfil(), "hoje", hoje=domingo)
    assert resposta == "Hoje (domingo) a loja não abre."
    assert _faq(T.HORARIO_DIA, _perfil(), "amanha", hoje=domingo) == (
        "Amanhã (segunda) nosso horário é das 9h às 18h."
    )
    assert _faq(T.HORARIO_DIA, _perfil(), "hoje") is None


def test_horario_geral_lista_os_dias() -> None:
    resposta = _faq(T.HORARIO_DIA, _perfil(horarios={"seg": "9h-18h", "sab": "9h-13h"}))
    assert resposta == "Nosso horário: seg: 9h-18h, sab: 9h-13h."


GRADE_COM_OBSERVACAO = {
    "seg": "09:00-18:00",
    "ter": "09:00-18:00",
    "qua": "09:00-18:00",
    "qui": "09:00-18:00",
    "sex": "09:00-18:00",
    "sab": "09:00-13:00",
}


def test_horario_geral_da_grade_e_legivel_e_cita_a_observacao() -> None:
    """EQ-406: o cliente le "Segunda a sexta, das 9h às 18h", nunca "seg: 09:00-18:00"."""
    perfil = _perfil(horarios=GRADE_COM_OBSERVACAO, horario_observacao="Feriados: fechado")
    assert _faq(T.HORARIO_DIA, perfil) == (
        "Nosso horário: Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. "
        "Feriados: fechado."
    )


def test_horario_geral_da_grade_sem_observacao() -> None:
    resposta = _faq(T.HORARIO_DIA, _perfil(horarios=GRADE_COM_OBSERVACAO))
    assert resposta == (
        "Nosso horário: Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado."
    )


def test_horario_do_sabado_na_grade_diz_9h_as_13h() -> None:
    perfil = _perfil(horarios=GRADE_COM_OBSERVACAO, horario_observacao="Feriados: fechado")
    assert _faq(T.HORARIO_DIA, perfil, "sabado") == "No sábado nosso horário é das 9h às 13h."
    assert _faq(T.HORARIO_DIA, perfil, "domingo") == "No domingo a loja não abre."


def test_horario_em_texto_antigo_continua_como_antes() -> None:
    """Texto livre ainda nao convertido: a resposta nao muda (so a observacao, se houver)."""
    perfil = _perfil(horarios={"Segunda a sexta": "9h às 18h", "Sábado": "9h às 13h"})
    assert _faq(T.HORARIO_DIA, perfil) == (
        "Nosso horário: Segunda a sexta: 9h às 18h, Sábado: 9h às 13h."
    )
    assert _faq(T.HORARIO_DIA, perfil, "sabado") == "No sábado nosso horário é 9h às 13h."


def test_resposta_da_llm_com_as_horas_da_grade_cobre_a_pergunta() -> None:
    perfil = _perfil(horarios=GRADE_COM_OBSERVACAO)
    geral = Pergunta(T.HORARIO_DIA)
    assert resposta_cobre(geral, perfil, "Abrimos de segunda a sexta das 9h às 18h.")
    sab = Pergunta(T.HORARIO_DIA, "sabado")
    assert resposta_cobre(sab, perfil, "No sábado abrimos das 9h às 13h.")


def test_endereco_e_garantia() -> None:
    p = _perfil(garantia="90 dias no seminovo, 1 ano no novo")
    assert _faq(T.ENDERECO, p) == "Nosso endereço: Rua das Palmeiras, 123, Centro."
    assert _faq(T.GARANTIA, p) == "Garantia: 90 dias no seminovo, 1 ano no novo."
    assert _faq(T.GARANTIA, _perfil(garantia="90 dias.")) == "Garantia: 90 dias."


def test_entrega() -> None:
    sim = _perfil(entrega_motoboy=True, entrega_observacao="só na cidade, taxa a combinar")
    assert _faq(T.ENTREGA, sim) == ("Fazemos entrega por motoboy (só na cidade, taxa a combinar).")
    assert _faq(T.ENTREGA, _perfil(entrega_motoboy=True)) == "Fazemos entrega por motoboy."
    assert _faq(T.ENTREGA, _perfil()) == "Não fazemos entrega: a retirada é na loja."


def test_campo_vazio_devolve_none_e_nunca_texto_de_vazio() -> None:
    vazio = _perfil(endereco="", horarios={}, garantia=None)
    for tipo, dia in [
        (T.ENDERECO, None),
        (T.GARANTIA, None),
        (T.HORARIO_DIA, None),
        (T.HORARIO_DIA, "domingo"),
    ]:
        assert _faq(tipo, vazio, dia) is None
    em_branco = _perfil(endereco="  ", garantia="   ")
    assert _faq(T.ENDERECO, em_branco) is None
    assert _faq(T.GARANTIA, em_branco) is None


def test_tipos_sem_faq_devolvem_none() -> None:
    for tipo in (T.BRINDE, T.DESCONTO, T.PRECO, T.TROCA, T.OUTRA):
        assert _faq(tipo, _perfil()) is None


def test_chaves_sem_dia_reconhecivel_nao_inventam_fechado() -> None:
    assert _faq(T.HORARIO_DIA, _perfil(horarios={"expediente": "9h-18h"}), "domingo") is None


# --- resposta_cobre ------------------------------------------------------------------------


def test_cobre_dia_fechado() -> None:
    p = _perfil()
    dom = Pergunta(T.HORARIO_DIA, "domingo")
    assert resposta_cobre(dom, p, "No domingo a loja não abre, mas no sábado sim.")
    assert resposta_cobre(dom, p, "Domingo a loja está fechada.")
    assert not resposta_cobre(dom, p, "Tenho o iPhone 15 256GB. Você vai dar um aparelho?")
    assert not resposta_cobre(dom, p, "No domingo eu te ajudo com isso.")


def test_cobre_dia_aberto_pede_o_horario() -> None:
    p = _perfil()
    sab = Pergunta(T.HORARIO_DIA, "sabado")
    assert resposta_cobre(sab, p, "No sábado abrimos das 9h às 14h.")
    assert resposta_cobre(sab, p, "Sábado: 09:00-14:00.")
    assert not resposta_cobre(sab, p, "Sábado dá sim!")


def test_cobre_endereco_garantia_entrega() -> None:
    p = _perfil(garantia="90 dias no seminovo, 1 ano no novo", entrega_motoboy=True)
    assert resposta_cobre(Pergunta(T.ENDERECO), p, "Estamos na Rua das Palmeiras, número 123.")
    assert not resposta_cobre(Pergunta(T.ENDERECO), p, "Fica no centro.")
    assert resposta_cobre(
        Pergunta(T.GARANTIA), p, "A garantia é de 90 dias no seminovo e 1 ano no novo."
    )
    assert not resposta_cobre(Pergunta(T.GARANTIA), p, "Tem garantia sim!")
    assert resposta_cobre(Pergunta(T.ENTREGA), p, "Entregamos por motoboy.")
    assert not resposta_cobre(Pergunta(T.ENTREGA), p, "Vou ver isso.")
    sem = _perfil()
    assert resposta_cobre(Pergunta(T.ENTREGA), sem, "Não entregamos, a retirada é na loja.")


def test_cobre_sem_faq_e_falso() -> None:
    assert not resposta_cobre(Pergunta(T.BRINDE), _perfil(), "brinde sim")


@pytest.mark.parametrize(
    "texto",
    [
        "tô querendo pagar no pix e já quero buscar ele no domingo. tem brinde?",
        "vou retirar no domingo",
        "quero passar na loja domingo pra pegar",
    ],
)
def test_plano_de_buscar_num_dia_vira_pergunta_do_horario(texto: str) -> None:
    """Sem "?": o cliente diz que vem num dia; se a loja nao abre, ele precisa saber (4a rodada)."""
    assert (T.HORARIO_DIA, "domingo") in _tipos(texto)


# --- #253: perguntas laterais ---------------------------------------------------------------


@dataclass(frozen=True)
class _PerfilComMoedas:
    """O que o gancho do turno monta: o perfil da loja mais as moedas do pagamento."""

    perfil: PerfilLoja
    moedas: tuple[str, ...] = ()

    def __getattr__(self, nome: str) -> object:
        return getattr(self.perfil, nome)


def _faq2(tipo: TipoPergunta, perfil: PerfilLoja, *moedas: str, **kw: object) -> str | None:
    return responder_faq(
        Pergunta(tipo),
        _PerfilComMoedas(perfil, moedas),  # type: ignore[arg-type]
        **kw,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("texto", "tipo"),
    [
        ("vocês emitem nota?", T.NOTA_FISCAL),
        ("emite nota fiscal?", T.NOTA_FISCAL),
        ("tem nota fiscal?", T.NOTA_FISCAL),
        ("tem juros?", T.JUROS),
        ("qual a taxa do cartão?", T.JUROS),
        ("no cartão tem juros?", T.JUROS),
        ("tem desconto no débito?", T.DEBITO),
        ("quanto fica no débito?", T.DEBITO),
        ("aceita dólar?", T.MOEDA),
        ("vocês aceitam guarani?", T.MOEDA),
        ("aceita pesos?", T.MOEDA),
        ("dá pra pagar metade no pix e metade no cartão?", T.PAGAMENTO_MISTO),
        ("posso pagar parte no pix e parte no cartão?", T.PAGAMENTO_MISTO),
        ("dá pra dar uma entrada no pix e o resto no cartão?", T.PAGAMENTO_MISTO),
    ],
)
def test_extrai_as_perguntas_laterais(texto: str, tipo: TipoPergunta) -> None:
    assert _tipos(texto) == [(tipo, None)]


@pytest.mark.parametrize(
    "texto",
    ["aceita pix e cartão?", "qual o peso do aparelho?", "vou pagar no débito"],
)
def test_pergunta_lateral_nao_dispara_sem_o_assunto(texto: str) -> None:
    assert not {
        T.NOTA_FISCAL,
        T.JUROS,
        T.DEBITO,
        T.MOEDA,
        T.PAGAMENTO_MISTO,
    } & {t for t, _ in _tipos(texto)}


def test_desconto_no_debito_nao_vira_pedido_de_desconto() -> None:
    """A pergunta e da regra do debito (consultar_preco), nao uma negociacao."""
    assert _tipos("tem desconto no débito?") == [(T.DEBITO, None)]


def test_garantia_por_condicao() -> None:
    p = _perfil(garantia_novo="1 ano de fábrica", garantia_seminovo="90 dias")
    assert _faq(T.GARANTIA, p, condicao=Condicao.SEMINOVO) == "Garantia do seminovo: 90 dias."
    assert _faq(T.GARANTIA, p, condicao=Condicao.NOVO) == "Garantia do novo: 1 ano de fábrica."
    assert _faq(T.GARANTIA, p) == (
        "Garantia do novo: 1 ano de fábrica. Garantia do seminovo: 90 dias."
    )


def test_garantia_antiga_vale_para_os_dois() -> None:
    p = _perfil(garantia="90 dias no seminovo, 1 ano no novo")
    esperado = "Garantia: 90 dias no seminovo, 1 ano no novo."
    assert _faq(T.GARANTIA, p) == esperado
    assert _faq(T.GARANTIA, p, condicao=Condicao.SEMINOVO) == esperado
    assert _faq(T.GARANTIA, p, condicao=Condicao.NOVO) == esperado


def test_garantia_do_tipo_vazio_usa_o_texto_antigo() -> None:
    p = _perfil(garantia="3 meses", garantia_seminovo="90 dias")
    assert _faq(T.GARANTIA, p, condicao=Condicao.NOVO) == "Garantia: 3 meses."
    assert _faq(T.GARANTIA, p, condicao=Condicao.SEMINOVO) == "Garantia do seminovo: 90 dias."


def test_garantia_sem_dado_do_tipo_nem_texto_antigo_e_none() -> None:
    p = _perfil(garantia_seminovo="90 dias")
    assert _faq(T.GARANTIA, p, condicao=Condicao.NOVO) is None
    assert _faq(T.GARANTIA, p) == "Garantia do seminovo: 90 dias."


def test_nota_fiscal() -> None:
    assert _faq(T.NOTA_FISCAL, _perfil(nota_fiscal=True)) == "Sim, emitimos nota fiscal."
    assert _faq(T.NOTA_FISCAL, _perfil(nota_fiscal=False)) == "Não emitimos nota fiscal."
    assert _faq(T.NOTA_FISCAL, _perfil(nota_fiscal=True, nota_fiscal_observacao="MEI.")) == (
        "Sim, emitimos nota fiscal. MEI."
    )
    assert _faq(T.NOTA_FISCAL, _perfil()) is None  # nao informou: o vendedor confirma


def test_moeda() -> None:
    p = _perfil()
    assert _faq2(T.MOEDA, p, "dolar", "guarani") == (
        "Aceitamos real, dólar e guarani; a cotação é a do dia, na loja."
    )
    assert _faq2(T.MOEDA, p, "dolar") == "Aceitamos real e dólar; a cotação é a do dia, na loja."
    assert _faq2(T.MOEDA, p) == "Aceitamos só real."


def test_moeda_nunca_converte_valor() -> None:
    resposta = _faq2(T.MOEDA, _perfil(), "dolar", "guarani", "peso")
    assert resposta is not None
    assert "R$" not in resposta and not any(c.isdigit() for c in resposta)


def test_juros_debito_e_misto_nao_tem_texto_fixo() -> None:
    for tipo in (T.JUROS, T.DEBITO, T.PAGAMENTO_MISTO):
        assert _faq(tipo, _perfil(nota_fiscal=True)) is None


def test_cobre_nota_fiscal_e_moeda() -> None:
    sim = _perfil(nota_fiscal=True)
    assert resposta_cobre(Pergunta(T.NOTA_FISCAL), sim, "Emitimos nota fiscal sim!")
    assert not resposta_cobre(Pergunta(T.NOTA_FISCAL), sim, "Não emitimos nota fiscal.")
    assert not resposta_cobre(Pergunta(T.NOTA_FISCAL), sim, "Já te passo o valor.")
    nao = _perfil(nota_fiscal=False)
    assert resposta_cobre(Pergunta(T.NOTA_FISCAL), nao, "Não emitimos nota fiscal, tá?")
    p = _PerfilComMoedas(_perfil(), ("dolar", "guarani"))
    assert resposta_cobre(Pergunta(T.MOEDA), p, "Aceitamos real, dólar e guarani!")  # type: ignore[arg-type]
    assert not resposta_cobre(Pergunta(T.MOEDA), p, "Aceitamos dólar.")  # type: ignore[arg-type]
    sem = _PerfilComMoedas(_perfil(), ())
    assert resposta_cobre(Pergunta(T.MOEDA), sem, "Só aceitamos real.")  # type: ignore[arg-type]


def test_cobre_garantia_do_tipo() -> None:
    p = _perfil(garantia_novo="1 ano de fábrica", garantia_seminovo="90 dias")
    perg = Pergunta(T.GARANTIA)
    assert resposta_cobre(
        perg, p, "O seminovo tem 90 dias de garantia.", condicao=Condicao.SEMINOVO
    )
    assert not resposta_cobre(perg, p, "Tem garantia sim!", condicao=Condicao.SEMINOVO)


# --- VALOR_TROCA e FOTO (spec 015; caso real de 2026-12-07) ----------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "quanto vale o meu?",
        "quanto vale o meu iphone 11?",
        "quanto pega o meu iphone 11",
        "quanto dá no meu?",
        "quanto vocês dão no meu aparelho?",
        "quanto o meu iphone vale?",
        "Quanto vale meu celular?",
    ],
)
def test_valor_da_troca_e_classificado(texto: str) -> None:
    assert _tipos(texto) == [(T.VALOR_TROCA, None)]


@pytest.mark.parametrize(
    "texto",
    [
        "tem foto do desert?",
        "Tem foto do desert?",
        "manda foto",
        "me manda uma foto da cor azul",
        "tem foto da cor preta?",
        "foto do iphone 16?",
        "quero ver a foto",
    ],
)
def test_foto_e_classificada(texto: str) -> None:
    assert _tipos(texto) == [(T.FOTO, None)]


def test_foto_e_valor_da_troca_na_mesma_mensagem() -> None:
    assert _tipos("tem foto do desert? e quanto vale o meu?") == [
        (T.FOTO, None),
        (T.VALOR_TROCA, None),
    ]


@pytest.mark.parametrize(
    "texto",
    [
        "quanto custa o iphone 16?",
        "quanto vale o iphone 16 pro max?",
        "Um iphone 11",
        "256gb",
        "qual a cor do iphone 15?",
        "aceita meu iphone 12 na troca?",
        "vou tirar uma foto do aparelho depois",
        "quanto fica a parcela da minha compra?",
        "quanto vale esse aparelho?",
    ],
)
def test_frases_sem_relacao_nao_viram_valor_da_troca_nem_foto(texto: str) -> None:
    tipos = {p.tipo for p in extrair_perguntas(texto)}
    assert T.VALOR_TROCA not in tipos
    assert T.FOTO not in tipos


def test_valor_do_aparelho_novo_continua_sendo_preco() -> None:
    assert _tipos("quanto vale o iphone 16 pro max?") == [(T.PRECO, None)]


def test_valor_da_troca_nao_vira_tambem_preco() -> None:
    """ "Quanto vale o meu?" e sobre o usado dele, nao o preco do aparelho novo."""
    assert T.PRECO not in {p.tipo for p in extrair_perguntas("quanto vale o meu?")}
