# Tech-spec 064 — CD só pelo botão manual

- **PRD:** [prd.md](prd.md) · **Jira:** [EQ-498](https://otochpower.atlassian.net/browse/EQ-498) (tarefa simples, 1 commit de código)

## Mudança
- `.github/workflows/cd.yml`: sai o gatilho `workflow_run` (CI `completed` na `main`) e o `if` do job que filtrava o
  `conclusion == success`. O checkout passa a ser `${{ inputs.ref }}`. A decisão (`mudancas.py cd`) recebe sempre
  `--manual` (o botão sempre publica, como já era).
- `backend/scripts/mudancas.py` não muda (o modo sem `--manual` fica sem uso pelo CD).
- `backend/tests/unit/test_workflow_cd.py`: `test_so_o_botao_manual`, `test_checkout_do_ref_do_botao_com_historico`,
  `test_decisao_sempre_manual` no lugar dos testes do `workflow_run`.
- Depois do merge: `gh workflow enable CD` (o workflow foi desligado no GitHub antes do merge do PR #501).

## Documentação
CLAUDE.md (§2: etapa 6 e o item do CD; §5: linha do deploy), skill `/executar` (o merge não publica), `docs/deploy-vps.md`,
`docs/apps/infra.md`, `docs/architecture.md` (doc-sync), `context.md`.

## Riscos
- A produção fica para trás da `main` até o dono apertar o botão; o botão com `ref=main` publica tudo o que entrou
  desde o último deploy (e roda o eval de passo real se a conversa mudou nesse intervalo).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
