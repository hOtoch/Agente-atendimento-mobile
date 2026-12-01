"""Catalogo limpo na entrada do estoque: cor canonica e itens equivalentes somados.

Roda antes de gravar o `estoque_local`, tanto na sincronizacao do ERP quanto na importacao de
planilha. Cor desconhecida fica como veio e vai para o relatorio; itens com o mesmo modelo,
capacidade, condicao, cor e bateria viram um so (quantidades somadas, vale a primeira linha).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.catalogo import chave_cor, normalizar_cor


@dataclass(frozen=True, slots=True)
class ResultadoCatalogo:
    linhas: list[LinhaEstoqueLocal]
    mesclados: int
    """Linhas que sumiram por serem o mesmo item de outra."""
    cores_desconhecidas: dict[str, int]
    """Cor (como veio) -> quantas linhas, para o relatorio da sincronizacao."""

    def para_relatorio(self) -> dict[str, object]:
        """So o que importa: chaves ausentes quando nao ha nada a relatar."""
        extra: dict[str, object] = {}
        if self.mesclados:
            extra["mesclados"] = self.mesclados
        if self.cores_desconhecidas:
            extra["cores_desconhecidas"] = dict(self.cores_desconhecidas)
        return extra


def normalizar_catalogo(linhas: Sequence[LinhaEstoqueLocal]) -> ResultadoCatalogo:
    desconhecidas: Counter[str] = Counter()
    unicas: dict[tuple[object, ...], LinhaEstoqueLocal] = {}
    for linha in linhas:
        cor = normalizar_cor(linha.cor, linha.modelo)
        if cor.informada and not cor.conhecida:
            desconhecidas[cor.nome] += 1
        nova = replace(linha, cor=cor.nome)
        chave = (
            nova.modelo,
            nova.capacidade,
            nova.condicao,
            chave_cor(nova.cor, nova.modelo) or nova.cor,
            nova.bateria_pct,
        )
        existente = unicas.get(chave)
        if existente is None:
            unicas[chave] = nova
        else:
            unicas[chave] = replace(existente, quantidade=existente.quantidade + nova.quantidade)
    return ResultadoCatalogo(
        linhas=list(unicas.values()),
        mesclados=len(linhas) - len(unicas),
        cores_desconhecidas=dict(desconhecidas),
    )
