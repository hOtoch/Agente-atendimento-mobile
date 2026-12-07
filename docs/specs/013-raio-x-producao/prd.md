# PRD 013 — Raio-x da produção (qualidade da IA nas conversas reais)

- **Status:** aprovado em 2026-12-07
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M25 — Raio-x da produção (#273–#277)

## Pedido original
> eu to achando que estamos fazendo um eval ruim e caro

> precisamos implementar tambem: Todo erro real vira caso de teste, Limites de operacao como criterio de aprovaçao,
> calibrar o juiz e poucas metricas, bem escolhidas. [...] queria deixar isso tudo mais visual

Roadmap combinado com o dono em 2026-12-07 (a partir do guia de avaliação de agentes da Confident AI):
**M25 raio-x da produção** (esta spec) → M26 erro real vira caso de teste e o CD roda casos de passo → M27 juiz calibrado →
M28 uma régua só (eval geral + roteiro).

## Problema
- **Não sabemos como a IA está indo com os clientes reais.** Um erro só aparece quando o dono vê uma conversa e reclama.
  Os evals medem conversas inventadas, não as do WhatsApp das lojas.
- **O eval real é caro e instável**: cada caso é uma conversa inteira simulada com três LLMs (IA, cliente e juiz), e o mesmo
  caso passa num dia e reprova no outro.
- **Métricas demais e espalhadas**: dezenas de checagens em duas réguas (eval geral e roteiro), sem um número que diga
  "está melhor ou pior que na semana passada".

Boa parte do que importa já pode ser conferida **por código, de graça**, sobre o que o sistema grava de cada conversa
(mensagens, ferramentas chamadas, tokens). Falta rodar isso nas conversas reais e mostrar.

## Objetivo
Todo dia, sem chamar nenhuma LLM, o sistema confere as conversas reais do dia anterior contra poucas métricas bem escolhidas
e mostra para a equipe, numa tela, como a IA está indo, a tendência e as conversas que erraram, com o trecho que errou.

## Quem usa
A **equipe** (o dono do produto). O dono da loja **não** vê esta tela.

## As métricas
Cinco métricas no total; quatro nesta milestone (conferidas por código), a quinta chega na M27.
Cada uma é a **% de conversas do dia sem nenhuma violação** daquela métrica.

| # | Métrica | Pergunta | O que conta como violação (exemplos) |
|---|---|---|---|
| 1 | **Regras respeitadas** | a IA respeitou as travas do negócio? | disse um valor antes da hora; desconto acima do teto; mais de uma pergunta na mesma mensagem |
| 2 | **Ferramenta certa** | as ferramentas funcionaram como deviam? | ferramenta com erro (a recusa de negócio, que é a trava funcionando, não conta); loop: mesma ferramenta com a mesma entrada 2x no mesmo turno |
| 3 | **Fala fiel** | o que a IA disse bate com o que o código fez? | valor em R$ que nenhuma ferramenta calculou; **ação fantasma**: diz que avisou o vendedor sem ter transferido, diz que o pedido está confirmado ou o acordo fechado sem a ferramenta ter feito isso |
| 4 | **Eficiência** | a IA foi direta e barata? | preço depois da 2ª resposta quando o cliente pediu; mais de 4 ferramentas num turno; pergunta repetida sem o cliente ter respondido; custo da conversa acima de 2x a mediana do modelo |
| 5 | **Tom da loja** | soou como a loja e conduziu como o método? | **M27** (juiz calibrado). Nesta milestone aparece na tela como "em breve" |

## Como deve funcionar
1. Toda madrugada, o worker pega as conversas reais do dia anterior (horário de Brasília) em que a IA respondeu.
2. Para cada conversa, roda as checagens das 4 métricas e grava o resultado: passou ou não em cada métrica e, quando não,
   **qual checagem**, **em qual resposta** da IA e o **motivo** em linguagem simples.
3. A equipe abre a tela **Qualidade da IA** no painel:
   - escolhe o período (7, 30 ou 90 dias) e a loja (todas ou uma);
   - vê os 4 números do período (e o 5º como "em breve"), cada um com a variação em relação ao período anterior;
   - vê o gráfico diário das 4 métricas nos últimos 30 dias;
   - vê a lista de violações, filtrável por métrica: loja, data, métrica, checagem e motivo;
   - abre uma violação e vê o **trecho anonimizado**: a resposta da IA que errou, a mensagem anterior do cliente, as
     ferramentas chamadas naquele turno (nome, entrada e resultado) e o motivo; sem telefone e sem nome do cliente;
   - marca a violação como **"não é erro"** (falso positivo) quando a checagem se enganou; dá para desfazer.
     A violação marcada sai da conta da métrica e fica registrada (quem marcou e quando).
4. A tela mostra também quantas conversas foram analisadas em cada dia, para a equipe saber se o número é de 3 ou de 300 conversas.
5. A equipe também consegue rodar (ou refazer) a análise de um dia por um comando, como os demais comandos da equipe.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente pergunta "quanto tá o iPhone 15?" e a IA só diz o valor na 3ª resposta | violação de **Eficiência** ("preço só na 3ª resposta depois do pedido") |
| IA escreve "R$ 4.299,00" e nenhuma ferramenta da conversa calculou esse valor | violação de **Fala fiel** ("valor R$ 4.299,00 não veio de nenhuma ferramenta") |
| IA escreve "já avisei o vendedor, ele te chama" e não houve transferência | violação de **Fala fiel** (ação fantasma) |
| `confirmar_pedido` recusado porque o cliente ainda não aceitou (recusa de negócio) | **não** é violação: é a trava funcionando |
| `consultar_preco` chamado 2x no mesmo turno com a mesma entrada | violação de **Ferramenta certa** (loop) |
| Turno com 5 ferramentas chamadas | violação de **Eficiência** (limite: 4 por turno) |
| Modelo com mediana de US$ 0,004 por conversa nos últimos 30 dias; conversa custou US$ 0,011 | violação de **Eficiência** (acima de 2x a mediana) |
| Uma conversa viola duas checagens da mesma métrica | conta **uma** conversa reprovada naquela métrica; a lista mostra as duas violações |
| Dia com 40 conversas, 36 sem violação de Fala fiel | Fala fiel do dia = 90% (36/40) |
| A equipe marca a única violação de Fala fiel de uma conversa como "não é erro" | a conversa passa a contar como aprovada em Fala fiel |
| Conversa do simulador do painel ou lead de demonstração | não entra na análise |
| Conversa em que só o vendedor respondeu naquele dia (a IA não respondeu) | não entra na análise do dia |

Limites (valores iniciais, ajustáveis por configuração sem mudar código): preço até a **2ª** resposta depois do pedido;
no máximo **4** ferramentas por turno; loop = mesma ferramenta com a mesma entrada **2x** no turno; custo até **2x a mediana**
do mesmo modelo nos últimos 30 dias. O modelo de produção é o `gpt-6-luna` (OpenAI): por isso o limite de custo é relativo
ao próprio modelo, e não um valor fixo em dólar.

## Casos de borda
- Modelo sem histórico suficiente (menos de 20 conversas nos últimos 30 dias) ou sem preço cadastrado → a checagem de custo
  não é feita para aquela conversa (não conta como violação) e a tela avisa "custo sem base de comparação".
- Conversa que atravessa a meia-noite → entra no dia em que a IA respondeu; se respondeu nos dois dias, cada dia analisa as
  respostas daquele dia (com o histórico anterior como contexto).
- Turno com erro técnico (falha da LLM, resposta descartada) → entra como violação de Ferramenta certa só se uma ferramenta
  falhou; falha da LLM já aparece no painel de Desempenho e não é contada aqui.
- Mensagem do vendedor no meio da conversa → não é avaliada (só as respostas da IA).
- Análise de um dia rodada de novo (pelo comando) → substitui o resultado daquele dia, **mantendo** as marcações de
  "não é erro" das violações que continuam iguais.
- Worker fora do ar na madrugada → o dia fica sem análise; o comando da equipe roda depois. A tela mostra o dia como "sem análise".
- O detalhe de cada turno do sistema é apagado depois de 30 dias → o trecho anonimizado é guardado junto com a violação,
  então continua disponível pelos 90 dias do histórico.
- Nenhuma conversa no dia → o dia aparece sem valor (não é 0% nem 100%).

## Fora do escopo
- Tom da loja e qualquer uso de LLM juiz (M27).
- Transformar a conversa em caso de teste e mudar o que o CD roda (M26).
- Unificar o eval geral e o roteiro (M28).
- Alertas por e-mail/WhatsApp ou destaque automático de queda.
- O dono da loja ver esta tela; papéis admin/vendedor da loja (#115).
- Conversas do simulador e leads de demonstração.
- Mudar o comportamento da IA: esta milestone só mede.

## Critérios de aceite
- [ ] **Dado** um login marcado como equipe **quando** abre o painel **então** vê o item "Qualidade da IA" no menu e a tela abre.
- [ ] **Dado** um login de loja comum **quando** tenta abrir a tela ou chamar os dados dela **então** não vê o item no menu e recebe acesso negado.
- [ ] **Dado** conversas reais de ontem com e sem violações **quando** a análise diária roda **então** a tela mostra a % de
  cada uma das 4 métricas e o número de conversas analisadas, e o 5º cartão diz "em breve".
- [ ] **Dado** uma resposta da IA com um valor que nenhuma ferramenta calculou **quando** a análise roda **então** aparece uma
  violação de Fala fiel com o valor no motivo e o trecho anonimizado.
- [ ] **Dado** uma resposta "já avisei o vendedor" sem transferência **quando** a análise roda **então** aparece uma violação de
  Fala fiel (ação fantasma).
- [ ] **Dado** uma recusa de negócio de uma ferramenta **quando** a análise roda **então** não aparece violação.
- [ ] **Dado** um turno com 5 ferramentas, ou a mesma ferramenta 2x com a mesma entrada **quando** a análise roda **então**
  aparece a violação de Eficiência ou de Ferramenta certa correspondente.
- [ ] **Dado** uma violação **quando** a equipe a marca como "não é erro" **então** ela sai da conta da métrica, aparece como
  marcada na lista, e a marcação pode ser desfeita.
- [ ] **Dado** conversas do simulador e de demonstração **quando** a análise roda **então** elas não entram.
- [ ] **Dado** o trecho de uma violação **quando** a equipe o abre **então** não aparecem telefone nem nome do cliente.
- [ ] **Dado** resultados com mais de 90 dias **quando** a limpeza roda **então** eles são apagados.
- [ ] **Dado** um dia já analisado **quando** a equipe roda o comando de novo para aquele dia **então** o resultado é refeito sem
  duplicar e as marcações "não é erro" que continuam válidas são mantidas.
- [ ] Nenhum teste nem a análise diária chama LLM ou API paga.

## Questões em aberto
- Como o login vira "equipe"? — suposição: por comando da equipe na VPS (como `liberar_loja.py`), marcando um usuário
  existente; sem tela para isso.
- Horário da análise diária — suposição: 04h de Brasília, dia anterior inteiro (00h–24h de Brasília).
- "Cliente pediu o preço" é detectado por código (o mesmo detector de assunto que o roteiro já usa); o que ele não pegar não
  vira violação. A taxa de "não é erro" vai mostrar se a checagem precisa de ajuste.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-07 | Rascunho inicial (entrevista: só a equipe vê; só clientes reais; limites sugeridos com o `gpt-6-luna`; 90 dias; trecho anonimizado; "não é erro" já nesta milestone; sem alertas) |
| 2026-12-07 | Tech-spec: o trecho anonimizado é guardado com a violação (o "detalhe expirado" deixou de existir) |
| 2026-12-07 | Implementada na M25 (#273–#277) |
