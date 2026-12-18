---
name: estoque-fotos-erp-058
description: Onde propagar a spec 058 (estoque travado pela conexão ERP salva, origem, etapa "Estoque e fotos") e contagem do front
metadata:
  type: project
---

A spec 058 (EQ-446 a EQ-448) é sem migration nem rota nova. Tocou: `apps/config-loja.md` (dono: rotas, checklist, pegadinha da trava), `apps/onboarding.md` (tabela das abas), `apps/estoque-erp.md` (nota na pegadinha "Planilha e ERP se sobrescrevem"), `apps/frontend.md` (`quadro-estoque-erp.tsx`, `GRADE_MAPEAMENTO` removida, 169 testes), `painel.md` (etapa 8 e parágrafo novo) e `architecture.md` (13.2 e 13.3).

**Why:** a regra "loja com ERP" mudou de `erp_configurado` (sempre falso na composição) para a conexão salva; a pegadinha antiga "O checklist nunca vê o ERP" ficou parcialmente falsa e foi reescrita, não apagada.
**How to apply:** `grep -rn "mapeamento-sku\|GRADE_MAPEAMENTO\|Estoque e SKU" docs` acha restos; as rotas `config/mapeamento-sku` seguem existindo, só o painel deixou de chamá-las.
