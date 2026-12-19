# PRD 064 — CD só pelo botão manual

- **Status:** aprovado em 2026-12-19 (pedido direto do dono)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-498](https://otochpower.atlassian.net/browse/EQ-498)

## Pedido original
> Quero que você desative esse CD rodando de forma automática. Quero testar tudo localmente primeiro.

## Problema
Desde a spec 012, o merge na `main` com o CI verde publica sozinho na VPS. O dono quer testar tudo no local antes de
publicar e decidir a hora do deploy. Desligar o workflow no GitHub resolve na hora, mas também trava o botão manual.

## Como deve funcionar
1. O merge na `main` não publica mais nada.
2. O deploy acontece só pelo botão manual (GitHub > Actions > CD > Run workflow), com os mesmos campos de hoje: `ref`
   (o que publicar) e o modo do eval de passo (`automatico`, `forcar`, `pular`).
3. O resto do deploy não muda: eval de passo real com teto de US$ 1,00 quando a conversa mudou, build do painel,
   envio pela chave do CD, rollback automático.

## Critérios de aceite
- [ ] **Dado** o `cd.yml` **então** o único gatilho é o botão manual.
- [ ] **Dado** um merge na `main` **então** o CD não roda.
- [ ] **Dado** o botão manual **então** ele publica como antes.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
