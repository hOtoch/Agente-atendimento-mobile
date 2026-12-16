---
name: project-perfil-sem-teste
description: Onde propagar a spec 045 (perfil vale na hora, sem teste; aceite; perfil_versao_id) e contagens após ela (migrations 30, routers 26)
metadata:
  type: project
---

A spec 045 removeu o teste automático do perfil de atendimento. Ao sincronizar mudanças futuras nessa área, lembrar que o assunto está espalhado em muitos docs: `apps/perfil-atendimento.md` (reescrito), `database.md` (3.19, 3.5 `mensagens`, migration 0030, pegadinhas), `architecture.md` (resumo, tabelas de integração/worker, 13.2), `apps/nucleo-backend.md`, `apps/dominio.md` (seção 18), `apps/agente.md` (seção Eval e perfil), `apps/onboarding.md` (rotas `/admin/lojas/{id}/perfil*`), `apps/auth.md`, `apps/qualidade-ia.md` (`perfil_em_uso`), `apps/curadoria-eval.md`, `apps/frontend.md`, `painel.md`, `deploy-vps.md`, `index.md` (coluna Código) e `CLAUDE.md` §5.

**Why:** o orquestrador só listou 9 docs; o grep por `em_teste|testar_perfil|perfil_em_analise|teste automático` achou mais (curadoria-eval, auth, qualidade-ia, canais, atendimento-handoff).
**How to apply:** depois de editar, rodar esse grep em `docs/` (excluindo `docs/specs`) e conferir que só restam menções históricas marcadas como "Superado".

Contagens após a 0030: 30 migrations (architecture 2 lugares, nucleo-backend, database), routers de `main.py` continuam 26. A 0030 é só aditiva (tentativas_teste, conta_no_limite e a CHECK com 5 situações ficam sem uso), segura para o rollback do CD.
