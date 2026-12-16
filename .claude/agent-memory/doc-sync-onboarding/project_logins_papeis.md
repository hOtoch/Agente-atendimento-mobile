---
name: project-logins-papeis
description: Onde propagar a spec 046 (papéis gerente/vendedor, loja_autorizada_equipe, /acessos, Solicitante) e contagens após ela (migrations 31, routers 27, ESCRITAS_DO_ADMIN 33, front 147)
metadata:
  type: project
---

Spec 046 (migration 0031 `usuarios.papel/vendedor_id/nome`, `loja_autorizada_equipe`, `ROTAS_DE_EQUIPE` com 10 rotas, router `acessos`, `CasosPainel` com `Solicitante`, `filtro_eventos.py`, bloco Equipe e acessos em Ajustes) tocou: `auth.md` (mais pesado: seções de papel, acessos, rotas, pegadinhas), `painel-api.md`, `apontamentos.md`, `frontend.md`, `database.md` (ER, 3.17, 3.2, migração, pegadinhas), `architecture.md` (31 migrations em 2 lugares, 27 routers, pipeline HTTP, 8.3 erros, 13.2), `nucleo-backend.md`, `dominio.md` (seção 25), `config-loja.md`, `atendimento-handoff.md`, `painel.md` (seção "Gerente e vendedor", Ajustes, tarefas, sintomas), `index.md` (coluna Código de dominio/auth/frontend) e a linha `criar_loja` do CLAUDE.md §5.

**Why:** a CHECK da migration 0031 ficou mais frouxa que a da tech-spec (`papel IS NULL OR papel IN (...)`, sem amarrar admin) e docstrings falam "migration 0030" por engano; ficaram registradas como pegadinhas.
**How to apply:** conte `include_router` em `main.py` (27) e `ESCRITAS_DO_ADMIN` com regex em `test_rotas_protegidas.py` (33); front com `find src -name "*.test.ts*" | wc -l` (147). Ao anexar itens em listas de pegadinhas, insira antes de `## Specs relacionadas` (um append no fim do arquivo cai fora da seção).
