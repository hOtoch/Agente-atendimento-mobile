---
name: lista-modelos-3-spec-060
description: Onde propagar a spec 060 (lista de modelos limitada a 3, so_marca, mais_novos) e as contagens do eval (57 casos)
metadata:
  type: project
---

Spec 060 (2026-12-18, EQ-464): `so_marca`, `mais_novos`, `MAX_MODELOS_OFERECIDOS` em `domain/estoque.py`; `_modelo_da_loja` sem lista do estoque; `ja_resolvido` do `ORCAMENTO`; item 3 do prompt.

Onde propagou: `agente.md` (seção nova antes de "Catálogo limpo", linhas de `registrar_interesse` e do passo `MODELO`, pegadinhas, testes, eval), `dominio.md` (seção 44, `resolver_modelo`, `ja_resolvido`, testes 72), `architecture.md` (bullet após o da 059, eval, specs).

Contagens após a spec: eval **57 casos** (51 críticos, 6 desejáveis, 46 com rubrica; 11 sem rubrica); `domain/` continua 67, testes do domínio 72 + `qualidade/` 3.

**Why:** o CLAUDE.md §1.6 cita o número de casos e é do orquestrador; sinalizar, não editar (só a tabela §5 é do doc-sync).
**How to apply:** `grep -rnE "\b5[0-9] casos" docs CLAUDE.md` e conferir com `ls backend/evals/passo/casos | wc -l`.
