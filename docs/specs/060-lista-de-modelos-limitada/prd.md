# PRD 060 — Lista de modelos limitada a 3

- **Status:** aprovado em 2026-12-18
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-464](https://otochpower.atlassian.net/browse/EQ-464)

## Pedido original
> olha esse caso abaixo, nao temos um limite de aparelhos para sugestoes?

Caso real do dono (2026-12-18, produção, anonimizado):

> **Cliente:** bom dia, to procurando uma sugestao de iphone para minha mae
> **IA:** (apresentação, pergunta o nome)
> **Cliente:** (nome)
> **IA:** Prazer! Vai usar mais pra quê, como fotos, jogos ou trabalho?
> **Cliente:** mais pra trabalho mesmo
> **IA:** Boa! Pra trabalho, temos estes iPhones disponíveis: (35 modelos em tópicos, do iPhone 11 ao iPhone XR)
> **IA:** Qual aparelho você está procurando?

## Problema
O cliente pediu uma sugestão e disse o uso. Em vez de recomendar, a IA despejou os 35 iPhones do estoque e perguntou qual ele procurava. O combinado é no máximo 3 opções por mensagem, e a recomendação por uso pergunta o orçamento antes de sugerir.

O código causou a lista: a IA procurou o modelo "iPhone" no estoque e o sistema entendeu que o cliente tinha citado um modelo que batia com vários (todos os iPhones). Nesse caso ele devolvia até 40 nomes, com a ordem de oferecer todos, sem deixar nenhum de fora. Essa ordem foi pensada para os horários de retirada, que já vêm limitados a 3.

## Objetivo
Nenhuma mensagem da IA lista mais de 3 aparelhos. Quem pede só a marca ou uma sugestão entra na recomendação (orçamento e até 3 opções), e não numa lista do estoque.

## Quem usa
Cliente final no WhatsApp ou no webchat; o dono e o vendedor leem a conversa no painel.

## Como deve funcionar
1. **Só a marca ou um pedido de sugestão** ("quero um iPhone", "uma sugestão de iPhone pra minha mãe", "tem Samsung?"), sem modelo: a IA não lista o estoque. Ela pergunta quanto o cliente pretende investir e, com o valor, mostra até 3 opções da marca com o motivo e o preço (a recomendação que já existe). Se o cliente não disser o valor, mostra 3 opções de entrada da marca (regra que já existe).
2. **Nome que bate com vários modelos** (ex.: "Galaxy S", com S22, S23, S24 e S25 no estoque): a IA mostra **os 3 mais novos** e pergunta qual. Se o cliente quiser outro, ele diz qual.
3. Nome que bate com 2 ou 3 modelos: a IA mostra todos eles, como hoje.
4. Nenhuma lista de opções que o sistema passa para a IA tem mais de 3 itens.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| "to procurando uma sugestao de iphone para minha mae", depois "mais pra trabalho" | A IA pergunta quanto ele pretende investir. Nenhuma lista de modelos |
| "quero um iPhone" (sem modelo) | A IA pergunta quanto ele pretende investir |
| O cliente diz "até 4 mil" depois da pergunta do orçamento | Até 3 iPhones que cabem no valor, com o motivo e o preço (recomendação de hoje) |
| O cliente ignora a pergunta do orçamento | 3 opções de entrada da marca (regra de hoje) |
| "tem Galaxy S?" com S22, S23, S24 e S25 no estoque | "Tenho o Galaxy S25, o S24 e o S23. Qual deles?" (os 3 mais novos) |
| "tem Galaxy A?" com A15 e A25 no estoque | Os dois, e a pergunta de qual |
| "quero um iPhone 15" | Como hoje: segue com o iPhone 15 (capacidade, condição, cor) |

## Casos de borda
- Marca que a loja não tem ("tem Motorola?") → como hoje: diz que não tem e oferece um equivalente ou pergunta o orçamento.
- O cliente já disse o orçamento antes de pedir a marca → a recomendação sai direto, sem perguntar o valor de novo.
- O cliente pede o preço de "um iPhone" sem modelo → mesma regra: orçamento, sem lista.

## Fora do escopo
- Mudar a recomendação em si (quais 3 aparelhos ela escolhe, o texto, o preço).
- A lista de cores, que mostra todas as cores de propósito (spec 037).
- A pergunta do uso no ritmo consultivo.

## Critérios de aceite
- [ ] **Dado** o caso real (sugestão de iPhone, uso "trabalho") **quando** a IA procura "iPhone" no estoque **então** nenhum modelo é listado e o objetivo do turno é saber o orçamento.
- [ ] **Dado** "quero um iPhone" **quando** a IA procura o preço ou registra o interesse com o modelo "iPhone" **então** o objetivo do turno é saber o orçamento, sem lista.
- [ ] **Dado** um nome que bate com 4 modelos do estoque **quando** a IA procura **então** a IA recebe só os 3 mais novos para oferecer.
- [ ] **Dado** um nome que bate com 2 modelos **então** a IA recebe os 2.
- [ ] **Dado** qualquer lista de opções no objetivo do turno **então** ela tem no máximo 3 itens.
- [ ] **Dado** o caso real no eval de passo **então** a resposta não lista modelos e pergunta o orçamento.

## Questões em aberto
- Como saber quais são "os 3 mais novos" quando o nome não é de iPhone? — suposição adotada: iPhone pela geração conhecida; outras marcas pelo número do modelo e, sem número, pelo maior preço no estoque (detalhe na tech-spec).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial (decisões do dono: só a marca → orçamento; vários modelos → os 3 mais novos) |
