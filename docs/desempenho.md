# Dados de demonstração do painel de desempenho

O banco de desenvolvimento tem poucas conversas. Para apresentar a tela de desempenho da IA
(`/lojas/{id}/metricas`) existe um script que cria um histórico **inventado e realista**, sem
chamar LLM, STT, TTS nem ERP. Nomes, telefones, modelos e valores são fictícios.

## Comandos

```bash
cd backend
# popular a loja demo (30 dias até hoje; use --dias 60 para o painel mostrar também a comparação
# com o período anterior)
uv run python scripts/popular_metricas_demo.py --loja 00000000-0000-4000-8000-00000000de30 --dias 30
# mesmos dados sempre, trocando a semente
uv run python scripts/popular_metricas_demo.py --loja <uuid> --dias 30 --seed 7
# apagar só o que o script criou
uv run python scripts/popular_metricas_demo.py --loja <uuid> --remover
```

O script imprime um resumo (leads, conversas, mensagens e eventos por tipo, criados ou removidos).

## O que é gerado

Por dia: um volume com variação diária e de horário (picos no fim da manhã e à noite; domingo
fraco) de leads/conversas distribuídos no funil do kanban; mensagens do cliente, da IA e do
vendedor com horário; eventos `llm_uso` (tokens, cache e as três latências, plausíveis para o
modelo configurado em `LLM_MODEL`), `ferramenta` (alguns com `erro: true`), poucos `erro_llm`,
`limite_iteracoes` e `resposta_descartada`; handoffs por motivo (pedido do cliente, acordo
fechado, falha técnica e outros) com `etapa_mudou`, `dono_mudou` e `handoff_resumo` (o acordo
só existe nos handoffs de acordo fechado). Nada fica no futuro.

## Como é marcado e removido

Sem mudar o schema:

- todo lead criado tem o telefone `demo:NNNNNN` (prefixo que nunca é um telefone real); cerca de 80% nascem em `whatsapp` e 20% em `webchat`, e **os de `webchat` não aparecem no Desempenho nem no Kanban** desde a spec 057 (conversa do Simulador é excluída por canal; o script não foi alterado);
- todo evento criado tem `payload.demo = true`;
- conversas e mensagens nascem presas a esses leads (o `CASCADE` do banco as leva junto).

`--remover` apaga os eventos marcados e os leads `demo:`; leads, mensagens, eventos, vendedores e
configuração reais da loja ficam intactos. Rodar de novo (sem `--remover`) apaga o que o script
criou e recria, na mesma transação: não duplica e, com o mesmo `--seed`, gera os mesmos dados.

## Ganho fora do horário (a faixa do topo)

O topo da tela Desempenho mostra "**Enquanto sua loja estava fechada**": o que a IA atendeu fora do expediente da loja. É o número que o dono entende de primeira: "a IA trabalhou por mim de noite e no fim de semana". Aparece no bloco `fora_do_horario` de `GET /lojas/{id}/metricas` (`MetricasAgente`, [apps/painel-api.md](apps/painel-api.md#ganho-fora-do-horário-spec-053)); a conta é do domínio (`backend/app/domain/fora_do_horario.py`).

**De onde vem o "fora do horário".** Da grade de 7 dias que a loja cadastra em Ajustes > Horário da loja (`perfil_loja.horarios`). Sem grade, o bloco vem `null` e a tela mostra um convite para cadastrar. A grade **de hoje** vale para todo o período (não há histórico de horários), os instantes são lidos no fuso de Brasília (UTC−3 fixo) e feriados não entram. Abrir às 9h conta como aberto; fechar às 18h já é fora.

| Indicador (`fora_do_horario.*`) | Como é calculado |
|---|---|
| `conversas` | Conversas com **ao menos uma resposta da IA** (`mensagens` com `autor = 'ia'` e `direcao = 'saida'`) enviada com a loja fechada. Várias respostas na mesma conversa contam uma vez |
| `acordos` | Dessas conversas, os **leads distintos** com acordo fechado no período (os mesmos critérios dos KPIs de acordo) |
| `taxa_conversao` | `acordos / conversas` (0 a 1); `null` sem conversas |
| `fatia` | `conversas / conversas ativas` do período (0 a 1) |
| `espera_media_ms` | Média por conversa do tempo **da primeira resposta fora do horário até a próxima abertura** (o quanto o cliente teria esperado sem a IA) |
| `tempo_resposta_media_ms` | Média por conversa do tempo **da última mensagem do cliente até a primeira resposta da IA fora do horário** (conversa sem mensagem do cliente antes não entra) |
| `prontos_vendedor` | Leads distintos dessas conversas que a IA **passou ao vendedor** (evento `dono_mudou` com motivo) em instante fora do horário |

Cada um traz `valor`, `anterior` (o mesmo cálculo no período anterior, com a grade de hoje) e `variacao_pct`, como os demais indicadores. Exemplo da spec: 40 conversas fora do horário, 6 com acordo, 100 ativas no total = 6 vendas (15%) e 40% das conversas.

**Para a demonstração:** o script de dados de demonstração não mudou. A loja demo nasce com horário canônico (seg a sex 9h–18h e sáb 9h–14h no seed, domingo sem faixa) e o script gera picos de mensagens à noite, então a faixa deve aparecer com números plausíveis (confira na avaliação local); em outra loja é preciso cadastrar o horário antes. Rode `popular_metricas_demo.py` com `--dias 60` para ver também as setas de comparação.

## Segurança

- `--loja` é obrigatório.
- Usa `DATABASE_URL` (`.env`) ou `--database-url`.
- Recusa qualquer banco com cara de teste (porta 5433 ou nome `teste*`). A flag
  `--permitir-banco-de-teste` existe só para a suíte de testes.
- Loja inexistente: recusa sem criar nada (exit 2).
