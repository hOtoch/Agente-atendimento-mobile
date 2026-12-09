# PRD 022 — Mais conversas simultâneas (resposta mais rápida no pico)

- **Status:** aprovado em 2026-12-09
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** issue única #382

## Pedido original
> Ao testar com mais de 30 conversas simultaneas, o tempo de resposta da IA foi para em media 40 segundos, isso se da ao fato de termos apenas um worker rodando?

Depois da análise: "pode abrir a task com /nova-task".

## Problema
No teste de 2026-12-09 (12:31 às 12:44 em Brasília, simulador, 277 respostas da IA em ~200 conversas), o cliente esperou
em média **38,6 s** pela resposta (metade passou de 29,6 s; 10% passaram de 71,8 s). Medido no rastro de cada resposta:

| Parte | Média | O que é |
|---|---|---|
| Espera na fila | ~20 s (p90 ~50 s) | a conversa esperando uma vaga no worker |
| Janela de agrupamento | 10 s fixos | o sistema espera o cliente parar de escrever |
| Resposta da IA | 8,8 s | quase tudo é espera pela OpenAI (8,4 s, em média 3,6 chamadas) |

O worker atende no máximo **10 conversas ao mesmo tempo** (padrão da biblioteca da fila, nunca configurado): o pico
medido foi exatamente 10. Da 11ª em diante a conversa espera na fila, embora a VPS fique quase sem uso, porque o
worker passa 95% do tempo esperando a OpenAI. Um segundo worker resolveria, mas gasta RAM e não ganha processador
(a VPS tem 1 núcleo); aumentar as vagas do worker resolve sem custo de máquina.

Há uma dúvida a tirar antes: se cada conversa segura uma conexão com o banco durante a espera pela OpenAI, o limite
passa a ser as 15 conexões do worker e a fila só muda de lugar.

## Objetivo
No pico (30 ou mais conversas ao mesmo tempo), a resposta chegar em ~15 s em média (6 s de janela + ~9 s da IA), sem
fila, sem gastar mais com a OpenAI por resposta e sem mudar a máquina.

## Quem usa
Cliente final (WhatsApp e chat web), que espera menos; dono da loja, que vê a IA respondendo rápido mesmo em dia cheio.

## Como deve funcionar
1. O worker passa a atender até **40 conversas ao mesmo tempo** (antes 10). O número pode ser mudado no `.env` do
   servidor (`WORKER_MAX_JOBS`), sem código.
2. A janela de agrupamento cai de **10 s para 6 s** (continua ajustável no `.env`, `FILA_JANELA_S`).
3. Enquanto a IA pensa, a conversa **não ocupa conexão com o banco**: só usa o banco para ler e gravar.
4. Cada resposta passa a registrar **quanto tempo esperou na fila**, para o próximo diagnóstico sair direto dos dados.
5. O deploy aplica tudo sozinho (valores novos são o padrão no código; não é preciso mexer no `.env` da VPS).

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| 30 clientes escrevem no mesmo minuto | as 30 conversas são atendidas ao mesmo tempo; nenhuma espera vaga |
| 50 clientes escrevem no mesmo minuto | 40 em andamento, 10 esperam vaga (a fila continua existindo acima de 40) |
| Cliente manda "oi", 4 s depois "quero um iPhone" | uma resposta só, para as duas mensagens (4 s < 6 s de janela) |
| Cliente manda "oi", 8 s depois "quero um iPhone" | pode sair uma resposta ao "oi" antes; se a IA ainda estiver gerando quando a 2ª chega, a resposta é descartada e sai uma só para as duas (regra de descarte de hoje, até 2 seguidas) |
| Uma mesma conversa com mensagens novas durante a resposta | nunca duas respostas da IA ao mesmo tempo na mesma conversa (trava por conversa, como hoje) |
| Dono põe `WORKER_MAX_JOBS=20` no `.env` | o worker passa a atender no máximo 20 depois de reiniciar |
| Resposta que esperou 12 s por uma vaga | o rastro dela registra ~12 s de fila |
| Resposta que não esperou vaga | o rastro registra 0 s de fila |

## Casos de borda
- **A OpenAI recusa por excesso de chamadas no pico** (limite da conta) → comportamento de hoje: tenta de novo e, se
  continuar recusando, responde com o modelo reserva (`gpt-4o-mini`). Nenhuma mensagem fica sem resposta.
- **Mais de 15 conversas querendo o banco no mesmo instante** → a 16ª espera alguns milissegundos por uma conexão
  livre (leitura e gravação são rápidas); não dá erro.
- **Worker reinicia no meio do pico** (deploy) → até 40 conversas são refeitas em vez de 10; nenhuma mensagem se perde
  (a trava expira em 120 s e a próxima rodada responde).
- **Valor inválido no `.env`** (`WORKER_MAX_JOBS=0`, negativo ou texto) → o worker não sobe e diz o motivo no log, em
  vez de rodar com um valor estranho.

## Fora do escopo
- Mais workers ou máquina maior (continua 1 worker na VPS de 1 vCPU).
- Diminuir as chamadas à OpenAI por resposta (3,6 em média): é o próximo passo, em outra task.
- Mostrar o tempo de fila no painel de Desempenho (fica só no rastro).
- Testar o limite da conta da OpenAI de forma automática (o dono confere no painel da OpenAI).
- Corrigir os outros pontos do diagnóstico do WhatsApp do mesmo dia (conversa do número da loja consigo mesmo, aviso de
  desconexão, envios a números de demonstração).

## Critérios de aceite
- [ ] **Dado** o worker com a configuração padrão **quando** ele sobe **então** atende até 40 conversas ao mesmo tempo.
- [ ] **Dado** `WORKER_MAX_JOBS=20` no ambiente **quando** o worker sobe **então** atende até 20; **e** com `0`, negativo ou texto, o worker não sobe.
- [ ] **Dado** a configuração padrão **quando** o cliente para de escrever **então** a rodada começa 6 s depois da última mensagem (não 10).
- [ ] **Dado** uma conversa sendo respondida **quando** a IA está sendo chamada **então** nenhuma conexão do banco está ocupada por essa conversa.
- [ ] **Dado** uma resposta enviada **quando** se olha o rastro dela **então** existe o tempo de fila (0 quando não esperou vaga).
- [ ] **Dado** o teste de carga sem custo (IA simulada com ~8,4 s por resposta, o volume do teste de 2026-12-09) **quando** roda com 10 e com 40 vagas **então** com 40 a espera na fila some (p95 da fila perto de 0) e nenhuma mensagem se perde ou duplica; resultado registrado em `docs/black-friday.md`.
- [ ] **Dado** o deploy em produção **quando** o dono repete o teste de 30+ conversas **então** a média cai de ~39 s para perto de 15 s.

## Questões em aberto
- Limite de chamadas da conta da OpenAI para o `gpt-6-luna` — suposição adotada: aguenta ~16 chamadas/s no pico
  (40 conversas × 3,6 chamadas ÷ 8,8 s); se não aguentar, o modelo reserva cobre e o dono baixa `WORKER_MAX_JOBS` no `.env`.
- A janela de 6 s substitui a decisão de 2026-11-22 (10 s, por causa de mensagens picadas com 3 a 7 s de intervalo) —
  suposição adotada: o descarte de resposta (feito junto com aquela decisão) segura os casos entre 6 e 10 s; o custo é
  um pouco mais de IA descartada. Registrar a decisão nova no `context.md` §10.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-09 | Rascunho inicial |
