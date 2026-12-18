---
name: preco-segundo-pedido-spec-059
description: Onde propagar a spec 059 (2º pedido de preço, a_partir_de, opção única oferecida, sem colagem do valor) e contagens que mudaram
metadata:
  type: project
---

Spec 059 (2026-12-18, EQ-449): `APartirDe`/`menor_preco`/`libera_no_segundo_pedido`, status `a_partir_de` em `consultar_preco`, `pedidos_sem_valor`/`pedido_valor_modelo` no estado, `etapa: opcao_unica` + `Passo.ACEITA_OPCAO_UNICA`, `preco_pedido.processar` sem colagem (`preco_pedido` fora de `_REPARADAS_PELO_CODIGO`), checagem `valor_liberado_nao_dito` (13 checagens) e `preco_demorou` do 2º pedido.

Onde propagar: `agente.md` (seção nova antes de "Catálogo limpo", notas "Superado pela spec 059" em "Preço na hora", linhas de estado, pegadinhas M34/M20), `dominio.md` (seção 43; Passo 35), `qualidade-ia.md`, `database.md` (estado JSON), `architecture.md` (7.2, 13.2, 13.3, eval), contagem de casos do eval em `painel.md`, `deploy-vps.md`, `curadoria-eval.md`, CLAUDE.md §5.

Contagens após a spec: eval de passo **56 casos** (50 críticos, 6 desejáveis, 45 com rubrica); o docs diziam 53 mas a main já tinha 54 (faltava `real_2026_12_17_abertura_t2` da 056). O orquestrador disse 57: conferir por `uv run python -m evals.passo --modo fake --sem-fumaca --repeticoes 1 --saida <scratch>` (grátis) e `ls casos | wc -l`. `domain/` 67 sem `__init__`, testes do domínio 71 + `qualidade/` 3, `Passo` 35.

**Why:** o CLAUDE.md §1.6 também cita o número de casos e é do orquestrador (sinalizar, não editar).
**How to apply:** `grep -rnE "\b5[0-9] casos" docs CLAUDE.md` após mexer no eval.
