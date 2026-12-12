"""Midia que a IA nao abre (spec 031, T2): marcador gravado e acao decidida pelo dominio."""

from __future__ import annotations

import pytest

from app.domain.metricas import MotivoHandoff, classificar_motivo_handoff
from app.domain.midia import AcaoMidia, TipoNaoSuportado, ler_marcador, marcador, nome_do_tipo

_QUE_VAO_AO_VENDEDOR = (
    TipoNaoSuportado.VIDEO,
    TipoNaoSuportado.LOCALIZACAO,
    TipoNaoSuportado.CONTATO,
)
_SO_NA_PRIMEIRA = (TipoNaoSuportado.FIGURINHA, TipoNaoSuportado.REACAO)


def test_marcador_do_video() -> None:
    assert marcador(TipoNaoSuportado.VIDEO) == "[cliente enviou um vídeo]"


@pytest.mark.parametrize("tipo", list(TipoNaoSuportado))
def test_marcador_e_lido_de_volta(tipo: TipoNaoSuportado) -> None:
    assert ler_marcador(marcador(tipo)) is tipo


@pytest.mark.parametrize(
    "texto", ["", "oi", "mandei um vídeo", "[documento recebido: a.pdf]", "[cliente enviou algo]"]
)
def test_texto_comum_nao_e_marcador(texto: str) -> None:
    assert ler_marcador(texto) is None


def test_marcador_aceita_espaco_nas_pontas() -> None:
    assert ler_marcador("  [cliente enviou um vídeo]\n") is TipoNaoSuportado.VIDEO


@pytest.mark.parametrize("tipo", _QUE_VAO_AO_VENDEDOR)
@pytest.mark.parametrize("primeira", [True, False])
def test_acao_com_a_ia_transfere(tipo: TipoNaoSuportado, primeira: bool) -> None:
    assert acao_(tipo, primeira=primeira, dono_ia=True) is AcaoMidia.TRANSFERIR


@pytest.mark.parametrize("tipo", _QUE_VAO_AO_VENDEDOR)
@pytest.mark.parametrize("primeira", [True, False])
def test_acao_com_o_vendedor_so_avisa(tipo: TipoNaoSuportado, primeira: bool) -> None:
    assert acao_(tipo, primeira=primeira, dono_ia=False) is AcaoMidia.AVISAR


@pytest.mark.parametrize("tipo", _SO_NA_PRIMEIRA)
def test_acao_figurinha_primeira_atende(tipo: TipoNaoSuportado) -> None:
    assert acao_(tipo, primeira=True, dono_ia=True) is AcaoMidia.ATENDER


@pytest.mark.parametrize("tipo", _SO_NA_PRIMEIRA)
@pytest.mark.parametrize("dono_ia", [True, False])
def test_acao_figurinha_no_meio_e_ignorada(tipo: TipoNaoSuportado, dono_ia: bool) -> None:
    assert acao_(tipo, primeira=False, dono_ia=dono_ia) is AcaoMidia.IGNORAR


def test_nome_do_tipo_para_o_vendedor() -> None:
    assert nome_do_tipo(TipoNaoSuportado.VIDEO) == "vídeo"
    assert nome_do_tipo(TipoNaoSuportado.LOCALIZACAO) == "localização"
    assert nome_do_tipo(TipoNaoSuportado.CONTATO) == "contato"


@pytest.mark.parametrize("motivo", ["midia_nao_suportada", "turno_falhou"])
def test_motivos_novos_contam_como_falha_tecnica(motivo: str) -> None:
    assert classificar_motivo_handoff(motivo) is MotivoHandoff.FALHA_TECNICA


def acao_(tipo: TipoNaoSuportado, *, primeira: bool, dono_ia: bool) -> AcaoMidia:
    from app.domain.midia import acao_para_midia

    return acao_para_midia(tipo, primeira_mensagem=primeira, dono_ia=dono_ia)
