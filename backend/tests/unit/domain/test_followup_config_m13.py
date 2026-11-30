"""ConfigFollowup do M13: textos das etapas, antecedencia do recontato e padroes novos."""

import pytest

from app.domain.followup import ConfigFollowup, ConfigFollowupInvalida


def test_campos_novos_tem_padrao() -> None:
    c = ConfigFollowup()
    assert c.textos_etapas is None
    assert c.recontato_antecedencia_dias == 2


def test_lojas_novas_nascem_com_48h_e_3_tentativas() -> None:
    for c in (ConfigFollowup(), ConfigFollowup.padrao()):
        assert (c.intervalo_horas, c.max_tentativas) == (48, 3)


def test_textos_das_etapas_ficam_imutaveis() -> None:
    c = ConfigFollowup(textos_etapas={"reabordagem": "Oi, tudo bem?"})
    assert c.textos_etapas == {"reabordagem": "Oi, tudo bem?"}
    with pytest.raises(TypeError):
        c.textos_etapas["encerramento"] = "x"  # type: ignore[index]


@pytest.mark.parametrize("dias", [0, 2, 30])
def test_antecedencia_valida(dias: int) -> None:
    assert ConfigFollowup(recontato_antecedencia_dias=dias).recontato_antecedencia_dias == dias


@pytest.mark.parametrize("dias", [-1, 31])
def test_antecedencia_fora_do_intervalo_e_recusada(dias: int) -> None:
    with pytest.raises(ConfigFollowupInvalida) as exc:
        ConfigFollowup(recontato_antecedencia_dias=dias)
    assert exc.value.campo == "recontato_antecedencia_dias"


def test_etapa_de_texto_desconhecida_e_recusada() -> None:
    with pytest.raises(ConfigFollowupInvalida) as exc:
        ConfigFollowup(textos_etapas={"venda": "x"})
    assert exc.value.campo == "textos_etapas.venda"


def test_texto_longo_demais_ou_em_branco_e_recusado() -> None:
    with pytest.raises(ConfigFollowupInvalida) as exc:
        ConfigFollowup(textos_etapas={"preocupacao": "a" * 501})
    assert exc.value.campo == "textos_etapas.preocupacao"
    with pytest.raises(ConfigFollowupInvalida) as exc:
        ConfigFollowup(textos_etapas={"encerramento": "   "})
    assert exc.value.campo == "textos_etapas.encerramento"
    ConfigFollowup(textos_etapas={"encerramento": "a" * 500})
