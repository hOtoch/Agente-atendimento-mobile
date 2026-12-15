---
name: refatoracao-tela-ajustes
description: Onde propagar uma mudança visual na tela Ajustes (spec 041: cartões viraram blocos + painel) e a contagem de testes do front
metadata:
  type: project
---

A tela Ajustes (`/configuracoes`) é citada em muitos docs além de `painel.md` e `apps/frontend.md`: `apps/horario-ia.md`, `apps/apontamentos.md`, `apps/estoque-erp.md` (só Specs relacionadas), `mercadophone.md` (passo "Colar em Ajustes"), `roteiro-demo.md` (item do follow-up) e `architecture.md` (linha do módulo Horário da IA). Rode `grep -rn "cartão\|Ajustar conexão\|Ajustar detalhes" docs --exclude-dir=specs` antes de fechar.

**Why:** na spec 041 os cartões viraram blocos na grade + `PainelAjuste`; só os `*Painel` são usados na página e os componentes de cartão antigos ficaram como código morto (registrado como dívida em `frontend.md`).
**How to apply:** ao documentar uma mudança de UI de Ajustes, diga "bloco" para a grade e "painel" para o conteúdo; a contagem de arquivos de teste do front (`frontend.md` "Testes") é conferida com `find src -name "*.test.ts*" | wc -l` (143 após a spec 041; 144 após a spec 043).
