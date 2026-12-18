---
name: project-simulador-fora-painel
description: Spec 057 - conversa do Simulador (canal webchat) filtrada na leitura; onde propagar e divergências com a tech-spec
metadata:
  type: project
---

Spec 057 (2026-12-17, EQ-437/438/439): `e_conversa_de_teste(canal)` em `application/simulador/conversa_de_teste.py`, aplicada em `CasosPainel._visiveis`, `FiltroEventosPainel` (SSE de todo papel; renomeado de `FiltroEventosVendedor`), `NotificarVendedorNoHandoff` (sai cedo) e `LeitorMetricasSql` (`CANAL_SIMULADOR`). Sem migration, router, comando ou doc novo; contagens intactas.

Propagação: `simulador.md` (seção própria + pegadinhas), `painel-api.md` (arquivos, rota `eventos`, diagrama SSE, pegadinhas), `atendimento-handoff.md`, `architecture.md` (linhas ~431, ~678, 13.2/13.3), `nucleo-backend.md` (2 frases do SSE), `painel.md` (Hoje, Quadro e Lista, Simulador, Desempenho), `desempenho.md`, `database.md` (`leads.canal`).

**Why:** divergência spec x código: a tech-spec diz que os leads `demo:` continuam no Desempenho, mas `popular_metricas_demo.py` gera ~20% em `webchat`, que somem. Também `RepositorioPainelEmMemoria.adicionar_lead` tem `canal=WEBCHAT` por padrão (armadilha em teste novo).
**How to apply:** `grep -rn "FiltroEventosVendedor" docs` deve ficar só em specs; ao tocar listagem de leads, conferir se passa por `_visiveis`.
