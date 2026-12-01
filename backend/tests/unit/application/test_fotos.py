"""Casos de uso das fotos do estoque: enviar (ate 3 por item), listar e remover."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao
from app.application.fotos import (
    FotoNaoEncontrada,
    GerenciarFotos,
    RepositorioFotosEmMemoria,
)
from app.application.midia import ConteudoMidia, MidiaGrandeDemais, TipoMidiaNaoSuportado

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 20


class ArmazenamentoFalso:
    def __init__(self) -> None:
        self.arquivos: dict[str, ConteudoMidia] = {}

    async def salvar(self, dados: bytes, tipo_mime: str) -> str:
        nome = f"{uuid4().hex}.jpg"
        self.arquivos[nome] = ConteudoMidia(dados, tipo_mime)
        return nome

    async def ler(self, nome: str) -> ConteudoMidia | None:
        return self.arquivos.get(nome)


@pytest.fixture
def loja() -> UUID:
    return uuid4()


@pytest.fixture
def armazenamento() -> ArmazenamentoFalso:
    return ArmazenamentoFalso()


@pytest.fixture
def casos(armazenamento: ArmazenamentoFalso) -> GerenciarFotos:
    return GerenciarFotos(
        RepositorioFotosEmMemoria(),
        armazenamento,
        base_midia="http://api.local/",
        limite_bytes=1024,
    )


async def test_adiciona_e_lista_com_a_url_publica(casos: GerenciarFotos, loja: UUID) -> None:
    foto = await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iphone16", cor="preto", sku=None
    )
    assert foto.midia_url.startswith("http://api.local/midias/")
    assert foto.modelo == "iPhone 16"
    assert foto.cor == "Black"
    assert foto.sku is None
    assert await casos.listar(loja) == [foto]


async def test_cor_desconhecida_fica_como_veio(casos: GerenciarFotos, loja: UUID) -> None:
    foto = await casos.adicionar(
        loja, dados=PNG, content_type="image/png", modelo="Galaxy S24", cor=" Cor Nova ", sku=None
    )
    assert foto.cor == "Cor Nova"


@pytest.mark.parametrize(("dados", "tipo"), [(PNG, "image/png"), (WEBP, "image/webp")])
async def test_aceita_png_e_webp(
    casos: GerenciarFotos, loja: UUID, dados: bytes, tipo: str
) -> None:
    await casos.adicionar(
        loja, dados=dados, content_type=tipo, modelo="iPhone 16", cor=None, sku=None
    )


async def test_ate_tres_por_item_a_quarta_e_recusada(casos: GerenciarFotos, loja: UUID) -> None:
    for _ in range(3):
        await casos.adicionar(
            loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor="Preto", sku=None
        )
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.adicionar(
            loja, dados=JPEG, content_type="image/jpeg", modelo="iphone16", cor="black", sku=None
        )
    assert exc.value.erros[0].caminho == "arquivo"
    assert "3 fotos" in exc.value.erros[0].mensagem
    # outro item (outra cor, ou o SKU) nao e afetado
    await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor="Azul", sku=None
    )
    await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor="Preto", sku="IP16-1"
    )


async def test_as_fotos_novas_ganham_ordem_crescente(casos: GerenciarFotos, loja: UUID) -> None:
    a = await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor=None, sku=None
    )
    b = await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor=None, sku=None
    )
    assert (a.ordem, b.ordem) == (0, 1)
    await casos.remover(loja, a.id)
    c = await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor=None, sku=None
    )
    assert c.ordem == 2


@pytest.mark.parametrize(
    ("modelo", "cor", "sku", "campo"),
    [
        ("  ", None, None, "modelo"),
        ("x" * 201, None, None, "modelo"),
        ("iPhone 16", "c" * 101, None, "cor"),
        ("iPhone 16", None, "s" * 101, "sku"),
    ],
)
async def test_campos_invalidos_viram_422(
    casos: GerenciarFotos, loja: UUID, modelo: str, cor: str | None, sku: str | None, campo: str
) -> None:
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.adicionar(
            loja, dados=JPEG, content_type="image/jpeg", modelo=modelo, cor=cor, sku=sku
        )
    assert exc.value.erros[0].caminho == campo


async def test_so_aceita_imagem(casos: GerenciarFotos, loja: UUID) -> None:
    with pytest.raises(TipoMidiaNaoSuportado):
        await casos.adicionar(
            loja, dados=b"x" * 20, content_type="audio/ogg", modelo="iPhone 16", cor=None, sku=None
        )


async def test_conteudo_que_nao_e_imagem_e_recusado(casos: GerenciarFotos, loja: UUID) -> None:
    with pytest.raises(TipoMidiaNaoSuportado):
        await casos.adicionar(
            loja,
            dados=b"<script>alert(1)</script>",
            content_type="image/jpeg",
            modelo="iPhone 16",
            cor=None,
            sku=None,
        )


async def test_arquivo_vazio_e_grande_demais(casos: GerenciarFotos, loja: UUID) -> None:
    with pytest.raises(ErrosDeValidacao):
        await casos.adicionar(
            loja, dados=b"", content_type="image/jpeg", modelo="iPhone 16", cor=None, sku=None
        )
    with pytest.raises(MidiaGrandeDemais):
        await casos.adicionar(
            loja,
            dados=JPEG + b"0" * 1100,
            content_type="image/jpeg",
            modelo="iPhone 16",
            cor=None,
            sku=None,
        )


async def test_remove_so_da_propria_loja(casos: GerenciarFotos, loja: UUID) -> None:
    foto = await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor=None, sku=None
    )
    with pytest.raises(FotoNaoEncontrada):
        await casos.remover(uuid4(), foto.id)
    with pytest.raises(FotoNaoEncontrada):
        await casos.remover(loja, uuid4())
    await casos.remover(loja, foto.id)
    assert await casos.listar(loja) == []


async def test_lista_so_da_propria_loja(casos: GerenciarFotos, loja: UUID) -> None:
    await casos.adicionar(
        loja, dados=JPEG, content_type="image/jpeg", modelo="iPhone 16", cor=None, sku=None
    )
    assert await casos.listar(uuid4()) == []
