---
name: so-marca-sem-erro-spec-062
description: Onde propagar a spec 062 (PedidoSemModelo, status so_a_marca/modelo_ambiguo, condicao_citada) e que ela corrige texto da 060
metadata:
  type: project
---

Spec 062 (2026-12-18, EQ-469 com escopo da EQ-470): `PedidoSemModelo` em `application/agente/contexto.py`, `_sem_modelo` em `ferramentas/__init__.py`, `condicao_citada` e `so_marca` com condição em `domain/estoque.py`.

Onde propagou: `agente.md` (seção nova "Só a marca sem erro" depois das decisões da 060; linhas da 060 para `_modelo_da_loja`, `_passo_e_extras_do_erro`, mermaid, eval, pegadinhas corrigidas; tabela de erros, `_com_nova_tentativa`, `registrar_interesse`), `dominio.md` (seção 44), `architecture.md` (bullet após o da 060 + specs). Eval segue **57 casos** (só mudou um caso).

**Why:** a 060 descrevia o erro `ErroFerramenta` do só a marca; a 062 o trocou, então texto da 060 em `agente.md` precisou ser reescrito no lugar, não só acrescentado.
**How to apply:** ao mudar de novo o comportamento de uma spec anterior, `grep` pelas linhas da spec antiga e corrija-as no lugar.
