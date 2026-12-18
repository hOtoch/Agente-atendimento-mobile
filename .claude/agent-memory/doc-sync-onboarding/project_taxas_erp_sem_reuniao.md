---
name: taxas-erp-sem-reuniao-061
description: Onde propagar a spec 061 (botão puxar taxas do ERP, fim do "vou ver isso na reunião", coluna abas_adiadas órfã) e o grep de restos
metadata:
  type: project
---

A spec 061 (EQ-465 a EQ-468) é sem migration. Tocou: `apps/onboarding.md` (dono do fim das abas adiadas: tabela das abas sem a coluna "Adiável?", rotas 3), `apps/dominio.md` (`ABAS_ADIAVEIS`, `EstadoAba`), `apps/estoque-erp.md` (dono do `PuxarTaxasErp` e da rota `puxar-erp`, seção 11), `apps/config-loja.md` (`erp_conectado`), `apps/frontend.md` (`escolha-do-modo.tsx`, `origem-taxas.tsx`, 170 testes), `database.md` (3.18 e ER), `painel.md`, `mercadophone.md`, `architecture.md` (13.2, 13.3 e tabela de integração) e `nucleo-backend.md`.

**Why:** a coluna `onboarding_lojas.abas_adiadas` ficou no banco/modelo sem uso (rollback do CD), então vários docs a citam de propósito como "sem uso".
**How to apply:** `grep -rnE "adiad|AdiarReuniao|ABAS_ADIAVEIS|adiar-reuniao|Vou ver isso" docs --exclude-dir=specs` acha restos (ignore "adiado" de job do arq e `passo_adiado`). Contagens: front 170 testes, rotas de onboarding 3, `ESCRITAS_DO_ADMIN` inalterado (troca de rota).
