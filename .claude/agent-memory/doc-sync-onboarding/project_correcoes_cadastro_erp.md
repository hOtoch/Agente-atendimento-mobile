---
name: correcoes-cadastro-erp-055
description: Onde propagar a spec 055 (modelo_com_imei, marca fora do nome, CADASTRO_ERP_MODELO vazio, fila da sugestão) e o renome do menu para "Estoque"
metadata:
  type: project
---

A spec 055 (EQ-424 a EQ-427) é só código/painel, sem migration nem rota nova. Tocou: `apps/cadastro-erp.md` (dono; tradução, fluxo 3 da sugestão, configuração, pegadinhas), `database.md` (lista de `motivos` do jsonb), `apps/estoque-erp.md` (`pendentes_por_motivo`, variável), `architecture.md` (cron, variável, 13.3), `apps/nucleo-backend.md`, `apps/agente.md` (`criar_llm_cadastro`), `apps/frontend.md`, `painel.md` e a linha do comando em `CLAUDE.md` §5.

O renome "Estoque do ERP" -> "Estoque" é só rótulo (rota/pasta `estoque-erp` iguais); o título da seção em `painel.md` mudou, então a âncora virou `#tela-estoque-estoque-erp` (dois links internos em `painel.md`). Specs antigas (`docs/specs/049…`) mantêm o nome antigo: não mexer.

**Why:** grep por "Estoque do ERP" acha ~20 ocorrências, algumas históricas (spec 049) que devem ficar.
**How to apply:** em renomes de rótulo, trocar só o que descreve o estado atual; manter menção histórica com "até a spec NNN".
