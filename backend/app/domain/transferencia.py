"""Quando a IA pode transferir a conversa: motivos validos e fala de pos-venda (funcoes puras).

Os padroes de pos-venda ficam em dados (`PADROES_POS_VENDA`), faceis de ajustar sem mexer na regra.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum


class MotivoTransferencia(StrEnum):
    PEDIDO_DO_CLIENTE = "pedido_do_cliente"
    POS_VENDA = "pos_venda"
    AVALIACAO_NA_LOJA = "avaliacao_na_loja"
    ACORDO_FECHADO = "acordo_fechado"
    CONSULTA_FALHOU = "consulta_falhou"
    """So do codigo: a consulta da ferramenta falhou duas vezes (spec 029). A IA nao a usa."""


MOTIVOS_DA_IA: tuple[MotivoTransferencia, ...] = tuple(
    m for m in MotivoTransferencia if m is not MotivoTransferencia.CONSULTA_FALHOU
)
"""Os motivos que a IA pode dar a `chamar_vendedor` (o enum da ferramenta e `motivo_valido`)."""


PADROES_POS_VENDA: tuple[str, ...] = (
    # compra ja feita na loja ("o que comprei ai", "comprei aqui na loja", "comprei com voces")
    r"\b(?:comprei|adquiri|peguei)\s+(?:ai|aqui|ae|na\s+loja|com\s+voces|de\s+voces)\b",
    # defeito do aparelho
    r"\b(?:parou|para|parando)\s+de\s+(?:funcionar|carregar|ligar|ler|ouvir|tocar)\b",
    r"\bnao\s+(?:liga|carrega|funciona)\s+mais\b",
    r"\b(?:veio|vem|chegou)\s+com\s+defeito\b",
    # reclamacao e cobranca formal
    r"\b(?:reclamar|reclamacao|reclamei|reclamando)\b",
    r"\b(?:procon|reclame\s+aqui|processar|advogado|justica)\b",
    r"\b(?:reembolso|estorno)\b",
)
_REGEX_POS_VENDA = tuple(re.compile(p) for p in PADROES_POS_VENDA)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).split())


def fala_de_pos_venda(texto: str) -> bool:
    """Reclamacao ou problema com compra ja feita ("comprei ai", "parou de", "procon")."""
    normal = _normalizar(texto)
    return bool(normal) and any(r.search(normal) for r in _REGEX_POS_VENDA)


def motivo_valido(texto: str) -> MotivoTransferencia | None:
    """O motivo dado a `chamar_vendedor` e um dos quatro permitidos a IA? (None = recusar)."""
    chave = _normalizar(texto).replace(" ", "_")
    for motivo in MOTIVOS_DA_IA:
        if chave == motivo.value:
            return motivo
    return None
