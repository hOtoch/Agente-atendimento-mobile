"""Opcao unica: mostrar e perguntar antes de confirmar o aparelho (spec 048, EQ-343).

Caso de 2026-12-15 (chat web): o cliente pediu "iphone 15 de 256gb", o estoque tinha so o iPhone 15
256GB Azul novo e a IA respondeu "Tenho o iPhone 15 256GB Azul. Voce vai dar um aparelho usado na
troca?", como se ele ja tivesse aceitado o azul. Quando foi a busca que completou a escolha, o
codigo mostra a opcao e pergunta "Podemos prosseguir com essa opcao?"; so o aceite confirma o SKU.
"""

from __future__ import annotations

from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao

from .apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento(nome_cliente="Ana")  # o nome tem os testes em test_trava_nome.py

# o caso de 2026-12-15: um iPhone 15 256GB Azul novo so
ITENS_AZUL = [item("N15-256-AZUL", "iPhone 15", 256, "Azul", 5000, qtd=1)]
TEXTO_AZUL = (
    "No momento tenho apenas esta opção do iPhone 15 de 256GB:\n"
    "• iPhone 15 256GB Azul (Novo)\n\n"
    "Podemos prosseguir com essa opção?"
)


async def _consultar(
    amb: Ambiente, estado: EstadoAtendimento = VAZIO, **entrada: Any
) -> ResultadoFerramenta:
    base = {"modelo": "iPhone 15", "capacidade": None, "cor": None}
    r = await amb.rodar("consultar_estoque", {**base, **entrada}, estado)
    assert not r.erro, r.conteudo
    return r


async def test_busca_completa_a_cor_mostra_a_opcao_e_nao_confirma() -> None:
    """Caso de 2026-12-15: "iphone 15 de 256gb" e so o Azul no estoque: mostra e pergunta."""
    amb = await criar_ambiente(ITENS_AZUL)
    r = await _consultar(amb, capacidade="256GB")
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert c["texto_pronto"] == TEXTO_AZUL
    assert c["opcao"]["sku"] == "N15-256-AZUL"
    assert "confirmar_item" in c["mensagem"] and "outra_opcao" in c["mensagem"]
    assert c["confirmado"] is False
    assert "sku_confirmado" not in c
    interesse = r.estado.ficha.interesse
    assert interesse.sku_estoque_confirmado is None
    assert interesse.cor is None  # a cor foi a busca que achou, nao o cliente que disse
    assert r.estado.opcao_unica_oferecida == "N15-256-AZUL"


async def test_aceite_confirma() -> None:
    amb = await criar_ambiente(ITENS_AZUL)
    oferta = await _consultar(amb, capacidade="256GB")
    r = await amb.rodar("confirmar_item", {"sku": "N15-256-AZUL"}, oferta.estado)
    assert not r.erro, r.conteudo
    interesse = r.estado.ficha.interesse
    assert interesse.sku_estoque_confirmado == "N15-256-AZUL"
    assert interesse.capacidade is not None and interesse.cor == "Azul"
    assert r.estado.opcao_unica_oferecida is None


