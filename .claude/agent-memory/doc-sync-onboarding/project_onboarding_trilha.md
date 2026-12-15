---
name: onboarding-trilha
description: Onde propagar mudanças da tela de Onboarding (spec 043: trilha no lugar dos cartões de capítulo) e funções que sumiram de capitulos.ts
metadata:
  type: project
---

A tela Onboarding é descrita em `docs/painel.md` (seção "Tela: Onboarding" + linha de troubleshooting "Etapa ... na trilha" + bloco técnico), `docs/apps/frontend.md` (rota, `features/onboarding`, mermaid, tabela de arquivos, linha `trilha-etapas` do design system, vitrine, Testes, pegadinhas), `docs/apps/onboarding.md` (visão leiga, "Os capítulos não existem no servidor", testes, pegadinha de capítulos) e frases curtas em `architecture.md` (linha 38) e `index.md`.

**Why:** na spec 043 `estadoDosCapitulos`, `abaAoEscolherCapitulo` e `ItemCapitulo` saíram de `capitulos.ts` (viraram `itensDaTrilha`, `proximaQueFalta`, `posicaoNaTrilha`); o componente `Capitulos` ficou sem uso na tela (só vitrine).
**How to apply:** `grep -rn "estadoDosCapitulos\|abaAoEscolherCapitulo\|cartões de capítulo\|Etapas prontas" docs --exclude-dir=specs` antes de fechar. Continuar = próxima que falta (pula opcional e Revisão); Voltar = vizinha anterior.
