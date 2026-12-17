---
name: project-conversas-atendente
description: Onde propagar a spec 047 (leads_vistos, vendedor_atribuido_em, pendência por login, PendenciasProvider, TelaCheiaMovel) e contagens depois dela (migrations 32, routers 28, front 153)
metadata:
  type: project
---

Spec 047 (migration 0032 `leads_vistos` + `leads.vendedor_atribuido_em` + gatilho `leads_atribuicao`, `domain/pendencia.py`, `CasosPainel.pendencias/marcar_visto`, `VistosLeadSql`, `router_visto` com `loja_autorizada_equipe_admin_altera`, `PendenciasProvider`, `lib/avisos`, `SeloPendencia`, `TelaCheiaMovel`, filtro do gerente) tocou: `painel-api.md` (seção nova "Pendência humana e visto"), `database.md` (3.3, nova 3.27 `leads_vistos`, ER, migração, seção 4 item 1), `dominio.md` (seção 40), `frontend.md` (seção "Avisos e pendências", `inbox`, ui, layout), `painel.md` (Conversas: bloco Precisa de você, avisos, celular), `auth.md`, `nucleo-backend.md`, `atendimento-handoff.md`, `architecture.md`, `index.md` (Código: `vistos.py` e `pendencia.py` em painel-api).

**Why:** `leads_vistos` é a primeira tabela de negócio sem `loja_id` (a loja vem do lead), e o `visto` é a primeira escrita de equipe que o admin geral passa (router à parte, `ESCRITAS_DO_ADMIN_DE_EQUIPE` no teste de varredura).
**How to apply:** contagens após a spec: migrations 32, `include_router` em `main.py` 28 (`grep -c`), testes do front 153 (`find`), `domain/` 64 e testes do domínio 67 (por `ls`, os docs já estavam 1 a 2 abaixo antes). No `frontend.md` não use `\"` dentro de script Python com string tripla: grave com aspas simples e confira com `grep '\\"'`.
