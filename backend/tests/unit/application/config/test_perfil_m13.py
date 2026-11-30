"""Perfil da loja do M13: campos novos com padrao e validacao por campo."""

import pytest

from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.memoria import criar_casos_em_memoria
from app.application.config.modelos import ErrosDeValidacao, PerfilLoja
from app.application.config.validacao import validar_perfil


def perfil(**campos: object) -> PerfilLoja:
    base: dict[str, object] = {
        "nome_exibicao": "Loja Centro",
        "tom_de_voz": "Direto",
        "endereco": "Rua A, 10",
        "horarios": {"seg-sex": "09:00-18:00"},
        "whatsapp_contato": "5511999990000",
    }
    base.update(campos)
    return PerfilLoja(**base)  # type: ignore[arg-type]


def caminhos(exc: pytest.ExceptionInfo[ErrosDeValidacao]) -> set[str]:
    return {e.caminho for e in exc.value.erros}


def test_campos_novos_tem_padrao() -> None:
    p = perfil()
    assert p.garantia is None
    assert p.entrega_motoboy is False
    assert p.entrega_observacao is None
    assert p.nome_atendente is None
    assert p.papel_atendente is None
    assert p.comandos_cliente_ativos is True
    assert p.programa_indicacao is None


def test_perfil_completo_e_valido() -> None:
    validar_perfil(
        perfil(
            garantia="12 meses de garantia da loja",
            entrega_motoboy=True,
            entrega_observacao="Taxa por região",
            nome_atendente="Duda",
            papel_atendente="consultora de vendas",
            comandos_cliente_ativos=False,
            programa_indicacao="R$ 50 de desconto para quem indicar",
        )
    )


@pytest.mark.parametrize(
    ("campo", "limite"),
    [
        ("garantia", 500),
        ("entrega_observacao", 300),
        ("nome_atendente", 60),
        ("papel_atendente", 60),
        ("programa_indicacao", 500),
    ],
)
def test_texto_longo_demais_e_recusado_no_campo(campo: str, limite: int) -> None:
    validar_perfil(perfil(**{campo: "a" * limite}))
    with pytest.raises(ErrosDeValidacao) as exc:
        validar_perfil(perfil(**{campo: "a" * (limite + 1)}))
    assert caminhos(exc) == {campo}


async def test_atualizar_normaliza_texto_em_branco_para_none() -> None:
    casos: CasosDeUsoConfig = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    salvo = await casos.atualizar_perfil(
        loja, perfil(garantia="   ", nome_atendente="  Duda  ", papel_atendente="")
    )
    assert salvo.garantia is None
    assert salvo.papel_atendente is None
    assert salvo.nome_atendente == "Duda"
    assert await casos.obter_perfil(loja) == salvo


async def test_atualizar_perfil_com_nome_longo_levanta_erro_no_campo() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_perfil(loja, perfil(nome_atendente="x" * 61))
    assert caminhos(exc) == {"nome_atendente"}
