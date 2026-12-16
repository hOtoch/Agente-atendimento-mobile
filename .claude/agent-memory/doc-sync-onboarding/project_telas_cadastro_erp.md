---
name: telas-cadastro-erp-049
description: Onde propagar a spec 049 (telas do cadastro do ERP, rotas /cadastro-erp, erp_atencao) e contagens que ela mexeu
metadata:
  type: project
---

A spec 049 (EQ-346 a EQ-353) tocou: `docs/apps/cadastro-erp.md` (dono das rotas e do painel, seção 6), `painel.md` (tela "Estoque do ERP", faixa, Ajustes > ERP, Lojas), `frontend.md`, `auth.md` (`ESCRITAS_DO_ADMIN`, `erp_atencao`), `painel-api.md` (handlers com `codigo`), `architecture.md`, `database.md` (3.26 + pegadinha), `nucleo-backend.md`, `estoque-erp.md`, `index.md` e a linha do comando em `CLAUDE.md` §5.

Contagens depois dela: routers de `main.py` = 27 (`nucleo-backend.md` linhas "26 routers" e `architecture.md` seção 2 etapa Roteamento), testes do front = 152, migrations continuam 30 (sem migration: campos novos dentro de jsonb).

**Why:** a feature não tem tabela nova, então é fácil esquecer database.md; e o router novo é o único lugar que faz a contagem de routers mudar.
**How to apply:** ao sincronizar mudança de rota de loja, conferir `ESCRITAS_DO_ADMIN` em `test_rotas_protegidas.py` e a contagem de `include_router` em `main.py`.
