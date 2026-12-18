"""Spec 060 (EQ-464): nenhuma lista de modelos passa de 3 e so a marca vira pedido de orcamento.

Caso real de 2026-12-18 (producao, anonimizado): o cliente escreveu "to procurando uma sugestao de
iphone para minha mae" e, depois do nome, disse que era "mais pra trabalho". A IA procurou o modelo
"iPhone" no estoque; o sistema entendeu um modelo ambiguo, devolveu os 35 iPhones (ate 40 nomes) e
mandou "Ofereca todas estas opcoes, sem deixar nenhuma de fora". A IA mandou os 35 em topicos e
ainda perguntou "Qual aparelho voce esta procurando?".
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import UTC, datetime

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import (
    Candidato,
    Passo,
    SituacaoTurno,
    decidir,
    texto_do_objetivo,
)
from app.domain.valores import MODELOS_IPHONE, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    confirmar,
    criar_ambiente,
    item,
)

VAZIO = EstadoAtendimento()
_ENTRADA = {"capacidade": None, "cor": None}
_UM_IPHONE_COM_NUMERO = re.compile(r"iPhone\s+\w*\d|iPhone (SE|Air|X)", re.IGNORECASE)
AGORA_UTC = datetime(2026, 11, 20, 13, 0, tzinfo=UTC)  # sexta, 10h em Sao Paulo


async def _ambiente(itens: list[ItemEstoque]) -> Ambiente:
    """Mesmo estoque na porta do agente e no estoque local da loja (de onde vem o catalogo)."""
    amb = await criar_ambiente(itens)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in itens
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


def _galaxy(sku: str, nome: str, gb: int, preco: int) -> ItemEstoque:
    base = item(sku, nome, gb, "Preto", preco)
    return replace(base, modelo=ModeloAparelho.de(nome, "Samsung"))


def _todos_os_iphones() -> list[ItemEstoque]:
    """O estoque do caso real: 35 modelos de iPhone."""
    return [
        item(f"IP-{n}", nome, 128, "Preto", 1000 + 100 * n) for n, nome in enumerate(MODELOS_IPHONE)
    ]


def _sem_erro(r: ResultadoFerramenta) -> None:
    """Spec 062: so a marca e modelo ambiguo sao caminho normal, nao erro (sem frase ao cliente)."""
    assert not r.erro, r.conteudo
    assert "mensagem_ao_cliente" not in r.conteudo
    assert "erro" not in r.conteudo
    assert "Nunca fale de erro" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert r.passo is not None
    assert not any(e.get("erro") for e in r.eventos)


def _objetivo_do_turno(r: ResultadoFerramenta) -> str:
    """O texto do objetivo que a IA le depois da ferramenta (o `decidir` escolhe o passo)."""
    assert r.passo is not None
    situacao = SituacaoTurno(
        ficha=Ficha(),
        nome_conhecido=True,
        nome_perguntado=True,
        ritmo=Ritmo.DIRETO,
        uso_perguntado=False,
        pular=frozenset(),
        formas_aceitas=(),
        estilo=None,
        candidatos=(r.passo,),
    )
    return texto_do_objetivo(decidir(situacao))


async def test_caso_real_2026_12_18_so_a_marca_pergunta_o_uso_antes_do_orcamento() -> None:
    amb = await _ambiente(_todos_os_iphones())
    assert len(_todos_os_iphones()) == 35
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["status"] == "so_a_marca"
    assert r.passo == Candidato(Passo.ORCAMENTO, "so_marca")
    texto = json.dumps(r.conteudo, ensure_ascii=False)
    assert "modelos_no_estoque" not in r.conteudo
    assert _UM_IPHONE_COM_NUMERO.search(texto) is None, texto
    assert r.conteudo["marca"] == "Apple"
    assert "recomendar_aparelho" in texto
    objetivo = _objetivo_do_turno(r)
    # spec 063: quem so diz a marca ainda nao sabe o aparelho; o uso vem antes e o orcamento fica
    # adiado para o turno seguinte
    assert "para que o cliente vai usar o aparelho" in objetivo
    assert _UM_IPHONE_COM_NUMERO.search(objetivo) is None, objetivo
    assert "Ofereça todas" not in objetivo


async def test_preco_e_interesse_so_com_a_marca() -> None:
    amb = await _ambiente(_todos_os_iphones())
    for nome, entrada in (
        ("consultar_preco", {"modelo": "iPhone", "capacidade": None, "condicao": None}),
        ("registrar_interesse", {"modelo": "um iPhone", **_ENTRADA}),
    ):
        r = await amb.rodar(nome, entrada, VAZIO)
        _sem_erro(r)
        assert r.conteudo["status"] == "so_a_marca", nome
        assert r.passo == Candidato(Passo.ORCAMENTO, "so_marca"), nome
        assert "modelos_no_estoque" not in r.conteudo, nome
        assert r.estado == VAZIO, nome
        assert _UM_IPHONE_COM_NUMERO.search(_objetivo_do_turno(r)) is None, nome


async def test_so_a_marca_de_outra_marca_tambem_pede_orcamento() -> None:
    itens = [
        _galaxy("SS-A15", "Galaxy A15", 128, 1200),
        _galaxy("SS-S23", "Galaxy S23", 256, 3000),
        item("IP15", "iPhone 15", 128, "Preto", 4000),
    ]
    amb = await _ambiente(itens)
    r = await amb.rodar("consultar_estoque", {"modelo": "Samsung", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.passo == Candidato(Passo.ORCAMENTO, "so_marca")
    assert r.conteudo["marca"] == "Samsung"


async def test_marca_com_um_modelo_so_no_estoque_resolve_como_antes() -> None:
    itens = [
        _galaxy("SS-S23", "Galaxy S23", 256, 3000),
        item("IP15", "iPhone 15", 128, "Preto", 4000),
        item("IP16", "iPhone 16", 128, "Preto", 4800),
    ]
    amb = await _ambiente(itens)
    r = await amb.rodar("registrar_interesse", {"modelo": "Samsung", **_ENTRADA}, VAZIO)
    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.modelo is not None
    assert r.estado.ficha.interesse.modelo.nome == "Galaxy S23"


def _galaxies() -> list[ItemEstoque]:
    return [
        _galaxy("SS-S22", "Galaxy S22", 128, 2500),
        _galaxy("SS-S23", "Galaxy S23", 128, 3000),
        _galaxy("SS-S24", "Galaxy S24", 128, 3500),
        _galaxy("SS-S25", "Galaxy S25", 128, 4000),
        item("IP15", "iPhone 15", 128, "Preto", 4000),
    ]


async def test_ambiguo_com_quatro_leva_os_tres_mais_novos() -> None:
    amb = await _ambiente(_galaxies())
    r = await amb.rodar("consultar_estoque", {"modelo": "Galaxy S", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["status"] == "modelo_ambiguo"
    assert "mais de um modelo" in r.conteudo["instrucao"]
    assert r.conteudo["modelos_no_estoque"] == [
        "Samsung Galaxy S25",
        "Samsung Galaxy S24",
        "Samsung Galaxy S23",
    ]
    assert r.passo is not None and r.passo.passo is Passo.MODELO
    assert r.passo.detalhe["opcoes"] == (
        "Samsung Galaxy S25, Samsung Galaxy S24, Samsung Galaxy S23"
    )
    assert "Galaxy S22" not in json.dumps(r.conteudo, ensure_ascii=False)


async def test_ambiguo_com_dois_leva_os_dois() -> None:
    itens = [
        _galaxy("SS-A15", "Galaxy A15", 128, 1200),
        _galaxy("SS-A25", "Galaxy A25", 128, 1800),
        item("IP15", "iPhone 15", 128, "Preto", 4000),
    ]
    amb = await _ambiente(itens)
    r = await amb.rodar("registrar_interesse", {"modelo": "Galaxy A", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["modelos_no_estoque"] == ["Samsung Galaxy A25", "Samsung Galaxy A15"]
    assert r.passo is not None and r.passo.detalhe["opcoes"] == (
        "Samsung Galaxy A25, Samsung Galaxy A15"
    )


async def test_modelo_fora_do_estoque_nao_lista_o_estoque() -> None:
    amb = await _ambiente(_todos_os_iphones())
    pedido = {"modelo": "Moto G84", "capacidade": None, "condicao": None}
    r = await amb.rodar("consultar_preco", pedido, VAZIO)
    assert r.erro
    texto = json.dumps(r.conteudo, ensure_ascii=False)
    assert "no estoque agora" not in texto
    assert "modelos_no_estoque" not in r.conteudo
    assert _UM_IPHONE_COM_NUMERO.search(texto) is None, texto
    assert "consultar_estoque" in texto


async def test_consultar_estoque_de_modelo_fora_oferece_equivalentes_ate_tres() -> None:
    amb = await _ambiente(_todos_os_iphones())
    r = await amb.rodar("consultar_estoque", {"modelo": "Galaxy S24", **_ENTRADA}, VAZIO)
    assert not r.erro, r.conteudo
    assert r.conteudo["nao_tem"] is True
    assert len(r.conteudo["equivalentes"]) <= 3


async def test_opcoes_do_objetivo_no_maximo_tres() -> None:
    # modelo ambiguo (35 iPhones com 'iPhone 1': varios candidatos)
    amb = await _ambiente(_todos_os_iphones())
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone 1", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.passo is not None
    assert r.passo.passo is Passo.MODELO
    assert len(r.passo.detalhe["opcoes"].split(", ")) <= 3
    assert len(r.conteudo["modelos_no_estoque"]) <= 3

    # ESCOLHER_OPCAO do estoque: cinco seminovos do mesmo modelo, capacidade e cor
    itens = [
        item(
            f"S{n}", "iPhone 13", 128, "Azul", 2300 + n, condicao=Condicao.SEMINOVO, bateria=80 + n
        )
        for n in range(5)
    ]
    amb = await _ambiente(itens)
    entrada = {"modelo": "iPhone 13", "capacidade": "128GB", "cor": None, "condicao": "seminovo"}
    r = await amb.rodar("consultar_estoque", entrada, VAZIO)
    assert r.passo is not None and r.passo.passo is Passo.ESCOLHER_OPCAO
    assert len(r.conteudo["opcoes"]) <= 3
    assert len(r.passo.detalhe["opcoes"].split("; ")) <= 3

    # HORARIO_RETIRADA: domingo, loja fechada, vem sugestao de outro dia
    amb = await criar_ambiente()
    amb = replace(amb, ctx=replace(amb.ctx, agora=lambda: AGORA_UTC))
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    estado = await confirmar(amb, estado)
    entrada_retirada = {
        "modo": "loja",
        "data": "2026-11-22",
        "hora": "10:00",
        "periodo": None,
        "endereco_entrega": None,
        "sem_data": False,
    }
    r = await amb.rodar("agendar_retirada", entrada_retirada, estado)
    assert r.erro and r.passo is not None and r.passo.passo is Passo.HORARIO_RETIRADA
    assert 1 <= len(r.passo.detalhe["opcoes"].split("; ")) <= 3


async def test_mais_novos_usa_o_maior_preco_do_modelo_no_estoque() -> None:
    """O empate de ano (S24 e S24 Plus) decide pelo maior preco a vista que o modelo tem."""
    itens = [
        _galaxy("A", "Galaxy S24", 128, 3000),
        _galaxy("B", "Galaxy S24 Plus", 128, 3500),
        _galaxy("C", "Galaxy S24 Plus", 256, 4800),
        _galaxy("D", "Galaxy S24 FE", 128, 2800),
        _galaxy("E", "Galaxy S23", 128, 2900),
    ]
    amb = await _ambiente(itens)
    r = await amb.rodar("consultar_estoque", {"modelo": "Galaxy S2", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["modelos_no_estoque"][0] == "Samsung Galaxy S24 Plus"
    assert len(r.conteudo["modelos_no_estoque"]) == 3


# --- spec 062 (EQ-469): condicao citada, Redmi e Poco ----------------------------------------


async def test_so_a_marca_com_condicao_grava_na_ficha_e_cita_na_instrucao() -> None:
    amb = await _ambiente(_todos_os_iphones())
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone seminovo", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["status"] == "so_a_marca"
    assert r.conteudo["condicao"] == "seminovo"
    assert "condicao=seminovo" in r.conteudo["instrucao"]
    assert r.estado.ficha.interesse.condicao is Condicao.SEMINOVO
    assert r.estado.ficha.interesse.modelo is None
    assert r.passo == Candidato(Passo.ORCAMENTO, "so_marca")


async def test_so_a_marca_sem_condicao_nao_grava_nada() -> None:
    amb = await _ambiente(_todos_os_iphones())
    r = await amb.rodar("consultar_estoque", {"modelo": "iphones", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["condicao"] is None
    assert "condicao=" not in r.conteudo["instrucao"]
    assert r.estado == VAZIO


async def test_so_a_marca_nao_sobrescreve_a_condicao_da_ficha() -> None:
    amb = await _ambiente(_todos_os_iphones())
    ficha = Ficha()
    estado = replace(
        VAZIO,
        ficha=replace(ficha, interesse=replace(ficha.interesse, condicao=Condicao.NOVO)),
    )
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone seminovo", **_ENTRADA}, estado)
    _sem_erro(r)
    assert r.estado.ficha.interesse.condicao is Condicao.NOVO


async def test_registrar_interesse_so_com_a_marca_e_condicao_grava_so_a_condicao() -> None:
    amb = await _ambiente(_todos_os_iphones())
    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone novo", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["status"] == "so_a_marca"
    assert r.estado.ficha.interesse.condicao is Condicao.NOVO
    assert r.estado.ficha.interesse.modelo is None


def _redmis() -> list[ItemEstoque]:
    return [
        _redmi(f"RD-{n}", f"Redmi Note {n}", 128, 900 + 50 * n) for n in (10, 11, 12, 13, 14)
    ] + [item("IP15", "iPhone 15", 128, "Preto", 4000)]


def _redmi(sku: str, nome: str, gb: int, preco: int) -> ItemEstoque:
    base = item(sku, nome, gb, "Preto", preco)
    return replace(base, modelo=ModeloAparelho.de(nome, "Xiaomi"))


async def test_redmi_leva_os_tres_mais_novos() -> None:
    amb = await _ambiente(_redmis())
    r = await amb.rodar("consultar_estoque", {"modelo": "Redmi", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert r.conteudo["status"] == "modelo_ambiguo"
    assert r.conteudo["modelos_no_estoque"] == [
        "Xiaomi Redmi Note 14",
        "Xiaomi Redmi Note 13",
        "Xiaomi Redmi Note 12",
    ]
    assert r.passo is not None and r.passo.passo is Passo.MODELO


async def test_redmi_com_a_marca_no_nome_do_estoque_tambem_casa() -> None:
    itens = [
        _redmi("RD-13", "Xiaomi Redmi Note 13", 128, 1500),
        _redmi("RD-12", "Xiaomi Redmi Note 12", 128, 1300),
        item("IP15", "iPhone 15", 128, "Preto", 4000),
    ]
    amb = await _ambiente(itens)
    r = await amb.rodar("consultar_estoque", {"modelo": "Redmi", **_ENTRADA}, VAZIO)
    _sem_erro(r)
    assert len(r.conteudo["modelos_no_estoque"]) == 2


async def test_poco_nao_cai_no_so_a_marca() -> None:
    amb = await _ambiente(_redmis())
    r = await amb.rodar("consultar_estoque", {"modelo": "Poco", **_ENTRADA}, VAZIO)
    assert r.conteudo.get("status") != "so_a_marca"
    assert r.passo != Candidato(Passo.ORCAMENTO, "so_marca")
