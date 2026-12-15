---
name: checklist-tela-admin-job-worker
description: Onde propagar uma área nova com tela de admin, tabelas e job do worker (caso da spec 036 curadoria-eval) e contagens que ficam defasadas
metadata:
  type: project
---

Área nova de admin + job do worker + migration (ex.: spec 036, `docs/apps/curadoria-eval.md`) toca estes pontos, além do doc novo:
- `docs/index.md`: linha nova e as colunas **Código** de dominio, agente, nucleo-backend (exclusões de `infra/` e `db/`) e frontend.
- `docs/architecture.md`: 25 migrations em 2 lugares (stack e seção 3.1), contagem e ordem dos routers na seção 8, tabela de módulos (5), arestas do diagrama 6.1, tabela 6.2, tarefas assíncronas (seção 9, linha do job e do `iniciar`), pegadinha 13.2 e spec em 13.3.
- `docs/database.md`: cabeçalho "0001 a 00NN", contagem de tabelas na seção 2, ER, tabela de grupos, seção 3.N nova, tabela de migrations (seção 5) e pegadinhas da seção 8.
- `docs/apps/nucleo-backend.md`: routers (texto, tabela e diagrama de ciclo de vida), `models.py`, migrations (arquivo e tabela), `WorkerSettings` (functions e `iniciar`), specs.
- `docs/apps/frontend.md` (rota, API, seção `features/`, nav-items, textos curtos), `docs/painel.md` (menu, tela, tarefas rápidas), `docs/apps/{dominio,agente,auth}.md` e `CLAUDE.md` §5.

**Why:** a lista de arquivos não é óbvia e as contagens (routers, migrations, tabelas, arquivos de domínio e de teste) ficam defasadas a cada PR.
**How to apply:** conferir `ls backend/app/domain/*.py` (menos `__init__.py`) e `ls backend/tests/unit/domain/*.py` ao atualizar `dominio.md`.

O orquestrador pode corrigir o código durante o doc-sync (ex.: commit `0a2bf73`, rodada `na_fila` perdida): reler `git log` e o código antes de fechar o relatório.
