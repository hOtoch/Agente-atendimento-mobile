---
name: whatsapp-conexao-spec-051
description: Onde propagar mudanças da conexão do WhatsApp (spec 051): permissão do admin geral, features/whatsapp, bloco em Ajustes
metadata:
  type: project
---

Spec 051 reverteu a regra "WhatsApp é só leitura para o admin geral": o `router_loja` de `whatsapp` usa `loja_autorizada_admin_altera`. Frases dessa regra viviam em `docs/apps/{onboarding,auth,dominio,canais}.md`, `docs/architecture.md` (linhas das dependências e da tabela do admin) e `docs/painel.md` ("Só leitura onde há cliente do outro lado"). Ao mudar de novo, greppar "só leitura" + "WhatsApp".

A tela vive em `frontend/src/features/whatsapp/` (documentada em `docs/apps/frontend.md`, seção `features/whatsapp`); `passo-whatsapp.tsx` é só invólucro. O bloco WhatsApp de Ajustes eleva as contagens: Ajustes tem 11 blocos (`painel.md` e `frontend.md`); testes do front: 150 arquivos.

**Why:** a contagem de blocos de Ajustes estava defasada (9 no frontend.md, 10 no painel.md) antes da spec 051.
**How to apply:** ao somar um bloco em Ajustes, conferir as duas contagens e a lista de `IdPainel` em `frontend.md`.
