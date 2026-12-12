"""Leitura SQL do retorno da IA (M21, #222): quem espera o vendedor alem do prazo da loja.

Uma consulta so, filtrada por `leads.dono = 'vendedor'` antes de qualquer outra coisa. Para cada
conversa com o vendedor:

- `transferido_em`: a ida mais recente ao lado do vendedor, ou seja, o 1o `dono_mudou` para
  `vendedor` (ou `vendedor:<id>`) depois do ultimo `dono_mudou` para `ia`. O "Assumir" de uma
  conversa que ja estava "aguardando vendedor" nao e uma ida nova e nao zera a espera. Sem evento,
  conta como desde sempre;
- `vendedor_falou`: ha mensagem de autor `vendedor` depois do ultimo `dono_mudou` para `ia` (sem
  devolucao, desde sempre), e nao so depois de `transferido_em`: pelo celular da loja a fala do
  vendedor e gravada ANTES do `dono_mudou` da pausa e precisa contar. A tabela
  `mensagens` nao guarda se o canal entregou a mensagem (nao existe `enviada`): toda mensagem do
  vendedor que o painel gravou conta como fala;
- `primeira_espera_em`: a 1a mensagem do cliente depois de `transferido_em` e dentro da janela
  (`agora` - prazo - `_MARGEM_MIN`). Saidas da IA nesse periodo (o aviso do vigia, "um
  vendedor ja vai te responder") nao contam como resposta;
- `prazo_min`: `config_followup.retorno_ia_minutos`; loja sem linha usa o padrao do dominio e
  `NULL` significa "a IA nunca volta sozinha".

A janela faz espera antiga (historico no 1o minuto depois do deploy, cron parado, loja liberada de
novo) nao ser retomada, mas nao prende a conversa: mensagem nova do cliente abre uma espera nova,
contada dela, e so ela e respondida. `candidatas` e `situacao` usam o mesmo `agora`.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.followup import RETORNO_CALADO_PADRAO_MINUTOS
from app.domain.retorno_ia import PRAZO_PADRAO_MIN, SituacaoEspera

_MARGEM_MIN = 60
"""Janela de hoje (prazo + margem); SCRUM-187 a troca pela espera de ate 12 h."""

_CTE = """
WITH alvo AS (
    SELECT l.id AS lead_id, l.loja_id, c.id AS conversa_id,
           CASE WHEN f.loja_id IS NULL THEN :prazo_padrao
                ELSE f.retorno_ia_minutos END AS prazo_min
    FROM leads l
    JOIN conversas c ON c.lead_id = l.id
    LEFT JOIN config_followup f ON f.loja_id = l.loja_id
    WHERE l.dono = 'vendedor' {filtro_conversa}
),
marco AS (
    SELECT a.*,
           COALESCE(
               (SELECT min(e.criado_em) FROM eventos e
                 WHERE e.lead_id = a.lead_id AND e.tipo = 'dono_mudou'
                   AND e.payload->>'dono' LIKE 'vendedor%'
                   AND e.criado_em > COALESCE(
                       (SELECT max(i.criado_em) FROM eventos i
                         WHERE i.lead_id = a.lead_id AND i.tipo = 'dono_mudou'
                           AND i.payload->>'dono' = 'ia'), '-infinity'::timestamptz)),
               (SELECT max(i.criado_em) FROM eventos i
                 WHERE i.lead_id = a.lead_id AND i.tipo = 'dono_mudou'
                   AND i.payload->>'dono' = 'ia'),
               '-infinity'::timestamptz) AS transferido_em,
           COALESCE(
               (SELECT max(i.criado_em) FROM eventos i
                 WHERE i.lead_id = a.lead_id AND i.tipo = 'dono_mudou'
                   AND i.payload->>'dono' = 'ia'),
               '-infinity'::timestamptz) AS devolvido_em
    FROM alvo a
),
espera AS (
    SELECT m.*,
           EXISTS (SELECT 1 FROM mensagens x
                    WHERE x.conversa_id = m.conversa_id AND x.autor = 'vendedor'
                      AND x.direcao = 'saida' AND x.criado_em > m.devolvido_em) AS vendedor_falou,
           (SELECT min(x.criado_em) FROM mensagens x
             WHERE x.conversa_id = m.conversa_id AND x.autor = 'cliente'
               AND x.direcao = 'entrada'
               AND x.criado_em > GREATEST(
                   m.transferido_em,
                   CAST(:agora AS timestamptz) - make_interval(mins => m.prazo_min + :margem))
           ) AS primeira_espera_em
    FROM marco m
)
"""


class LeituraRetornoSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def candidatas(self, agora: datetime) -> list[tuple[UUID, UUID]]:
        consulta = (
            _CTE.format(filtro_conversa="")
            + """
SELECT loja_id, conversa_id FROM espera
WHERE prazo_min IS NOT NULL AND NOT vendedor_falou AND primeira_espera_em IS NOT NULL
  AND primeira_espera_em + make_interval(mins => prazo_min) <= :agora
ORDER BY primeira_espera_em
"""
        )
        linhas = (
            await self._session.execute(
                text(consulta),
                {"prazo_padrao": PRAZO_PADRAO_MIN, "agora": agora, "margem": _MARGEM_MIN},
            )
        ).all()
        await self._session.commit()  # fecha a transacao de leitura
        return [(loja_id, conversa_id) for loja_id, conversa_id in linhas]

    async def situacao(self, conversa_id: UUID, agora: datetime) -> SituacaoEspera | None:
        consulta = (
            _CTE.format(filtro_conversa="AND c.id = :conversa_id")
            + "SELECT vendedor_falou, primeira_espera_em, prazo_min FROM espera"
        )
        linha = (
            await self._session.execute(
                text(consulta),
                {
                    "prazo_padrao": PRAZO_PADRAO_MIN,
                    "conversa_id": conversa_id,
                    "agora": agora,
                    "margem": _MARGEM_MIN,
                },
            )
        ).first()
        if linha is None:
            # a conversa nao existe ou nao esta com o vendedor: distinguir os dois
            existe = (
                await self._session.execute(
                    text("SELECT 1 FROM conversas WHERE id = :id"), {"id": conversa_id}
                )
            ).first()
            await self._session.commit()
            if existe is None:
                return None
            return SituacaoEspera(
                dono_vendedor=False,
                transferido_em=None,
                ultima_fala_vendedor_em=None,
                primeira_espera_em=None,
                cliente_escreveu_desde_transferencia=False,
                prazo_min=None,
                apos_fala_vendedor=False,
                cliente_calado=False,
                prazo_calado_min=RETORNO_CALADO_PADRAO_MINUTOS,
            )
        await self._session.commit()
        vendedor_falou, primeira_espera_em, prazo_min = linha
        # opcoes A e B desligadas (comportamento de antes do M42) ate o SCRUM-187; o instante
        # exato da fala do vendedor ainda nao e lido, so se houve.
        return SituacaoEspera(
            dono_vendedor=True,
            transferido_em=None,
            ultima_fala_vendedor_em=agora if vendedor_falou else None,
            primeira_espera_em=primeira_espera_em,
            cliente_escreveu_desde_transferencia=primeira_espera_em is not None,
            prazo_min=prazo_min,
            apos_fala_vendedor=False,
            cliente_calado=False,
            prazo_calado_min=RETORNO_CALADO_PADRAO_MINUTOS,
        )
