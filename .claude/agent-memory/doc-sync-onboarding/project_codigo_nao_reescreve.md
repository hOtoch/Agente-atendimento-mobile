---
name: codigo-nao-reescreve-spec-054
description: Onde propagar a spec 054 (ganchos viram verificadores, rede minima dos valores, conferencia_nao_cumprida) e armadilha de checagem da qualidade
metadata:
  type: project
---

Spec 054 (2026-12-17, EQ-408): `troca_presumida`, `repeticao` e `retorno` viraram verificadores (`falta`); `retorno.antes` dá a `frase_retorno` como fato e ela é zerada em `_Turno._entregar`; `preco_pedido`/`cor_mais_barata` só acrescentam (`domain/perguntas_resposta.inserir_antes_da_pergunta`); `ameaca.processar` só passa ao vendedor; evento `conferencia_nao_cumprida`.

Onde propagar: `agente.md` (seção nova "O código não reescreve a resposta da IA (spec 054)" depois da 052; notas "Superado pela spec 054" em Troca presumida, Preço na hora e Retorno da IA; linhas da tabela de arquivos e da repetição; ordem dos ganchos na linha do "Ciclo de uma rodada"; pegadinhas ao fim), `architecture.md` (7.2, 13.2, 13.3, linha do cron `retorno_ia`), `database.md` (tabela de eventos e `frase_retorno`), `dominio.md` (`perguntas_resposta`, seção 37, dívida da divisão por " e "), `atendimento-handoff.md` (frase de retorno, 2 lugares).

Armadilha: `domain/qualidade/checagens.py::mais_de_uma_pergunta` NÃO usa `domain/perguntas_resposta` (conta "?" por regex); não escrever que a mudança da contagem emendada afeta a análise da qualidade.

**How to apply:** `grep -rnE "retorno\.processar|tirar_troca_presumida|saida_corrigida" docs` depois de mexer nos ganchos de saída; sem migration, rota, variável ou comando novo (CLAUDE.md §5 intacto). Dívida: `domain/repeticao.sem_frases` e `domain/abertura.separar_abertura` sem chamador em produção.
