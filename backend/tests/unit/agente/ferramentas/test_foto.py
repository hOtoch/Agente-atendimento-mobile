"""Ferramenta `enviar_foto`: foto do aparelho escolhido, antes do preco, uma vez por item."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.texto_resposta import tem_campo_vazio_no_texto
from app.application.fotos import RepositorioFotosEmMemoria
from app.domain.estoque import ItemEstoque
from app.domain.ficha import Ficha
from app.domain.valores import ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    INTERESSE_16,
    Ambiente,
    criar_ambiente,
    item,
)

SKU = "IP16-128-PRETO"


class Canal:
    def __init__(self, falha: bool = False) -> None:
        self.enviadas: list[str] = []
        self._falha = falha

    async def __call__(self, midia_url: str) -> None:
        if self._falha:
            raise RuntimeError("canal fora do ar")
        self.enviadas.append(midia_url)


async def _amb(
    *, canal: Canal | None = None, repo: RepositorioFotosEmMemoria | None = None
) -> tuple[Ambiente, Canal, RepositorioFotosEmMemoria]:
    amb = await criar_ambiente()
    canal = canal or Canal()
    repo = repo or RepositorioFotosEmMemoria()
    amb.ctx = replace(amb.ctx, enviar_imagem=canal, fotos=repo)
    return amb, canal, repo


async def _foto(
    repo: RepositorioFotosEmMemoria,
    loja: UUID,
    url: str,
    modelo: str = "iPhone 16",
    cor: str | None = None,
    sku: str | None = None,
) -> None:
    await repo.adicionar(loja, modelo=modelo, cor=cor, sku=sku, midia_url=url, ordem=0)


async def _confirmado(amb: Ambiente, sku: str = SKU) -> EstadoAtendimento:
    r = await amb.rodar("confirmar_item", {"sku": sku}, EstadoAtendimento())
    assert not r.erro, r.conteudo
    return r.estado


def test_definicao_nao_estrita_e_no_catalogo() -> None:
    defs = {d.nome: d for d in CatalogoFerramentas().definicoes()}
    d = defs["enviar_foto"]
    assert d.estrita is False
    assert set(d.esquema_json["properties"]) == {"sku"}
    assert d.esquema_json["required"] == ["sku"]


async def test_envia_a_foto_do_item_confirmado_e_marca_no_estado() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")
    await _foto(repo, amb.loja_id, "http://x/cor.jpg", cor="Preto")
    estado = await _confirmado(amb)

    r = await amb.rodar("enviar_foto", {"sku": SKU}, estado)

    assert not r.erro, r.conteudo
    assert canal.enviadas == ["http://x/cor.jpg"]
    assert r.conteudo["enviada"] is True
    assert r.estado.fotos_enviadas == (SKU,)


async def test_antes_do_item_escolhido_e_recusado_e_nada_sai() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")

    r = await amb.rodar("enviar_foto", {"sku": SKU}, EstadoAtendimento())

    assert r.erro
    assert canal.enviadas == []
    assert r.estado.fotos_enviadas == ()


async def test_so_com_o_modelo_e_a_capacidade_e_recusado() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")
    so_o_modelo_e_a_capacidade = {**INTERESSE_16, "cor": None}
    r = await amb.rodar("registrar_interesse", so_o_modelo_e_a_capacidade, EstadoAtendimento())
    assert not r.erro

    r = await amb.rodar("enviar_foto", {"sku": SKU}, r.estado)

    assert r.erro
    assert canal.enviadas == []


async def test_capacidade_e_cor_escolhidas_bastam_sem_confirmar_o_item() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/cor.jpg", cor="Preto")
    r = await amb.rodar(
        "registrar_interesse", {**INTERESSE_16, "cor": "Preto"}, EstadoAtendimento()
    )
    assert not r.erro

    r = await amb.rodar("enviar_foto", {"sku": SKU}, r.estado)

    assert not r.erro, r.conteudo
    assert canal.enviadas == ["http://x/cor.jpg"]


async def test_capacidade_e_cor_de_outro_item_nao_liberam_este() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")
    r = await amb.rodar(
        "registrar_interesse", {**INTERESSE_16, "cor": "Branco"}, EstadoAtendimento()
    )
    r = await amb.rodar("enviar_foto", {"sku": SKU}, r.estado)
    assert r.erro
    assert canal.enviadas == []


async def test_sku_de_outro_item_que_nao_o_confirmado_e_recusado() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/ip15.jpg", modelo="iPhone 15")
    estado = await _confirmado(amb)

    r = await amb.rodar("enviar_foto", {"sku": "IP15-128-ROSA"}, estado)

    assert r.erro
    assert canal.enviadas == []


async def test_sku_que_nao_existe_e_erro() -> None:
    amb, canal, _ = await _amb()
    estado = await _confirmado(amb)
    r = await amb.rodar("enviar_foto", {"sku": "NAO-EXISTE"}, estado)
    assert r.erro
    assert canal.enviadas == []


async def test_segunda_vez_no_mesmo_item_nao_reenvia() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")
    estado = await _confirmado(amb)
    r1 = await amb.rodar("enviar_foto", {"sku": SKU}, estado)

    r2 = await amb.rodar("enviar_foto", {"sku": SKU}, r1.estado)

    assert not r2.erro
    assert r2.conteudo["enviada"] is False
    assert r2.conteudo["ja_enviada"] is True
    assert canal.enviadas == ["http://x/modelo.jpg"]
    assert r2.estado.fotos_enviadas == (SKU,)


async def test_outro_item_na_mesma_conversa_envia_de_novo() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/16.jpg")
    await _foto(repo, amb.loja_id, "http://x/15.jpg", modelo="iPhone 15")
    estado = await _confirmado(amb)
    r1 = await amb.rodar("enviar_foto", {"sku": SKU}, estado)
    r2 = await amb.rodar("confirmar_item", {"sku": "IP15-128-ROSA"}, r1.estado)

    r3 = await amb.rodar("enviar_foto", {"sku": "IP15-128-ROSA"}, r2.estado)

    assert r3.conteudo["enviada"] is True
    assert canal.enviadas == ["http://x/16.jpg", "http://x/15.jpg"]
    assert r3.estado.fotos_enviadas == (SKU, "IP15-128-ROSA")


async def test_sem_foto_cadastrada_segue_sem_erro_e_sem_frase_de_campo_vazio() -> None:
    amb, canal, _ = await _amb()
    estado = await _confirmado(amb)

    r = await amb.rodar("enviar_foto", {"sku": SKU}, estado)

    assert not r.erro
    assert r.conteudo["enviada"] is False
    assert "ja_enviada" not in r.conteudo
    assert canal.enviadas == []
    assert r.estado.fotos_enviadas == ()
    for v in r.conteudo.values():
        if isinstance(v, str):
            assert not tem_campo_vazio_no_texto(v), v


async def test_foto_de_outra_loja_nao_vaza() -> None:
    amb, canal, repo = await _amb()
    outra = (await criar_ambiente()).loja_id
    await _foto(repo, outra, "http://x/de-outra-loja.jpg")
    estado = await _confirmado(amb)
    r = await amb.rodar("enviar_foto", {"sku": SKU}, estado)
    assert r.conteudo["enviada"] is False
    assert canal.enviadas == []


async def test_foto_do_sku_vence_a_do_modelo() -> None:
    amb, canal, repo = await _amb()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")
    await _foto(repo, amb.loja_id, "http://x/real.jpg", sku=SKU)
    estado = await _confirmado(amb)
    await amb.rodar("enviar_foto", {"sku": SKU}, estado)
    assert canal.enviadas == ["http://x/real.jpg"]


async def test_falha_no_canal_nao_derruba_a_conversa_nem_marca_como_enviada() -> None:
    amb, canal, repo = await _amb(canal=Canal(falha=True))
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg")
    estado = await _confirmado(amb)

    r = await amb.rodar("enviar_foto", {"sku": SKU}, estado)

    assert not r.erro
    assert r.conteudo["enviada"] is False
    assert r.estado.fotos_enviadas == ()


async def test_fora_de_uma_conversa_nao_envia() -> None:
    amb = await criar_ambiente()
    estado = await _confirmado(amb)
    r = await amb.rodar("enviar_foto", {"sku": SKU}, estado)
    assert not r.erro
    assert r.conteudo["enviada"] is False


@pytest.mark.parametrize("entrada", [{}, {"sku": None}, {"sku": "  "}, {"sku": 5}])
async def test_sku_obrigatorio_e_texto(entrada: dict[str, Any]) -> None:
    amb, _, _ = await _amb()
    r = await amb.rodar("enviar_foto", entrada, EstadoAtendimento())
    assert r.erro


async def test_sem_foto_so_diz_que_nao_ha_foto_e_nao_manda_elogiar() -> None:
    amb, _, _ = await _amb()
    estado = await _confirmado(amb)

    r = await amb.rodar("enviar_foto", {"sku": SKU}, estado)

    passo = r.conteudo["proximo_passo"].lower()
    assert r.conteudo["enviada"] is False
    assert "não há foto" in passo and "não invente atributo" in passo
    assert "elogio" not in passo  # o elogio e estilo do prompt, nao ordem da ferramenta (spec 052)


async def test_confirmar_item_nao_manda_elogiar_e_continua_chamando_a_foto() -> None:
    amb, _, _ = await _amb()

    r = await amb.rodar("confirmar_item", {"sku": SKU}, EstadoAtendimento())

    passo = r.conteudo["proximo_passo"].lower()
    assert "elogio" not in passo and "enviar_foto" in passo
    assert "não invente atributo" in passo


async def test_confirmar_item_grava_o_aparelho_elogiado() -> None:
    """Spec 026: a ferramenta marca o aparelho; o turno seguinte avisa a IA de que ja elogiou."""
    amb, _, _ = await _amb()

    r = await amb.rodar("confirmar_item", {"sku": SKU}, EstadoAtendimento())

    assert r.estado.elogiado == "iPhone 16|128GB"


async def test_confirmar_item_com_erro_nao_grava_elogio() -> None:
    amb, _, _ = await _amb()

    r = await amb.rodar("confirmar_item", {"sku": "NAO-EXISTE"}, EstadoAtendimento())

    assert r.erro is True and r.estado.elogiado is None


# --- foto pedida antes da escolha (spec 015, T5) -------------------------------------------
# Caso real de 2026-12-07 (simulador, loja demo): o cliente viu as cores do iPhone 16 Pro Max e
# perguntou "Tem foto do desert?"; a ferramenta so aceitava o item ja escolhido (modelo +
# capacidade + cor), a IA nao pode chamar e ignorou o pedido (resposta 10 do caso).

SKU_DESERT = "IP16PM-256-DESERT"
SKU_GOLD = "IP16PM-256-GOLD"
PRO_MAX = "iPhone 16 Pro Max"


def _itens_pro_max() -> list[ItemEstoque]:
    return [
        item(SKU_DESERT, PRO_MAX, 256, "Desert Titanium", 5000),
        item(SKU_GOLD, PRO_MAX, 256, "Gold", 5000),
        item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
    ]


async def _amb_pro_max(
    fala: str | None = "Tem foto do desert?", *, consultado: bool = True
) -> tuple[Ambiente, Canal, RepositorioFotosEmMemoria, EstadoAtendimento]:
    amb = await criar_ambiente(_itens_pro_max())
    canal, repo = Canal(), RepositorioFotosEmMemoria()
    amb.ctx = replace(amb.ctx, enviar_imagem=canal, fotos=repo, fala_do_cliente=fala)
    estado = EstadoAtendimento(
        ficha=Ficha.vazia().com_interesse(modelo=ModeloAparelho.de(PRO_MAX)),
        estoque_consultado=consultado,
    )
    return amb, canal, repo, estado


async def test_caso_real_2026_12_07_foto_pedida_antes_da_escolha_e_enviada() -> None:
    amb, canal, repo, estado = await _amb_pro_max()
    await _foto(repo, amb.loja_id, "http://x/desert.jpg", modelo=PRO_MAX, cor="Desert Titanium")
    await _foto(repo, amb.loja_id, "http://x/gold.jpg", modelo=PRO_MAX, cor="Gold")

    r = await amb.rodar("enviar_foto", {"sku": SKU_DESERT}, estado)

    assert not r.erro, r.conteudo
    assert r.conteudo["enviada"] is True
    assert canal.enviadas == ["http://x/desert.jpg"]
    assert r.estado.fotos_enviadas == (SKU_DESERT,)


async def test_pedido_de_foto_sem_foto_da_cor_nao_manda_foto_de_outra_cor_nem_a_do_modelo() -> None:
    amb, canal, repo, estado = await _amb_pro_max()
    await _foto(repo, amb.loja_id, "http://x/modelo.jpg", modelo=PRO_MAX)  # so do modelo
    await _foto(repo, amb.loja_id, "http://x/gold.jpg", modelo=PRO_MAX, cor="Gold")

    r = await amb.rodar("enviar_foto", {"sku": SKU_DESERT}, estado)

    assert not r.erro
    assert r.conteudo["enviada"] is False
    assert canal.enviadas == []
    assert r.estado.fotos_enviadas == ()
    passo = r.conteudo["proximo_passo"].lower()
    assert "não tem foto dessa cor" in passo
    assert "elogio" not in passo  # nao e hora de aprovar escolha: o cliente so pediu a foto


async def test_pedido_de_foto_vale_uma_vez_por_sku() -> None:
    amb, canal, repo, estado = await _amb_pro_max()
    await _foto(repo, amb.loja_id, "http://x/desert.jpg", modelo=PRO_MAX, cor="Desert Titanium")
    r1 = await amb.rodar("enviar_foto", {"sku": SKU_DESERT}, estado)

    r2 = await amb.rodar("enviar_foto", {"sku": SKU_DESERT}, r1.estado)

    assert r2.conteudo["enviada"] is False and r2.conteudo["ja_enviada"] is True
    assert canal.enviadas == ["http://x/desert.jpg"]


async def test_sem_pedido_de_foto_o_item_so_oferecido_continua_recusado() -> None:
    amb, canal, repo, estado = await _amb_pro_max(fala="Gostei do desert")
    await _foto(repo, amb.loja_id, "http://x/desert.jpg", modelo=PRO_MAX, cor="Desert Titanium")

    r = await amb.rodar("enviar_foto", {"sku": SKU_DESERT}, estado)

    assert r.erro
    assert canal.enviadas == []


async def test_pedido_de_foto_sem_consultar_o_estoque_e_recusado() -> None:
    amb, canal, repo, estado = await _amb_pro_max(consultado=False)
    await _foto(repo, amb.loja_id, "http://x/desert.jpg", modelo=PRO_MAX, cor="Desert Titanium")

    r = await amb.rodar("enviar_foto", {"sku": SKU_DESERT}, estado)

    assert r.erro
    assert canal.enviadas == []


async def test_pedido_de_foto_de_modelo_fora_do_interesse_e_recusado() -> None:
    amb, canal, repo, estado = await _amb_pro_max(fala="Tem foto do 15 rosa?")
    await _foto(repo, amb.loja_id, "http://x/15.jpg", modelo="iPhone 15", cor="Rosa")

    r = await amb.rodar("enviar_foto", {"sku": "IP15-128-ROSA"}, estado)

    assert r.erro
    assert canal.enviadas == []


async def test_pedido_de_foto_com_sku_inexistente_e_erro() -> None:
    amb, canal, _, estado = await _amb_pro_max()
    r = await amb.rodar("enviar_foto", {"sku": "NAO-EXISTE"}, estado)
    assert r.erro
    assert canal.enviadas == []
