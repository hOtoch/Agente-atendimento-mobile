# PRD 053 — Ganho fora do horário no Desempenho e horário da loja em grade

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-401](https://otochpower.atlassian.net/browse/EQ-401)

## Pedido original
> Quero fazer mais um ajuste visual, agora na aba de desempenho. Precisamos deixar evidente o ganho do lojista no horário não comercial, exibindo o número de conversas respondidas fora do horário de trabalho dele, além da conversão, etc.

## Problema
A aba Desempenho mostra quanto a IA atende, mas não separa o que ela fez com a loja fechada, que é justamente o atendimento que o lojista não faria sozinho. O dono não enxerga esse ganho.

Para medir "fora do horário" o sistema precisa saber o horário da loja, e hoje não sabe: cada loja escreve o horário de funcionamento em texto livre (ex.: "Segunda a sexta: 9h às 19h", "Domingo e feriados: Fechado"), e o código só entende o formato `seg: 09:00-18:00`. Nas lojas reais, o horário escrito não é lido por nada que dependa dele (retirada na loja, "a loja está aberta agora?", retorno da IA).

## Objetivo
1. A loja cadastra o horário de funcionamento numa grade (dia a dia, abre e fecha), que passa a ser o horário que a IA usa e informa ao cliente.
2. O topo da aba Desempenho mostra, em destaque, o que a IA fez enquanto a loja estava fechada: conversas atendidas, quanto disso virou venda, a fatia do total, a espera que o cliente teria e quantos clientes ficaram prontos para o vendedor.

## Quem usa
Dono da loja (gerente) no painel: cadastra o horário em Ajustes (e no Onboarding) e lê o Desempenho. O cliente final percebe a mudança só porque a IA passa a responder sobre horário com os dados da grade.

## Como deve funcionar
**Horário da loja (grade)**
1. Em **Ajustes**, um bloco novo **Horário da loja** abre um painel lateral com os 7 dias. Cada dia tem um botão aberto/fechado e os campos "abre" e "fecha" (o mesmo jeito do bloco Horário da IA). Abaixo, um campo curto opcional **Observação** (ex.: "Feriados: fechado").
2. No **Onboarding**, o passo do perfil da loja troca a tabela de texto de horários pela mesma grade.
3. Ao salvar, a IA passa a usar a grade na próxima mensagem: para dizer o horário ao cliente, para saber se a loja está aberta agora, para sugerir horário de retirada e para o retorno da IA. A observação é informada ao cliente junto com o horário.
4. Na publicação, o sistema converte sozinho o horário que cada loja já escreveu ("Segunda a sexta: 9h às 19h" vira seg a sex 09:00–19:00). O que não der para entender fica como está (a IA continua usando o texto antigo) e a grade aparece vazia mostrando o texto antigo, pedindo para a loja refazer.

**Destaque no Desempenho**
5. No topo da aba, acima da Visão geral, uma faixa **"Enquanto sua loja estava fechada"** com os números do período escolhido, cada um com a seta de comparação com o período anterior:
   - **Conversas atendidas fora do horário** (número principal);
   - **Viraram venda** (quantas e a taxa de conversão dessas conversas);
   - **Fatia do total** ("38% das conversas atendidas no período");
   - **Espera evitada**: quanto tempo, em média, esses clientes esperariam até a loja abrir, ao lado do tempo médio que a IA levou para responder;
   - **Prontos para o vendedor**: quantos desses clientes a IA transferiu ao vendedor com a loja fechada (para atender na abertura).
6. Loja sem horário cadastrado na grade: a faixa aparece com o convite "Cadastre o horário da sua loja para ver quantos clientes a IA atendeu com a loja fechada" e um botão que abre o bloco Horário da loja em Ajustes. Nenhum número estimado.

## Regras de negócio (com exemplos)
Loja de exemplo: seg a sex 09:00–18:00, sáb 09:00–13:00, domingo fechado. Horas no horário de Brasília.

| Situação | Resultado esperado |
|---|---|
| A IA respondeu o cliente numa terça às 21h10 | A conversa conta como atendida fora do horário |
| A IA respondeu numa terça às 17h59 | Dentro do horário (fecha às 18:00; 18:00 em ponto já é fora) |
| A IA respondeu às 09:00 em ponto de segunda | Dentro do horário (a hora de abrir já conta como aberta) |
| A IA respondeu no sábado às 15h ou no domingo a qualquer hora | Fora do horário |
| Na mesma conversa a IA respondeu às 22h e de novo às 10h do dia seguinte | Conta **uma** conversa fora do horário |
| Só o vendedor respondeu às 22h (a IA não) | Não conta: o ganho medido é o da IA |
| Conversa atendida fora do horário na sexta 23h; o vendedor fechou o acordo no sábado 10h, dentro do período | Conta como venda (acordo fechado no período, a qualquer hora; mesma regra de "acordo fechado" que a tela já usa) |
| 40 conversas fora do horário, 6 com acordo | Viraram venda: 6 (15%) |
| 40 conversas fora do horário de 100 conversas atendidas no período | Fatia do total: 40% |
| Primeira resposta da IA fora do horário numa terça às 21h | Espera evitada dessa conversa: 12 h (até a abertura de quarta às 09:00). Na faixa, a média das conversas do período |
| Primeira resposta fora do horário no sábado às 14h | Espera evitada: 43 h (até segunda às 09:00) |
| Handoff da IA para o vendedor numa conversa fora do horário, às 23h | Conta em "Prontos para o vendedor" (cliente distinto, uma vez) |
| A loja mudou o horário hoje | Todo o período mostrado (inclusive o passado) é recalculado com a grade atual |
| Grade salva: seg a sex 09:00–19:00, sáb 09:00–17:00, dom fechado, observação "Feriados: fechado" | A IA responde ao cliente "segunda a sexta das 9h às 19h, sábado das 9h às 17h; domingo fechado. Feriados: fechado" (com as palavras dela) |
| Texto antigo "Segunda a sexta": "9h às 19h", "Sábado": "9h às 17h", "Domingo e feriados": "Fechado" | Convertido para seg–sex 09:00–19:00, sáb 09:00–17:00, dom fechado e a observação "Feriados: fechado" |
| Texto antigo "Seg a sáb comercial" | Não convertido: a IA continua com o texto; a grade aparece vazia com o texto antigo e o pedido para refazer; o Desempenho mostra o convite |

## Casos de borda
- Período sem nenhuma conversa fora do horário (com grade cadastrada) → a faixa mostra 0 e "Nenhum cliente escreveu com a loja fechada neste período"; taxas sem base aparecem como "—", nunca 0% inventado.
- Grade com todos os dias fechados → não pode salvar (pelo menos um dia aberto), como no Horário da IA.
- Hora de fechar antes ou igual à de abrir → não pode salvar, com a mensagem no campo.
- Faixa que passa da meia-noite (ex.: 18h às 2h) → não suportada nesta entrega (a grade não permite).
- Loja com IA em horário próprio (Horário da IA) → nada muda na conta: só entra o que a IA de fato respondeu.
- Espera evitada sem nenhum dia aberto nos 7 dias seguintes → impossível com a grade válida (ao menos um dia aberto).
- Conversa removida pelo "resetar" → sai das contas (como já acontece com o funil).
- Admin geral olhando a loja → vê a faixa igual ao gerente; o vendedor não vê o Desempenho (como hoje).

## Fora do escopo
- Feriados e datas especiais nas contas (a observação é só texto para o cliente).
- Mais de uma faixa por dia (ex.: fechar para almoço) e faixa que passa da meia-noite.
- Histórico de horários (a grade atual vale para todo o período).
- Fuso por loja (tudo no horário de Brasília, como o resto do sistema).
- Mudar o Horário da IA ou ligar os dois horários.
- Estimar valor em reais das vendas fora do horário.

## Critérios de aceite
- [ ] **Dado** a loja de exemplo **quando** abro Ajustes > Horário da loja, marco seg–sex 09:00–18:00, sáb 09:00–13:00, domingo fechado e salvo **então** reabrindo o painel vejo a mesma grade, e o bloco mostra o resumo do horário.
- [ ] **Dado** todos os dias fechados ou um dia com fecha ≤ abre **quando** salvo **então** a grade não salva e mostra o erro no campo certo.
- [ ] **Dado** a grade salva com a observação "Feriados: fechado" **quando** o cliente pergunta "que horas vocês abrem sábado?" **então** a IA responde com o horário da grade (09:00–13:00), e a observação aparece no horário informado.
- [ ] **Dado** o Onboarding **quando** abro o passo do perfil **então** os horários são editados pela mesma grade (não há mais tabela de texto).
- [ ] **Dado** uma loja com o texto antigo "Segunda a sexta: 9h às 19h / Sábado: 9h às 17h / Domingo e feriados: Fechado" **quando** a publicação roda **então** a grade da loja vira seg–sex 09:00–19:00, sáb 09:00–17:00, dom fechado, observação "Feriados: fechado".
- [ ] **Dado** um texto antigo ilegível **quando** a publicação roda **então** o texto fica intacto, e a grade aparece vazia mostrando o texto antigo e o pedido para refazer.
- [ ] **Dado** a loja de exemplo e, no período, conversas com respostas da IA na terça 21h10, terça 17h59 e sábado 15h **quando** abro o Desempenho **então** "Conversas atendidas fora do horário" mostra 2.
- [ ] **Dado** 40 conversas fora do horário, 6 com acordo fechado no período, e 100 conversas atendidas **quando** abro o Desempenho **então** vejo 6 vendas (15%) e a fatia de 40%.
- [ ] **Dado** primeiras respostas fora do horário na terça 21h e no sábado 14h **quando** abro o Desempenho **então** a espera evitada média é 27,5 h (12 h e 43 h), ao lado do tempo médio de resposta da IA dessas conversas.
- [ ] **Dado** um handoff da IA às 23h numa conversa fora do horário **quando** abro o Desempenho **então** "Prontos para o vendedor" conta esse cliente uma vez.
- [ ] **Dado** um período anterior com dados **quando** abro o Desempenho **então** cada número da faixa mostra a seta de variação.
- [ ] **Dado** uma loja sem grade **quando** abro o Desempenho **então** a faixa mostra o convite e o botão leva a Ajustes > Horário da loja.
- [ ] **Dado** os dados de demonstração (`popular_metricas_demo.py`) na loja demo **quando** abro o Desempenho no local **então** a faixa aparece com números plausíveis.

## Questões em aberto
- Espera evitada usa a **primeira** resposta da IA fora do horário de cada conversa no período — suposição adotada: sim (é o momento em que o cliente deixou de esperar).
- Tempo de resposta mostrado ao lado da espera evitada = tempo médio de resposta da IA nessas conversas (mesma definição do indicador "tempo de resposta" que a tela já tem, restrita às respostas fora do horário).
- Texto do aviso no bloco quando o texto antigo não foi convertido — suposição: "Não conseguimos ler o horário antigo (\"…\"). Preencha a grade para a IA e o Desempenho usarem o horário certo."

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial (entrevista: grade nova substitui o texto, conversão automática, observação para feriados, destaque no topo com 5 números e comparação) |
| 2026-12-17 | Implementada (EQ-402 a EQ-406): convite e nomes dos números da faixa encurtados pela regra de textos curtos ("Viraram venda", "Das conversas atendidas", "Espera evitada", "Resposta da IA", "Prontos para o vendedor"); a mensagem de fechamento do acordo passa a citar os dias fechados |
