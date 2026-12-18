---
name: conversas-modelo-spec-063
description: Onde propagar a spec 063 (conversas modelo no prompt, lacuna, cores em frase, _uso_antes) e a contagem real de ferramentas (20)
metadata:
  type: project
---

Spec 063 (2026-12-18, EQ-479 com EQ-488/489/490): seção `# Conversas modelo` no `sistema_base.md`, correção `lacuna` em `validar_saida`, `juntar_em_frase` (`domain/cores.py`), `_uso_antes` em `domain/proximo_passo.py`, caso `so_marca_pergunta_uso`.

Onde propagou: `agente.md` (seção nova antes de "Catálogo limpo", ferramentas 11 -> 20 em 4 lugares mais a lista das 7 ferramentas que a tabela não cobre, eventos `saida_corrigida`, 058 casos), `dominio.md` (seção 45 antes de "## Fluxos principais", mermaid do `decidir`, testes, pegadinhas), `architecture.md` (bullet após o da 062, eval, specs), contagem do eval em `deploy-vps.md`, `painel.md`, `curadoria-eval.md` e tabela §5 do `CLAUDE.md`.

Contagens após a spec: eval **58 casos** (52 críticos, 6 desejáveis, 47 com rubrica, 11 sem); ferramentas do agente **20** (`FERRAMENTAS` em `ferramentas/__init__.py`); `domain/` segue 67.

**Why:** o `CLAUDE.md` §1.6 cita o número de casos e é do orquestrador; sinalizar, não editar. O teste `test_prompt_conversas_modelo.py` lê `docs/specs/063-.../exemplos.md`: a spec virou fixture de teste.
**How to apply:** `grep -rnE "\b5[0-9] casos" docs CLAUDE.md` e conferir com `ls backend/evals/passo/casos | wc -l`; contar ferramentas com `uv run python -c` importando `FERRAMENTAS`.
