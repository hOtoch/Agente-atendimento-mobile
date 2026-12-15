---
name: doc-contagens-repetidas
description: Números que se repetem em vários docs (contagem de casos do eval de passo) e precisam ser trocados juntos; e armadilhas de grep ao sincronizar
metadata:
  type: reference
---

A contagem de casos do eval de passo (45 até a spec 037, 48 depois) aparece em: `CLAUDE.md` (§1.6 duas vezes e tabela §5), `docs/deploy-vps.md` (2 lugares),
`docs/architecture.md` (3), `docs/apps/agente.md` (arquivos do eval, "Hoje são N casos", críticos/desejáveis/rubrica, testes do CLI),
`docs/apps/perfil-atendimento.md` (visão leiga, tabela de `--testar`) e `docs/painel.md` (2). Custos medidos históricos
(ex.: "EQ-221, 45 casos") ficam como estão: são medida de época, não contagem atual.
Para recontar: `ls backend/evals/passo/casos | wc -l` e ler `gravidade`/`rubrica` dos JSON.

Armadilha: `grep pendencias` casa com `dependencias`; use `\bpendencias\b`. `ugrep` estoura em regex com `.{0,80}` e acentos: use python.
O `agente.md` é longo e cheio de histórico por marco (M34, M35...): corrija os fatos que mudaram nas seções antigas e acrescente uma seção nova
(com a spec no título) antes de "Catálogo limpo e perguntas laterais"; âncora de seção = título em minúsculas com hífens.

Migration nova (ex.: 0027, spec 038): trocar a contagem em `architecture.md` (2 lugares: stack e pasta `migrations/`), `apps/nucleo-backend.md`
(linha de `models.py`, linha "0001..00NN" com o número por extenso, tabela de migrations, linha do `RepositorioConexaoErpSql` se mudou),
`database.md` (cabeçalho "0001 a 00NN", tabela de migrations, ER e seção da tabela). Contagens de arquivos de `dominio.md` (cabeçalho, domain/ e tests/unit/domain/)
e de testes do `frontend.md` ("N arquivos `*.test.ts(x)`") já estavam defasadas: recontar com `ls` e `find` sem o `__init__.py`.
Âncoras entre docs: título da seção em minúsculas, sem pontuação, com hífens (ex.: `#11-taxas-da-maquininha-vindas-do-erp-spec-038`).

Fluxo de merge: o texto "o merge na `main` é o deploy" aparece em `docs/apps/infra.md` (pegadinhas) com a frase sobre "portão humano"; desde 2026-12-15 o dono avalia a branch no local antes do merge (CLAUDE.md §2). Conferir essa frase se o fluxo mudar de novo.

Módulo com doc próprio dentro de uma área existente (ex.: `docs/apps/cadastro-erp.md`, spec 042, saiu de `estoque-erp.md`): além da linha nova em `docs/index.md`, tirar os arquivos da coluna **Código** do doc-mãe quando forem exclusivos (`nucleo-backend` lista `infra/` e `db/` por exclusão: acrescentar `cadastro_erp.py`/`sugestao_cadastro.py` nas duas listas) e acrescentar a linha em `architecture.md` seção 5 (tabela e diagrama), 6.1/6.2, 9 (cron) e 11.1 (variáveis, mais a linha "comentadas" do 11.2). A tabela §5 do `CLAUDE.md` também cita os crons do worker na linha "Subir worker".
