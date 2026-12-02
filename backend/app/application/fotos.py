"""Fotos do estoque (#127): porta de persistencia e casos de uso do painel.

O lojista sobe fotos por modelo + cor (o padrao) ou por SKU (foto real do seminovo), ate
`LIMITE_FOTOS_POR_ITEM` por destino. O arquivo vai para a `ArmazenamentoMidia`; aqui fica so a URL.
O agente le a lista pela mesma porta (`ferramentas/foto.py`) e escolhe com `domain.foto`.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID, uuid4

from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.midia import (
    ArmazenamentoMidia,
    MidiaGrandeDemais,
    TipoMidiaNaoSuportado,
    normalizar_tipo,
)
from app.domain.catalogo import normalizar_cor
from app.domain.foto import LIMITE_FOTOS_POR_ITEM, Foto, chave_destino
from app.domain.valores import ModeloAparelho

TIPOS_IMAGEM: frozenset[str] = frozenset({"image/jpeg", "image/png", "image/webp"})
MAX_MODELO = 200
MAX_COR = 100
MAX_SKU = 100


class RepositorioFotos(Protocol):
    """Fotos de aparelhos por modelo/cor/SKU, sempre de uma loja."""

    async def listar(self, loja_id: UUID) -> list[Foto]:
        """Todas as fotos da loja, em ordem estavel (modelo, cor, SKU, ordem)."""
        ...

    async def adicionar(
        self,
        loja_id: UUID,
        *,
        modelo: str,
        cor: str | None,
        sku: str | None,
        midia_url: str,
        ordem: int,
    ) -> Foto: ...

    async def remover(self, loja_id: UUID, foto_id: UUID) -> bool:
        """`False` se a foto nao existe nessa loja."""
        ...


class FotoNaoEncontrada(Exception):
    def __init__(self, foto_id: object) -> None:
        super().__init__(f"foto nao encontrada: {foto_id}")
        self.foto_id = foto_id


class RepositorioFotosEmMemoria:
    """Implementacao em memoria da porta (testes e demos)."""

    def __init__(self) -> None:
        self._fotos: dict[UUID, tuple[UUID, Foto]] = {}

    async def listar(self, loja_id: UUID) -> list[Foto]:
        da_loja = [f for dono, f in self._fotos.values() if dono == loja_id]
        return sorted(da_loja, key=lambda f: (f.modelo, f.cor or "", f.sku or "", f.ordem))

    async def adicionar(
        self,
        loja_id: UUID,
        *,
        modelo: str,
        cor: str | None,
        sku: str | None,
        midia_url: str,
        ordem: int,
    ) -> Foto:
        foto = Foto(id=uuid4(), modelo=modelo, cor=cor, sku=sku, midia_url=midia_url, ordem=ordem)
        self._fotos[foto.id] = (loja_id, foto)
        return foto

    async def remover(self, loja_id: UUID, foto_id: UUID) -> bool:
        achada = self._fotos.get(foto_id)
        if achada is None or achada[0] != loja_id:
            return False
        del self._fotos[foto_id]
        return True


def _tipo_real(dados: bytes) -> str | None:
    """Tipo da imagem pelos primeiros bytes (o Content-Type do envio e so o que o cliente diz)."""
    if dados.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if dados.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if dados[:4] == b"RIFF" and dados[8:12] == b"WEBP":
        return "image/webp"
    return None


def _limpar(valor: str | None, campo: str, limite: int, erros: list[ErroCampo]) -> str | None:
    texto = " ".join((valor or "").split())
    if len(texto) > limite:
        erros.append(ErroCampo(campo, f"Use no máximo {limite} caracteres."))
        return None
    return texto or None


class GerenciarFotos:
    """Enviar, listar e remover fotos do estoque de uma loja."""

    def __init__(
        self,
        repositorio: RepositorioFotos,
        armazenamento: ArmazenamentoMidia,
        *,
        base_midia: str,
        limite_bytes: int,
    ) -> None:
        self._repositorio = repositorio
        self._armazenamento = armazenamento
        self._base = base_midia.rstrip("/")
        self.limite_bytes = limite_bytes

    async def listar(self, loja_id: UUID) -> list[Foto]:
        return await self._repositorio.listar(loja_id)

    async def adicionar(
        self,
        loja_id: UUID,
        *,
        dados: bytes,
        content_type: str,
        modelo: str,
        cor: str | None,
        sku: str | None,
    ) -> Foto:
        erros: list[ErroCampo] = []
        modelo_limpo = _limpar(modelo, "modelo", MAX_MODELO, erros)
        cor_limpa = _limpar(cor, "cor", MAX_COR, erros)
        sku_limpo = _limpar(sku, "sku", MAX_SKU, erros)
        if erros or modelo_limpo is None:
            raise ErrosDeValidacao(erros or [ErroCampo("modelo", "Informe o modelo do aparelho.")])

        tipo = normalizar_tipo(content_type)
        if not dados:
            raise ErrosDeValidacao([ErroCampo("arquivo", "Arquivo vazio.")])
        if len(dados) > self.limite_bytes:
            raise MidiaGrandeDemais(self.limite_bytes)
        if tipo not in TIPOS_IMAGEM or _tipo_real(dados) != tipo:
            raise TipoMidiaNaoSuportado(tipo)

        modelo_canonico = ModeloAparelho.de(modelo_limpo).nome
        cor_canonica = (
            None
            if cor_limpa is None
            else normalizar_cor(cor_limpa, ModeloAparelho.de(modelo_limpo)).nome
        )
        destino = chave_destino(modelo_canonico, cor_canonica, sku_limpo)
        do_destino = [
            f
            for f in await self._repositorio.listar(loja_id)
            if chave_destino(f.modelo, f.cor, f.sku) == destino
        ]
        if len(do_destino) >= LIMITE_FOTOS_POR_ITEM:
            raise ErrosDeValidacao(
                [
                    ErroCampo(
                        "arquivo",
                        f"Este item já tem {LIMITE_FOTOS_POR_ITEM} fotos. "
                        "Remova uma antes de enviar outra.",
                    )
                ]
            )
        ordem = max((f.ordem for f in do_destino), default=-1) + 1
        nome = await self._armazenamento.salvar(dados, tipo)
        return await self._repositorio.adicionar(
            loja_id,
            modelo=modelo_canonico,
            cor=cor_canonica,
            sku=sku_limpo,
            midia_url=f"{self._base}/midias/{nome}",
            ordem=ordem,
        )

    async def remover(self, loja_id: UUID, foto_id: UUID) -> None:
        if not await self._repositorio.remover(loja_id, foto_id):
            raise FotoNaoEncontrada(foto_id)


__all__ = [
    "MAX_COR",
    "MAX_MODELO",
    "MAX_SKU",
    "TIPOS_IMAGEM",
    "FotoNaoEncontrada",
    "GerenciarFotos",
    "RepositorioFotos",
    "RepositorioFotosEmMemoria",
]