async def test_recusa_lista_o_resto_do_modelo() -> None:
    amb = await criar_ambiente(
        [
            *ITENS_AZUL,
            item("N15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
            item("N15-512-PRETO", "iPhone 15", 512, "Preto", 6500),
        ]
    )
    oferta = await _consultar(amb, capacidade="256GB")
    assert oferta.conteudo["etapa"] == "opcao_unica"
    r = await _consultar(amb, oferta.estado, outra_opcao=True)
    c = r.conteudo
    assert c["etapa"] == "capacidades"
    assert [x["capacidade"] for x in c["capacidades"]] == ["128GB", "512GB"]
    assert "N15-256-AZUL" not in str(c)
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None
    assert r.estado.opcao_unica_oferecida is None


async def test_recusa_sem_outras_opcoes_traz_equivalentes() -> None:
    amb = await criar_ambiente(ITENS_AZUL)
    oferta = await _consultar(amb, capacidade="256GB")
    assert oferta.conteudo["etapa"] == "opcao_unica"
    r = await _consultar(amb, oferta.estado, outra_opcao=True)
    c = r.conteudo
    assert c["nao_tem"] is True
    modelos = [e["modelo"] for e in c["equivalentes"]]
    assert modelos and "iPhone 15" not in modelos  # outros modelos do mesmo nivel, nunca o recusado
    assert "única opção" in c["instrucao"]
    assert "etapa" not in c and "sku_confirmado" not in c
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None
    assert r.estado.opcao_unica_oferecida is None


async def test_recusa_nao_oferece_de_novo_as_unidades_iguais() -> None:
    """3 unidades da mesma opcao (outro SKU, mesma capacidade e cor) saem junto da recusada."""
    amb = await criar_ambiente(
        [
            item("N15-256-AZUL-A", "iPhone 15", 256, "Azul", 5000, qtd=1),
            item("N15-256-AZUL-B", "iPhone 15", 256, "Azul", 5000, qtd=1),
            item("N15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
        ]
    )
    oferta = await _consultar(amb, capacidade="256GB")
    r = await _consultar(amb, oferta.estado, outra_opcao=True)
    assert "AZUL" not in str(r.conteudo)
    assert r.conteudo["etapa"] == "opcao_unica"  # sobrou o 128GB Preto: a busca que completou
    assert r.conteudo["opcao"]["sku"] == "N15-128-PRETO"


async def test_modelo_capacidade_e_cor_ditos_confirma_direto() -> None:
    amb = await criar_ambiente(ITENS_AZUL)
    r = await _consultar(amb, capacidade="256GB", cor="azul")
    c = r.conteudo
    assert c["sku_confirmado"] == "N15-256-AZUL"
    assert "etapa" not in c
    assert r.estado.ficha.interesse.sku_estoque_confirmado == "N15-256-AZUL"
    assert r.estado.opcao_unica_oferecida is None


async def test_tanto_faz_na_cor_pergunta() -> None:
    amb = await criar_ambiente(
        [
            item("N15-256-AZUL", "iPhone 15", 256, "Azul", 5000),
            item("N15-256-ROSA", "iPhone 15", 256, "Rosa", 5200),
        ]
    )
    r = await _consultar(amb, capacidade="256GB", sem_preferencia=["cor"])
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert c["opcao"]["sku"] == "N15-256-ROSA"  # a mais cara, escolha do codigo
    # revisao do PR #486 (2026-12-16): com varias cores, "apenas esta opcao" seria falso; o
    # texto diz que o codigo separou uma e pergunta (decisao do dono)
    assert c["texto_pronto"] == (
        "Separei o iPhone 15 256GB Rosa (Novo) para você. Podemos prosseguir com essa opção?"
    )
    assert "apenas esta opção" not in c["texto_pronto"]
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None
    assert r.estado.opcao_unica_oferecida == "N15-256-ROSA"


async def test_tanto_faz_na_capacidade_e_na_cor_nao_diz_que_so_ha_uma() -> None:
    """Quatro aparelhos e "tanto faz" na capacidade e na cor: o codigo separa o mais caro, mas o
    texto nao pode dizer que so existe ele (revisao do PR #486, 2026-12-16)."""
    amb = await criar_ambiente(
        [
            item("N16-128-PRETO", "iPhone 16", 128, "Preto", 5000),
            item("N16-128-BRANCO", "iPhone 16", 128, "Branco", 5000),
            item("N16-128-ROSA", "iPhone 16", 128, "Rosa", 5000),
            item("N16-256-PRETO", "iPhone 16", 256, "Preto", 6000),
        ]
    )
    r = await _consultar(amb, modelo="iPhone 16", sem_preferencia=["armazenamento", "cor"])
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert c["opcao"]["sku"] == "N16-256-PRETO"
    assert c["texto_pronto"] == (
        "Separei o iPhone 16 256GB Preto (Novo) para você. Podemos prosseguir com essa opção?"
    )
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_novos_iguais_viram_uma_opcao() -> None:
    amb = await criar_ambiente(
        [item(f"N15-256-AZUL-{n}", "iPhone 15", 256, "Azul", 5000, qtd=1) for n in range(3)]
    )
    r = await _consultar(amb, capacidade="256GB")
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert c["texto_pronto"] == TEXTO_AZUL
    assert c["total_opcoes"] == 3
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_sem_capacidade_dita_o_cabecalho_nao_cita_capacidade() -> None:
    amb = await criar_ambiente(ITENS_AZUL)
    r = await _consultar(amb)
    assert r.conteudo["etapa"] == "opcao_unica"
    assert r.conteudo["texto_pronto"].startswith(
        "No momento tenho apenas esta opção do iPhone 15:\n• iPhone 15 256GB Azul (Novo)"
    )


async def test_seminovo_unico_mostra_a_bateria() -> None:
    amb = await criar_ambiente(
        [
            item(
                "S15-256-AZUL",
                "iPhone 15",
                256,
                "Azul",
                4300,
                condicao=Condicao.SEMINOVO,
                bateria=91,
            )
        ]
    )
    r = await _consultar(amb, capacidade="256GB")
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert "• iPhone 15 256GB Azul (Seminovo, bateria 91%)" in c["texto_pronto"]
    assert c["texto_pronto"].endswith("Podemos prosseguir com essa opção?")


async def test_condicao_dita_com_novo_e_seminovo_confirma_direto() -> None:
    """Capacidade, cor e condicao ditas: o cliente escolheu tudo, mesmo havendo novo e seminovo."""
    amb = await criar_ambiente(
        [
            item("N15-256-AZUL", "iPhone 15", 256, "Azul", 5000),
            item("S15-256-AZUL", "iPhone 15", 256, "Azul", 4300, condicao=Condicao.SEMINOVO),
        ]
    )
    r = await _consultar(amb, capacidade="256GB", cor="azul", condicao="novo")
    assert r.conteudo["sku_confirmado"] == "N15-256-AZUL"


async def test_tanto_faz_na_condicao_com_novo_e_seminovo_pergunta() -> None:
    """Novo e seminovo na configuracao e o cliente nao escolheu: o codigo separou um, pergunta."""
    amb = await criar_ambiente(
        [
            item("N15-256-AZUL", "iPhone 15", 256, "Azul", 5000),
            item("S15-256-AZUL", "iPhone 15", 256, "Azul", 4300, condicao=Condicao.SEMINOVO),
        ]
    )
    r = await _consultar(amb, capacidade="256GB", cor="azul", sem_preferencia=["condicao"])
    assert r.conteudo["etapa"] == "opcao_unica"
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_item_ja_confirmado_nao_pergunta_de_novo() -> None:
    amb = await criar_ambiente(ITENS_AZUL)
    oferta = await _consultar(amb, capacidade="256GB")
    confirmado = (await amb.rodar("confirmar_item", {"sku": "N15-256-AZUL"}, oferta.estado)).estado
    r = await _consultar(amb, confirmado, capacidade="256GB")
    assert r.conteudo["sku_confirmado"] == "N15-256-AZUL"
    assert r.estado.ficha.interesse.sku_estoque_confirmado == "N15-256-AZUL"


async def test_estado_antigo_le_sem_a_oferta() -> None:
    assert EstadoAtendimento.de_dict({}).opcao_unica_oferecida is None
    estado = EstadoAtendimento(opcao_unica_oferecida="X")
    assert EstadoAtendimento.de_dict(estado.para_dict()).opcao_unica_oferecida == "X"


async def test_preco_nao_sai_enquanto_a_opcao_oferecida_nao_foi_aceita() -> None:
    """Caso de 2026-12-15: o preco saiu junto da opcao. O aparelho so e do cliente depois do aceite,
    entao `consultar_preco` pergunta de novo "podemos prosseguir?" e nao traz valor nenhum."""
    amb = await criar_ambiente(ITENS_AZUL)
    oferta = await _consultar(amb, capacidade="256GB")
    entrada = {"modelo": "iPhone 15", "capacidade": "256GB", "condicao": "novo"}
    compra = {"data_prevista": "2026-12-05", "tipo_pagamento": "pix"}
    estado, _ = await amb.seq(oferta.estado, ("registrar_compra", compra))
    r = await amb.rodar("consultar_preco", entrada, estado)
    c = r.conteudo
    assert c["status"] == "bloqueado" and c["faltam"] == ["opcao"]
    assert c["proxima_pergunta"] == "Podemos prosseguir com essa opção?"
    assert "R$" not in str(c) and "preco_pix" not in c

    # depois do aceite o preco sai como sempre
    aceite = await amb.rodar("confirmar_item", {"sku": "N15-256-AZUL"}, estado)
    r = await amb.rodar("consultar_preco", entrada, aceite.estado)
    assert r.conteudo["status"] == "preco"


def test_estado_do_turno_manda_aceite_para_confirmar_item_e_recusa_para_outra_opcao() -> None:
    """Com a opcao mostrada e nao aceita, a PROXIMA PERGUNTA do turno seguinte nao manda listar
    etapas de novo: o sim do cliente vai para `confirmar_item` e o nao para `outra_opcao`."""
    from datetime import date

    from app.application.agente.prompt import mensagem_estado
    from app.domain.ficha import Ficha
    from app.domain.valores import Capacidade, ModeloAparelho

    ficha = Ficha.vazia().com_interesse(
        modelo=ModeloAparelho.de("iPhone 15"), capacidade=Capacidade(256)
    )

    def estado_do_turno(oferecida: bool) -> str:
        return mensagem_estado(
            ficha,
            hoje=date(2026, 12, 15),
            estoque_consultado=True,
            proposta_apresentada=False,
            desconto_liberado=None,
            handoff_solicitado=False,
            opcao_unica_oferecida=oferecida,
        )

    com_oferta = estado_do_turno(True)
    assert "confirmar_item" in com_oferta and "outra_opcao" in com_oferta
    assert "Mostre a próxima etapa" not in com_oferta
    assert "outra_opcao" not in estado_do_turno(False)


async def test_tanto_faz_na_bateria_com_varias_opcoes_nao_diz_que_so_ha_uma() -> None:
    """Dois seminovos e "tanto faz" na bateria: o codigo separa o de maior bateria, mas a loja tem
    os dois; "apenas esta opcao" seria falso (revisao do PR #486, rodada 2, 2026-12-16)."""
    amb = await criar_ambiente(
        [
            item("S128", "iPhone 15", 128, "Azul", 3000, condicao=Condicao.SEMINOVO, bateria=85),
            item("S256", "iPhone 15", 256, "Preto", 3500, condicao=Condicao.SEMINOVO, bateria=92),
        ]
    )
    r = await _consultar(amb, condicao="seminovo", sem_preferencia=["bateria"])
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert c["opcao"]["sku"] == "S256"
    assert c["texto_pronto"].startswith("Separei o iPhone 15 256GB Preto (Seminovo, bateria 92%)")
    assert "apenas esta opção" not in c["texto_pronto"]


async def test_tanto_faz_na_bateria_na_mesma_configuracao_nao_diz_que_so_ha_uma() -> None:
    """Dois seminovos iguais com baterias diferentes sao opcoes diferentes para o cliente."""
    amb = await criar_ambiente(
        [
            item("S1", "iPhone 15", 128, "Azul", 3000, condicao=Condicao.SEMINOVO, bateria=85),
            item("S2", "iPhone 15", 128, "Azul", 3200, condicao=Condicao.SEMINOVO, bateria=92),
        ]
    )
    r = await _consultar(amb, capacidade="128GB", condicao="seminovo", sem_preferencia=["bateria"])
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert "apenas esta opção" not in c["texto_pronto"]
    assert c["texto_pronto"].startswith("Separei o iPhone 15 128GB Azul (Seminovo, bateria 92%)")
