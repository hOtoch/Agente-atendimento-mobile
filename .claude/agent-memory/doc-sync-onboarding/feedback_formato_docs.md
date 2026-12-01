---
name: formato-docs-modulo
description: Convenções de formato e armadilhas ao sincronizar docs/apps/*.md deste projeto
metadata:
  type: feedback
---

Em `docs/apps/<modulo>.md`, a seção "Specs relacionadas" vira lista com link relativo `../specs/NNN-slug/prd.md` (+ tech-spec); o texto padrão "(nenhuma ainda ...)" é substituído.

Rota pública nova com `{loja_id}` exige entrada em `PUBLICAS_COM_LOJA` de `backend/tests/unit/test_rotas_protegidas.py`; vale registrar em `docs/apps/canais.md`.

**Why:** a varredura de rotas quebra se a rota pública não estiver na lista.
**How to apply:** ao documentar rotas públicas, conferir esse teste e citar a pegadinha.

`context.md` e `docs/specs/**` aparecem como modificados no `git status` durante a sincronização porque o orquestrador edita em paralelo; não são alterações do doc-sync e não devem ser tocados.
