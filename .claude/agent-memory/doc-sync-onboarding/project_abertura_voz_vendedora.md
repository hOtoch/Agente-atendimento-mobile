---
name: project-abertura-voz-vendedora
description: Spec 056 (abertura fixa, voz de vendedora, valores_ditos): onde propagar, contagens (53 casos de eval) e restos a grepar
metadata:
  type: project
---

Spec 056 (2026-12-17): `domain/abertura.texto_da_abertura` + gancho `turno/abertura.py` (11º e último dos `antes`), `ResultadoEntrada.mensagem_antes`, evento `abertura_enviada`, decisor sem `FATOS_E_NOME`/`SO_CUMPRIMENTO`/`primeira_resposta`, estado `valores_ditos`, checagem `linguagem_de_sistema`.

Onde propagar: `agente.md` (seção nova antes de "Catálogo limpo", linhas de arquivos, estado, ordem dos ganchos de entrada, eval, testes, pegadinhas), `dominio.md` (seção 19 e 41, checagens, `frases_repetidas`), `database.md` (campo do JSON, evento), `qualidade-ia.md`, `architecture.md` (7.2, 13.2, 13.3), `roteiro-demo.md` (passo 1 e "só oi"), `perfil-atendimento.md` (tabela do emoji).

Contagens: casos do eval 53 (47 críticos, 6 desejáveis, 42 com rubrica, 11 sem; 31 roteiro, 15 cenario, 7 apontamento); trocados em `painel.md`, `deploy-vps.md`, `curadoria-eval.md`, `architecture.md` (2), `agente.md` e CLAUDE.md §5. O CLAUDE.md §1.6 (linha 18) ainda diz 51: é do orquestrador, sinalizar. `domain/` 67 arquivos e testes do domínio 70 não mudaram; migrations e routers intactos.

Restos: `grep -rnE "separar_abertura|FATOS_E_NOME|SO_CUMPRIMENTO|primeira_resposta"` (sobram só menções históricas marcadas "spec 056"). O front mostra o nome cru da `checagem` (sem rótulo fixo), então checagem nova não toca o front.

**Why:** o `agente.md` é histórico por marco; corrigir o fato nas seções antigas com nota "removida na spec 056" e pôr a seção nova antes de "Catálogo limpo".
**How to apply:** ao mudar de novo a abertura ou o decisor, comece por esta lista.
