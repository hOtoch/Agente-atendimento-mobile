"""Validacao da sugestao da IA, teto diario e alertas do cadastro do ERP (spec 042).

O codigo confere campo a campo o que a IA sugeriu: a IA so propoe, nada vira regra sem passar por
aqui e pela confirmacao da loja. Funcoes puras, sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Final

from app.domain.cadastro_erp import AlertaErp, SugestaoCadastro
from app.domain.cadastro_erp_traducao import sem_marca_no_inicio
from app.domain.valores import Capacidade

CAPACIDADES_CONHECIDAS: Final = frozenset(
    Capacidade(gb) for gb in (8, 16, 32, 64, 128, 256, 512, 1024, 2048)
)

_MODELO_MAX: Final = 80
_NUMERO_LONGO: Final = re.compile(r"\d{8,}")
_IDADE_PENDENTE_ALERTA: Final = timedelta(hours=24)


def _chave_marca(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def validar_sugestao(bruta: SugestaoCadastro, marcas: Sequence[str]) -> SugestaoCadastro | None:
    """Confere a sugestao da IA. `None` = sugestao invalida (modelo vazio, longo ou com numero
    parecido com IMEI/telefone). Marca fora da lista e capacidade desconhecida viram `None`.
    """
    modelo = bruta.modelo.strip()
    if not modelo or len(modelo) > _MODELO_MAX or _NUMERO_LONGO.search(modelo):
        return None

    marca: str | None = None
    if bruta.marca is not None:
        da_lista = {_chave_marca(m): m for m in marcas}
        marca = da_lista.get(_chave_marca(bruta.marca))

    if marca is not None:
        modelo = sem_marca_no_inicio(modelo, marca)

    capacidade = bruta.capacidade if bruta.capacidade in CAPACIDADES_CONHECIDAS else None
    return replace(bruta, modelo=modelo, marca=marca, capacidade=capacidade)


def sugestao_completa(sugestao: SugestaoCadastro) -> bool:
    """A sugestao permite "Confirmar" sem digitar nada: modelo, marca, capacidade e condicao
    presentes (a cor e opcional)."""
    return (
        bool(sugestao.modelo.strip())
        and sugestao.marca is not None
        and sugestao.capacidade is not None
        and sugestao.condicao is not None
    )


def pode_sugerir(feitas_hoje: int, teto: int) -> bool:
    """Teto diario de sugestoes da IA por loja."""
    return feitas_hoje < teto


def caiu_mais_da_metade(importados: int, ultimo_bom: int | None) -> bool:
    """A leitura trouxe menos da metade da ultima boa? Sem referencia (nulo ou 0): nao."""
    if not ultimo_bom:
        return False
    return importados * 2 < ultimo_bom


def avaliar_alertas(
    *,
    importados_ultima: int | None,
    queda_forte: bool,
    pendente_mais_antigo: datetime | None,
    agora: datetime,
) -> frozenset[AlertaErp]:
    alertas: set[AlertaErp] = set()
    if importados_ultima == 0:
        alertas.add(AlertaErp.NADA_IMPORTADO)
    if queda_forte:
        alertas.add(AlertaErp.QUEDA_FORTE)
    if pendente_mais_antigo is not None and agora - pendente_mais_antigo > _IDADE_PENDENTE_ALERTA:
        alertas.add(AlertaErp.PENDENTES_ANTIGOS)
    return frozenset(alertas)
