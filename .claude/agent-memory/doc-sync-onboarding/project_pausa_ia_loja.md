---
name: pausa-ia-loja-spec-044
description: Onde propagar a coluna lojas.ia_pausada e o interruptor da IA (spec 044) e contagens que mudaram (migrations 28, routers 26, ESCRITAS_DO_ADMIN 30, front 145)
metadata:
  type: project
---

Spec 044 (coluna `lojas.ia_pausada`, migration 0028, `GET/PUT /lojas/{id}/ia`, `SituacaoAtual` no lugar da tupla de `SituacaoLojas.obter`) tocou: `onboarding.md` (seção nova "O interruptor IA atendendo" dentro da visão leiga, tabelas de arquivos/rotas/portas, pegadinhas), `database.md` (ER, tabela `lojas`, migrations, pegadinha), `architecture.md` (28 migrations em 2 lugares, 26 routers na seção 8, tabela 6.2, trava da liberação, 13.2/13.3), `nucleo-backend.md`, `auth.md` (router `ia_loja` e `ESCRITAS_DO_ADMIN`), `dominio.md`, `horario-ia.md` (diagrama da guarda), `atendimento-handoff.md` (follow-up), `painel.md` (Ajustes, Lojas, tarefas, sintomas) e `frontend.md`.

**Why:** `ESCRITAS_DO_ADMIN` no `auth.md` dizia 25 mas a main já tinha 29 (defasada); contar com script sobre `test_rotas_protegidas.py` (separar até `ESCRITAS_SO_DA_LOJA`). A migration 0028 disputava número com a `0028_cadastro_erp` da spec 042: registrar a renumeração como pegadinha.
**How to apply:** em specs que mexem na guarda (`GuardaLiberacao`), conferir `ia_liberada` (comandos do cliente) além de `situacao_ia`/`loja_liberada`. Frontend: contar testes com `find src -name "*.test.ts*" | wc -l` (145 após a 044).
