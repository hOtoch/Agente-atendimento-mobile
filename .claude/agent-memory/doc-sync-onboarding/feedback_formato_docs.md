---
name: formato-docs-modulo
description: Convenções de formato e armadilhas ao sincronizar docs/apps/*.md deste projeto
metadata:
  type: feedback
---

Em `docs/apps/<modulo>.md`, a seção "Specs relacionadas" vira lista com link relativo `../specs/NNN-slug/prd.md` (+ tech-spec); o texto padrão "(nenhuma ainda ...)" é substituído.

Rota pública nova com `{loja_id}` exige entrada em `PUBLICAS_COM_LOJA` de `backend/tests/unit/test_rotas_protegidas.py`; vale registrar em `docs/apps/canais.md`.

**Why:** a varredura de rotas quebra se a rota pública não estiver na lista.
**How to apply:** ao documentar rotas públicas, conferir esse teste e citar a pegadinha.

`context.md` e `docs/specs/**` aparecem como modificados no `git status` durante a sincronização porque o orquestrador edita em paralelo; não são alterações do doc-sync e não devem ser tocados.

Módulo novo (ex.: `docs/apps/onboarding.md`): além do doc, atualizar a linha na tabela de `docs/index.md` (coluna Código) e ajustar a coluna Código de `nucleo-backend` quando o arquivo novo cair em `db/` ou `infra/` (ex.: `db/onboarding.py`).

Contagens que ficam defasadas e precisam de conferência a cada sync: nº de routers de `main.py` (`architecture.md` seção 8 e `nucleo-backend.md`), nº de migrations (`architecture.md` seções 2 e 3.1, `database.md` seção 5, `nucleo-backend.md`), nº de arquivos de teste do front (`frontend.md` "Testes"). Em 2026-12-02 os docs ainda não cobriam a migration 0010 (M13: `rastro_turno`, `fotos_estoque`), o router `fotos`, o vigia e os comandos do cliente; ficou registrado como dívida em `database.md` e `architecture.md` (13.2).

`README.md` da raiz fala em "assistente de 9 passos" no onboarding; está fora da lista de arquivos do doc-sync, então só sinalizar ao orquestrador.

Desde 2026-12-03 o desenvolvimento é no WSL (`~/projetos/ps-power`). O clone de deploy em `D:\` e o `deploy.ps1` foram aposentados em 2026-12-06 (spec 012, M24): o deploy é o CD (`.github/workflows/cd.yml`). Instruções com `wsl -e ... /mnt/d` estão obsoletas. Comando de bateria rápida citado nos docs: `pytest -m "not integration" -n auto`. Seções de pegadinhas/dívidas são lista com marcadores (item novo no fim), nunca numerada. `README.md` (raiz) ainda cita `-m "not integration"` sem `-n auto` e `--host 0.0.0.0` "para a Evolution": fora da minha lista, sinalizar.

`README.md` (raiz, linha ~237) ainda chama a aba Loja de "Dados da loja e tom" e cita "jeito de falar" (desatualizado desde a spec 006, 2026-12-03): fora da minha lista, sinalizar.

Sync do M19 (2026-12-04): contagens defasadas encontradas e corrigidas: `architecture.md` seção 3 ("11 versões" de migrations), `dominio.md` cabeçalho (nº de arquivos de teste do domínio estava 19 e eram 39), `frontend.md` (71 arquivos de teste, eram 76 na main). Ao tocar `domain/`, `tests/` do front ou migrations, conferir com `ls | wc -l` em vez de somar/subtrair. Quando um doc de módulo (ex.: `perfil-atendimento.md`) muda de natureza (leitura de conversas -> formulário), reescrever o doc inteiro por script Python (head/body/specs) e depois `grep -rE` dos termos removidos em `docs/` e `CLAUDE.md` para pegar citações em architecture, deploy-vps, painel, onboarding, nucleo-backend e na tabela §5.

Sync do M21 (2026-12-04): contagem de `domain/` no cabeçalho de `dominio.md` exclui `__init__.py` (`ls app/domain/*.py | wc -l` menos 1); testes do domínio = `ls tests/unit/domain/test_*.py | wc -l`. O front ficou em 75 arquivos de teste. A tech-spec de uma task pode divergir do código (a 009 supunha `mensagens.enviada`, que não existe; prometia "rótulo `ia_retornou` no rastro", não implementado): sempre confirmar no código e registrar a divergência como pegadinha. Texto de ajuda da UI também pode divergir do comportamento (dica do prazo do retorno diz "a partir da última mensagem do vendedor"; o código conta da 1ª mensagem do cliente sem resposta). Nomes de testes citados na spec nem sempre existem: listar com `grep "^def test"` antes de citar.

Sync do M22 (2026-12-05): mudança de número que se espalha (teto do roteiro US$ 0,50 -> 0,70; 18 -> 21 casos) aparece em painel, architecture (3 lugares), deploy-vps, infra, nucleo-backend, perfil-atendimento e CLAUDE.md §1.6/§5: usar `grep -rnoE "18 casos|0[,.]50"` e atenção para falsos positivos (preço de LLM em `dominio.md`, `3.100,50` em `estoque-erp.md`). O orquestrador já edita o CLAUDE.md (§1.6 e §5) no mesmo PR; conferir em vez de reescrever. Seção "Roteiro da Power com 18 casos (M21)" do `agente.md` é histórica: acrescentar uma seção M22 ao lado, não renomear. A tech-spec 010 diverge do código no formato de `estimativa_troca.diferenca` (código tem `aparelho` e `troca_cobre_o_aparelho`): confirmar sempre no código.

Sync do M23 (2026-12-05, spec 011): `domain/catalogo.py` e `application/agente/turno/perguntas.py` não tinham nenhuma menção em `dominio.md`/`agente.md` antes; passaram a ter (seção 23 do dominio, linha na tabela de arquivos e seção "Catálogo limpo e perguntas laterais (M23)" do agente). Ao tocar arquivo do código, `grep -rn "<arquivo>" docs/` antes de assumir que já está documentado. O OpenAPI vive em `frontend/src/lib/api/openapi.json` (a tech-spec 011 dizia `backend/openapi.json`) e a regra do débito está em `passo-preco.tsx` (spec dizia `passo-pagamento`): a seção "Decisões da implementação" da própria spec registra as divergências, ler ela antes de documentar. Contagens do M23: migrations 15 (architecture 2 lugares, nucleo-backend, database), domain/ segue 40 arquivos e 43 testes, front 75 testes (nenhum arquivo novo).

Sync do M24 (2026-12-06, spec 012): o deploy deixou de ser script local e virou CD no GitHub (`cd.yml`, receptor `infra/prod/receber-deploy.sh`, decisor `backend/scripts/mudancas.py`); `docs/deploy-vps.md` e o CLAUDE.md já vêm atualizados pelo orquestrador, conferir em vez de reescrever. Ao mudar de natureza um deploy/CI, fazer `grep -rnE "deploy\.ps1|clone de deploy|PowerShell|-TetoUS|-SemRegressao|test_deploy_ps1" docs CLAUDE.md infra` para achar restos (o `docs/apps/infra.md` tinha ~15). `mudancas.py` pertence à linha `infra.md` do `docs/index.md` (coluna Código), não ao nucleo-backend. Pegadinhas antigas sobre o `deploy.ps1` foram removidas (não renumeradas) porque o código sumiu.

Sync do M25 (2026-12-07, spec 013): módulo novo `docs/apps/qualidade-ia.md` (domínio `qualidade/` + `anonimizar.py`, application, `db/qualidade_*.py`, router, cron `analisar_qualidade`, tela `/qualidade` só equipe). Arquivos que pertencem a dois docs (ex.: `domain/qualidade/` em dominio e qualidade-ia; `frontend/` inteiro em frontend) ganham nota na coluna Código do `index.md`. Contagens que mudaram: migrations 16 (architecture 2 lugares, nucleo-backend 2, database), routers 20 (architecture seção 8, nucleo-backend 2 lugares), `domain/` 41 arquivos + pacote `qualidade/`, testes do domínio 44 + 2, front 80 testes (`find src -name "*.test.ts*" | wc -l`). A tech-spec cita `tests/integration/test_qualidade_sql.py` que não existe (são `test_qualidade_{fonte,gravacao,consulta}.py`): listar com `ls` antes de citar nomes de teste. `database.md` ganhou seção 3.20 (3 tabelas juntas) e atualizou "19 tabelas" para 22. O `CLAUDE.md` §5 recebeu 2 linhas (`equipe.py`, `qualidade.py`).
