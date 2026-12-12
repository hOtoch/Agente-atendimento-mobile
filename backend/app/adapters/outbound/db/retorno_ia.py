"""Leitura SQL do retorno da IA (M21, #222; opcoes A e B no M42): quem espera ou foi esquecido.

Uma consulta so, filtrada por `leads.dono = 'vendedor'` antes de qualquer outra coisa. Para cada
conversa com o vendedor:

- `transferido_em`: a ida mais recente ao lado do vendedor, ou seja, o 1o `dono_mudou` para
  `vendedor` (ou `vendedor:<id>`) depois do ultimo `dono_mudou` para `ia`. O "Assumir" de uma
  conversa que ja estava "aguardando vendedor" nao e uma ida nova e nao zera a espera. Sem evento,
  conta como desde sempre (NULL);
- `ultima_fala_vendedor_em`: a ultima mensagem de autor `vendedor` depois do ultimo `dono_mudou`
  para `ia` (sem devolucao, desde sempre), e nao so depois de `transferido_em`: pelo celular da
  loja a fala do vendedor e gravada ANTES do `dono_mudou` da pausa e precisa contar. A tabela
  `mensagens` nao guarda se o canal entregou a mensagem (nao existe `enviada`): toda mensagem do
  vendedor que o painel gravou conta como fala;
- `primeira_espera_em`: a 1a mensagem do cliente depois de `max(transferido_em,
  ultima_fala_vendedor_em)` e dentro de `agora` - `ESPERA_MAXIMA` (12 h). Saidas da IA nesse
  periodo (o aviso do vigia, "um vendedor ja vai te responder") nao contam como resposta;
- `cliente_escreveu_desde_transferencia`: ha mensagem do cliente depois de `transferido_em`;
- as opcoes da loja em `config_followup` (`retorno_ia_minutos`, `retorno_apos_fala_vendedor`,
  `retorno_cliente_calado`, `retorno_calado_minutos`); loja sem linha usa os padroes do dominio e
  `retorno_ia_minutos NULL` significa "a IA nunca volta sozinha".

`candidatas` e um filtro grosso (quem pode ser ESPERA ou CALADO); a decisao final e do dominio
(`decidir_retorno`), dentro do `RetornarIA`, que tambem confere o horario da loja (opcao B).

A espera de ate 12 h faz historico antigo (cron parado, loja liberada de novo) nao ser retomado,
mas nao prende a conversa: mensagem nova do cliente abre uma espera nova, contada dela, e so ela
e respondida. `candidatas` e `situacao` usam o mesmo `agora`.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.followup import RETORNO_CALADO_PADRAO_MINUTOS, ConfigFollowup
from app.domain.retorno_ia import ESPERA_MAXIMA, PRAZO_PADRAO_MIN, SituacaoEspera

_PADRAO = ConfigFollowup()
_PARAMETROS_FIXOS = {
    "prazo_padrao": PRAZO_PADRAO_MIN,
    "a_padrao": _PADRAO.retorno_apos_fala_vendedor,
    "b_padrao": _PADRAO.retorno_cliente_calado,
    "calado_padrao": _PADRAO.retorno_calado_minutos,
    "espera_maxima_s": int(ESPERA_MAXIMA.total_seconds()),
}

_CTE = """
WITH alvo AS (
    SELECT l.id AS lead_id, l.loja_id, c.id AS conversa_id,
           CASE WHEN f.loja_id IS NULL THEN :prazo_padrao
                ELSE f.retorno_ia_minutos END AS prazo_min,
           CASE WHEN f.loja_id IS NULL THEN :a_padrao
                ELSE f.retorno_apos_fala_vendedor END AS apos_fala_vendedor,
           CASE WHEN f.loja_id IS NULL THEN :b_padrao
                ELSE f.retorno_cliente_calado END AS cliente_calado,
           CASE WHEN f.loja_id IS NULL THEN :calado_padrao
                ELSE f.retorno_calado_minutos END AS prazo_calado_min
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
                   AND i.payload->>'dono' = 'ia')) AS transferido_em,
           COALESCE(
               (SELECT max(i.criado_em) FROM eventos i
                 WHERE i.lead_id = a.lead_id AND i.tipo = 'dono_mudou'
                   AND i.payload->>'dono' = 'ia'),
               '-infinity'::timestamptz) AS devolvido_em
    FROM alvo a
),
fala AS (
    SELECT m.*,
           (SELECT max(x.criado_em) FROM mensagens x
             WHERE x.conversa_id = m.conversa_id AND x.autor = 'vendedor'
               AND x.direcao = 'saida' AND x.criado_em > m.devolvido_em
           ) AS ultima_fala_vendedor_em
    FROM marco m
),
espera AS (
    SELECT f.*,
           EXISTS (SELECT 1 FROM mensagens x
                    WHERE x.conversa_id = f.conversa_id AND x.autor = 'cliente'
                      AND x.direcao = 'entrada'
                      AND x.criado_em > COALESCE(f.transferido_em, '-infinity'::timestamptz)
           ) AS cliente_escreveu_desde_transferencia,
           (SELECT min(x.criado_em) FROM mensagens x
             WHERE x.conversa_id = f.conversa_id AND x.autor = 'cliente'
               AND x.direcao = 'entrada'
               AND x.criado_em > GREATEST(
                   f.transferido_em,
                   f.ultima_fala_vendedor_em,
                   CAST(:agora AS timestamptz) - make_interval(secs => :espera_maxima_s))
           ) AS primeira_espera_em
    FROM fala f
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
WHERE prazo_min IS NOT NULL AND (
    (primeira_espera_em IS NOT NULL
     AND (ultima_fala_vendedor_em IS NULL OR apos_fala_vendedor)
     AND primeira_espera_em + make_interval(mins => prazo_min) <= :agora)
    OR
    (cliente_calado AND ultima_fala_vendedor_em IS NULL
     AND NOT cliente_escreveu_desde_transferencia AND transferido_em IS NOT NULL
     AND transferido_em + make_interval(mins => prazo_calado_min) <= :agora
     AND transferido_em >= CAST(:agora AS timestamptz) - make_interval(secs => :espera_maxima_s))
)
ORDER BY COALESCE(primeira_espera_em, transferido_em)
"""
        )
        linhas = (
            await self._session.execute(text(consulta), {**_PARAMETROS_FIXOS, "agora": agora})
        ).all()
        await self._session.commit()  # fecha a transacao de leitura
        return [(loja_id, conversa_id) for loja_id, conversa_id in linhas]

    async def situacao(self, conversa_id: UUID, agora: datetime) -> SituacaoEspera | None:
        consulta = (
            _CTE.format(filtro_conversa="AND c.id = :conversa_id")
            + """
SELECT transferido_em, ultima_fala_vendedor_em, primeira_espera_em,
       cliente_escreveu_desde_transferencia, prazo_min, apos_fala_vendedor, cliente_calado,
       prazo_calado_min
FROM espera
"""
        )
        linha = (
            await self._session.execute(
                text(consulta), {**_PARAMETROS_FIXOS, "conversa_id": conversa_id, "agora": agora}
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
        (
            transferido_em,
            ultima_fala_vendedor_em,
            primeira_espera_em,
            cliente_escreveu,
            prazo_min,
            apos_fala_vendedor,
            cliente_calado,
            prazo_calado_min,
        ) = linha
        return SituacaoEspera(
            dono_vendedor=True,
            transferido_em=transferido_em,
            ultima_fala_vendedor_em=ultima_fala_vendedor_em,
            primeira_espera_em=primeira_espera_em,
            cliente_escreveu_desde_transferencia=cliente_escreveu,
            prazo_min=prazo_min,
            apos_fala_vendedor=apos_fala_vendedor,
            cliente_calado=cliente_calado,
            prazo_calado_min=prazo_calado_min,
        )
