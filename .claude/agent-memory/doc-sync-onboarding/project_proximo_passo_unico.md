---
name: proximo-passo-unico-spec-052
description: Onde propagar a spec 052 (decisor do próximo passo, objetivo do turno) e as contagens que mudaram; seções históricas do agente.md ganham nota "Superado"
metadata:
  type: project
---

Spec 052 (2026-12-17, EQ-389): `domain/proximo_passo.py` (`decidir`), `turno/objetivo.py` no lugar do gancho `pergunta_final`, `ResultadoFerramenta.passo`, `ResultadoEntrada.candidatos`, `ContextoTurno.objetivo`, eventos `objetivo_nao_cumprido` (tabela `eventos`) e `objetivo_do_turno` (só rastro).

Onde propagar: `dominio.md` (seção 41 nova, antes de "Fluxos principais"; linhas de `pergunta_pendente`/`perguntas_resposta`/`repeticao.padrao`; seção 27), `agente.md` (seção "Próximo passo único..." antes de "Catálogo limpo"; notas "Superado pela spec 052" nas seções históricas M20, M28, M29, spec 037 e 050 e nas pegadinhas M20/M28/M29/M35; célula de cada ferramenta com `proxima_pergunta`), `architecture.md` (7.2 bullet, 13.2, 13.3, diagrama), `database.md` (tabela de tipos de evento e linhas `nome_perguntado`/`uso_perguntado` do estado), `qualidade-ia.md` (a checagem `mais_de_uma_pergunta` vê o que o corte escondia), `roteiro-demo.md` (cenário "oi" agora pergunta o nome).

Contagens após a spec: `domain/` 65 arquivos, testes do domínio 68, eval de passo 51 casos (45 críticos, 6 desejáveis, 41 com rubrica, 10 sem). O 49 aparece em `CLAUDE.md` §1.6 (do orquestrador, sinalizar) e §5 (meu), `deploy-vps.md`, `painel.md`, `curadoria-eval.md`, `architecture.md` (2), `agente.md` (vários).

`docs/levantamentos/` (levantamento 2026-12-17) não estava linkado: entrou na tabela "Documentos gerais" do `index.md`.

**Why:** a mudança remove código que a documentação antiga descreve em muitos lugares (`pergunta_final`, `proxima_pergunta`, `uma_pergunta`).
**How to apply:** `grep -rnE "pergunta_final|proxima_pergunta|PRÓXIMA PERGUNTA|pergunta_acrescentada" docs` após mexer; deixar só as menções históricas com nota. Dívidas registradas: `_comum._situacao` e `_com_formas_na_pergunta` mortos, `pergunta_da_retirada` sem chamador, rubrica do caso `cenario_so_oi_t1` ainda fala em "qual aparelho" (a 1ª resposta sem nome agora pergunta o nome).
