---
name: project-nome-opcao-unica
description: Spec 048 (nome antes do valor, opção única confirmada): onde propagar, contagens e armadilhas de numeração do eval
metadata:
  type: project
---

Spec 048 (2026-12-16, EQ-342..345): `domain/estoque_escolha.py` (novo), `valores_liberados`/`nome_a_pedir` em `nome_cliente.py`, estado `nome_pedido_na_mensagem` (substitui `nome_perguntado`) e `opcao_unica_oferecida`. Sem migration, router ou doc novo; propagou para `agente.md` (seção nova antes de "Catálogo limpo"), `dominio.md` (seção 39), `database.md` (campos do JSON), `architecture.md` (bullet no 7.2, 13.3), e contagem do eval em CLAUDE.md §5, painel, deploy-vps, curadoria-eval, architecture.

**Why:** o eval passou de 48 para 51 casos (3 novos com origem `apontamento:2026-12-15#N`, mas nome de arquivo `cenario_*`): por arquivo são 31 roteiro, 17 cenario, 3 real; por origem 31/14/6. Críticos 45, desejáveis 6, com rubrica 42, sem 9.
**How to apply:** ao recontar, usar a `origem` do JSON, não o prefixo do arquivo. O CLAUDE.md §1.6 também diz "48 casos" e é do orquestrador: sinalizar. Contagens: `domain/` 62 arquivos, testes do domínio 65.
