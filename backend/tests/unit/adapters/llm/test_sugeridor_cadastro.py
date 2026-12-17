"""`SugeridorCadastroLLM` (spec 042, EQ-302): so FakeLLM, nunca chama API paga."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.adapters.outbound.llm.sugeridor_cadastro import SugeridorCadastroLLM
from app.application.llm import BlocoTexto, ChamadaFerramenta, ErroLLM, LLMIndisponivel
from app.domain.cadastro_erp import ItemCadastro, SugestaoCadastro
from app.domain.dinheiro import Dinheiro
from app.domain.estoque import Condicao
from app.domain.precos import PRECOS
from app.domain.valores import Capacidade
from app.infra.settings import Settings

IMEI = "356938035643809"
MARCAS = ["Apple", "Samsung", "Xiaomi"]


def _item(**campos: object) -> ItemCadastro:
    base: dict[str, object] = {
        "erp_produto_id": 7,
        "sku": "SKU-7",
        "tipo": "ANDROID",
        "acessorio": False,
        "peca": False,
        "servico": False,
        "disponibilidade": "DISPONIVEL.",
        "quantidade": 1,
        "preco": Dinheiro(Decimal("2500")),
        "modelo_texto": "GALAXY S23 256GB",
        "descricao": f"Galaxy S23 256 GB preto seminovo IMEI {IMEI}",
        "marca": None,
        "estado_texto": "SEMINOVO",
        "estado_id": None,
        "capacidade_texto": "256GB",
        "capacidade_id": None,
        "cor_texto": "Preto",
        "bateria_pct": None,
        "tem_imei": True,
    }
    base.update(campos)
    return ItemCadastro(**base)  # type: ignore[arg-type]


def _ferramenta(entrada: dict[str, object]) -> RespostaRoteirizada:
    return RespostaRoteirizada(
        chamadas=[ChamadaFerramenta(id="t1", nome="registrar_sugestao", entrada=entrada)]
    )


def _textos_enviados(llm: FakeLLM) -> str:
    chamada = llm.chamadas[0]
    partes = list(chamada.sistema)
    for m in chamada.mensagens:
        partes.extend(b.texto for b in m.blocos if isinstance(b, BlocoTexto))
    return "\n".join(partes)


async def _sugerir(
    llm: FakeLLM, item: ItemCadastro | None = None, marcas: Sequence[str] = MARCAS
) -> SugestaoCadastro | None:
    return await SugeridorCadastroLLM(llm).sugerir(item or _item(), marcas)


async def test_ferramenta_vira_sugestao_convertida() -> None:
    llm = FakeLLM(
        [
            _ferramenta(
                {
                    "modelo": "Galaxy S23",
                    "marca": "Samsung",
                    "capacidade_gb": 256,
                    "estado": "seminovo",
                    "cor": "Preto",
                }
            )
        ]
    )

    sugestao = await _sugerir(llm)

    assert sugestao == SugestaoCadastro(
        modelo="Galaxy S23",
        marca="Samsung",
        capacidade=Capacidade(256),
        condicao=Condicao.SEMINOVO,
        cor="Preto",
    )
    assert isinstance(sugestao.capacidade, Capacidade)


async def test_uma_chamada_com_a_ferramenta_e_limite_de_tokens() -> None:
    llm = FakeLLM([_ferramenta({"modelo": "Galaxy S23"})])

    await _sugerir(llm)

    assert len(llm.chamadas) == 1
    chamada = llm.chamadas[0]
    assert chamada.max_tokens == 200
    assert [f.nome for f in chamada.ferramentas] == ["registrar_sugestao"]
    propriedades = chamada.ferramentas[0].esquema_json["properties"]
    assert set(propriedades) == {"modelo", "marca", "capacidade_gb", "estado", "cor"}
    texto = _textos_enviados(llm)
    for marca in MARCAS:
        assert marca in texto
    assert "GALAXY S23 256GB" in texto


async def test_campos_ausentes_ou_nulos_ficam_none() -> None:
    llm = FakeLLM(
        [
            _ferramenta(
                {
                    "modelo": "Galaxy S23",
                    "marca": None,
                    "capacidade_gb": None,
                    "estado": None,
                    "cor": None,
                }
            )
        ]
    )

    sugestao = await _sugerir(llm)

    assert sugestao == SugestaoCadastro("Galaxy S23", None, None, None, None)


async def test_estado_e_capacidade_invalidos_viram_none_no_campo() -> None:
    llm = FakeLLM(
        [
            _ferramenta(
                {
                    "modelo": "Galaxy S23",
                    "marca": "Samsung",
                    "capacidade_gb": -5,
                    "estado": "usado",
                    "cor": "Preto",
                }
            )
        ]
    )

    sugestao = await _sugerir(llm)

    assert sugestao == SugestaoCadastro("Galaxy S23", "Samsung", None, None, "Preto")


@pytest.mark.parametrize("capacidade", ["256", 256.5, True, "abc", []])
async def test_capacidade_de_tipo_estranho_vira_none(capacidade: object) -> None:
    llm = FakeLLM([_ferramenta({"modelo": "X", "capacidade_gb": capacidade})])

    sugestao = await _sugerir(llm)

    assert sugestao is not None
    if capacidade == "256":
        assert sugestao.capacidade == Capacidade(256)
    else:
        assert sugestao.capacidade is None


@pytest.mark.parametrize("modelo", ["", "   ", None, 12])
async def test_modelo_vazio_ou_invalido_devolve_none(modelo: object) -> None:
    llm = FakeLLM([_ferramenta({"modelo": modelo, "marca": "Samsung"})])

    assert await _sugerir(llm) is None


async def test_json_no_texto_quando_nao_ha_chamada() -> None:
    texto = (
        '{"modelo": "Galaxy S23", "marca": "Samsung", "capacidade_gb": 256, '
        '"estado": "novo", "cor": null}'
    )
    llm = FakeLLM([RespostaRoteirizada(texto=texto)])

    sugestao = await _sugerir(llm)

    assert sugestao == SugestaoCadastro(
        "Galaxy S23", "Samsung", Capacidade(256), Condicao.NOVO, None
    )


async def test_json_em_bloco_de_codigo() -> None:
    texto = 'Segue:\n```json\n{"modelo": "iPhone 13", "marca": "Apple", "capacidade_gb": 128}\n```'
    llm = FakeLLM([RespostaRoteirizada(texto=texto)])

    sugestao = await _sugerir(llm)

    assert sugestao == SugestaoCadastro("iPhone 13", "Apple", Capacidade(128), None, None)


async def test_json_no_meio_de_texto() -> None:
    texto = 'Acho que e este: {"modelo": "iPhone 13"} fim.'
    llm = FakeLLM([RespostaRoteirizada(texto=texto)])

    sugestao = await _sugerir(llm)

    assert sugestao == SugestaoCadastro("iPhone 13", None, None, None, None)


@pytest.mark.parametrize(
    "texto", ["nao sei dizer", "", "{quebrado", "[1, 2]", '{"marca": "Apple"}']
)
async def test_texto_solto_ou_sem_modelo_devolve_none(texto: str) -> None:
    llm = FakeLLM([RespostaRoteirizada(texto=texto)])

    assert await _sugerir(llm) is None


async def test_chamada_de_outra_ferramenta_e_ignorada() -> None:
    llm = FakeLLM(
        [
            RespostaRoteirizada(
                chamadas=[ChamadaFerramenta(id="t1", nome="outra", entrada={"modelo": "X"})]
            )
        ]
    )

    assert await _sugerir(llm) is None


async def test_nao_envia_imei_nem_numeros_longos() -> None:
    item = _item(
        modelo_texto="GALAXY S23 12345678901",
        descricao=f"Galaxy S23 IMEI {IMEI} / serie 35-693803-564380-9",
        cor_texto="Preto 99887766",
    )
    llm = FakeLLM([_ferramenta({"modelo": "Galaxy S23"})])

    await _sugerir(llm, item)

    texto = _textos_enviados(llm)
    assert IMEI not in texto
    assert "12345678901" not in texto
    assert "99887766" not in texto
    assert "693803" not in texto
    assert "Galaxy S23" in texto


async def test_preserva_numeros_curtos_do_aparelho() -> None:
    item = _item(modelo_texto="IPHONE 13 PRO MAX 128GB", descricao="iPhone 13 Pro Max 2021 bat 91%")
    llm = FakeLLM([_ferramenta({"modelo": "iPhone 13 Pro Max"})])

    await _sugerir(llm, item)

    texto = _textos_enviados(llm)
    assert "13 PRO MAX 128GB" in texto
    assert "2021" in texto


async def test_nao_envia_preco_nem_sku() -> None:
    llm = FakeLLM([_ferramenta({"modelo": "Galaxy S23"})])

    await _sugerir(llm)

    texto = _textos_enviados(llm)
    assert "SKU-7" not in texto
    assert "2500" not in texto


async def test_erro_do_llm_sobe() -> None:
    llm = FakeLLM([RespostaRoteirizada(erro=LLMIndisponivel("fora do ar"))])

    with pytest.raises(ErroLLM):
        await _sugerir(llm)


def test_modelo_padrao_do_cadastro_e_o_da_conversa_e_tem_preco() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.cadastro_erp_modelo == ""  # vazio = o modelo da conversa (EQ-426)
    assert settings.llm_model in PRECOS
