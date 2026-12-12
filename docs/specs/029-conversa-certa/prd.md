# PRD 029 — Conversa certa antes de ligar a IA no cliente

- **Status:** aprovado em 2026-12-11
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** épico [SCRUM-149](https://otochpower.atlassian.net/browse/SCRUM-149) M39 · tarefas de origem SCRUM-135, SCRUM-136, SCRUM-139, SCRUM-140, SCRUM-141

## Pedido original
> Tarefas de conversa da sprint P1 no Jira: SCRUM-135 a SCRUM-141. As descrições das tarefas no Jira já trazem o diagnóstico e as decisões do dono de 2026-12-11.

Esta spec cobre cinco das sete tarefas: 135, 136, 139, 140 e 141. As tarefas 137 (primeira mensagem sob carga) e 138 (retorno após o vendedor) ficam para a spec seguinte (M40), por decisão do dono.

## Problema
Nas ligações com os primeiros clientes (Achei, Laviola e um grupo de lojas), a conversa da IA mostrou falhas que impedem ligar a IA na loja deles:
- Quando as cores têm o mesmo preço, o valor sai, mas a cor nunca é perguntada.
- Depois de um desconto dado antes da ficha, a IA diz só "sai por X à vista": não traz a parcela nem desconta a troca já avaliada.
- Se o cliente pede o preço de novo, o desconto já dado some.
- O valor da troca pode passar do preço do aparelho que o cliente está comprando.
- A marca do aparelho da troca é confundida com a do aparelho desejado. Exemplo: "quero um Samsung na troca de um iPhone" vira Apple.
- A IA sabe a data, mas não a hora. Ela não sabe se a loja está aberta agora, erra o bom dia e o boa noite e não entende "hoje ainda".
- Quando uma consulta falha, o próprio sistema manda "já te confirmo", e ninguém volta para confirmar.
- A IA pode citar uma garantia diferente da cadastrada pela loja, e a garantia nem é obrigatória no cadastro.

## Objetivo
A conversa passa preço, parcela, troca, horário e garantia sempre certos, e não faz promessa que ninguém vai cumprir.

## Quem usa
- Cliente final no WhatsApp ou Instagram.
- Dono da loja: onboarding e aviso de garantia no painel.
- Vendedor: recebe a conversa quando uma consulta falha.

## Como deve funcionar
1. **Preço e cor**:
   - Se a cor muda o preço, a IA pede a cor antes de dizer o valor; se o cliente não responder, na 3ª vez sai o mais caro, como hoje.
   - Se a cor não muda o preço, o valor sai na hora e a pergunta da mensagem é a cor.
   - Data da compra e capacidade continuam travando o preço, como hoje.
2. **Desconto e troca**:
   - Com desconto liberado, a IA mostra à vista e parcela novos, já descontando a troca avaliada.
   - Um novo pedido de preço sai com o desconto já dado.
   - A troca nunca passa do preço do aparelho que o cliente compra.
3. **Aparelho da troca × desejado**:
   - Nos casos claros, o sistema separa sozinho qual aparelho o cliente quer e qual ele tem.
   - Na dúvida, a IA pergunta qual aparelho ele quer.
4. **Data e hora**:
   - A IA sabe a data e a hora atuais e se a loja está aberta agora.
   - Ela usa a saudação certa e entende prazos relativos como "hoje ainda" e "amanhã".
5. **Sem promessa sem dono**:
   - Se uma consulta falha, o sistema tenta de novo na hora.
   - Se falhar de novo, passa a conversa ao vendedor, dizendo que ele confirma.
6. **Garantia**:
   - Passa a ser obrigatória no onboarding.
   - Loja já liberada sem garantia continua no ar, com aviso no painel; até preencher, a IA diz que o vendedor confirma a garantia.
   - A IA nunca diz uma garantia diferente da cadastrada.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| iPhone 15 128 GB, preto e azul por R$ 4.000; capacidade e data já ditas; cliente pede o preço | "Sai por R$ 4.000 à vista ou 12x de R$ … Qual cor você prefere: preto ou azul?" A pergunta da mensagem é a cor, não "à vista ou simulação" |
| Preto R$ 4.000, azul R$ 4.200; cliente pede o preço sem dizer a cor | A IA pede a cor antes do valor. Na 1ª e na 2ª vez pede; na 3ª sai o mais caro (R$ 4.200), como hoje |
| Cliente já disse "azul" | A cor não é perguntada de novo |
| Preço R$ 4.000, troca avaliada em R$ 1.500, cliente pede desconto antes da ficha e a loja libera R$ 200 | "Consigo R$ 200 de desconto: sai por R$ 2.300 à vista ou 12x de R$ …", com a troca já descontada |
| Depois disso o cliente pergunta "quanto fica mesmo?" | O valor sai com os R$ 200 de desconto e a troca |
| Usado avaliado em R$ 3.000 (já dentro do limite pelo modelo do usado) e o aparelho desejado custa R$ 2.500 | A troca usada na conta é R$ 2.500: a troca cobre o aparelho e não sobra crédito |
| "quero um samsung na troca de um iphone" | Marca desejada: Samsung |
| "meu celular é um iphone 11, quero um samsung" | Marca desejada: Samsung |
| "tenho um iphone, quero um samsung na troca dele" | Marca desejada: Samsung |
| "tenho iPhone, quero ver Samsung também" | Ambíguo: a IA pergunta qual aparelho ele quer |
| A IA tenta registrar como desejado o iPhone 11 que o cliente disse ter | O sistema recusa e a IA corrige o registro |
| 20h15, loja aberta das 9h às 18h | A IA sabe que a loja está fechada e abre amanhã às 9h; a saudação é "boa noite" |
| 10h, cliente pergunta "dá pra retirar hoje ainda?" | A IA sabe que é hoje, de manhã, e que a loja está aberta |
| Consulta de estoque falha e a nova tentativa funciona | O cliente recebe a resposta normal, sem "já te confirmo" |
| Consulta falha duas vezes | O vendedor recebe a conversa, e o cliente ouve que o vendedor confirma |
| Loja cadastrou 90 dias de garantia no seminovo; a IA escreve "1 ano de garantia" | A frase é barrada e trocada pela garantia cadastrada |
| Loja sem garantia cadastrada; cliente pergunta da garantia | "O vendedor confirma a garantia certinho pra você" |
| Loja nova no onboarding sem garantia | Não consegue enviar o onboarding para liberação |

## Casos de borda
- **Um só preço e uma só cor no estoque**: a cor não é perguntada. Não há escolha, e a cor sai no texto como hoje.
- **ERP sem a cor do item**: a cor não informada não conta como cor diferente, como hoje.
- **Desconto com a troca ainda não avaliada**: o desconto sai sobre o preço cheio, com parcela.
- **Troca exatamente igual ao preço do aparelho**: a troca cobre o valor, como no caso "a troca cobre o valor" de hoje.
- **Loja sem horário cadastrado**: a IA sabe a hora e a saudação, mas não afirma se a loja está aberta.
- **Horário que passa da meia-noite ou dia sem horário**: o dia sem horário conta como fechado.
- **Falha de consulta com a conversa já com o vendedor**: não há transferência nova, e a IA não responde (dono é o vendedor).
- **Promessa vinda da própria LLM** ("vou verificar e te retorno"): a validação de saída tira a frase.

## Fora do escopo
- Tirar a trava da data ou da capacidade. O dono manteve as duas.
- Preço mínimo de item. O dono decidiu não tratar.
- Encomenda e preço de referência por histórico (SCRUM-146 e SCRUM-147).
- Primeira mensagem sob carga e retorno após o vendedor (SCRUM-137 e SCRUM-138, spec seguinte).
- Garantia de fábrica (Apple, Samsung) quando a loja não cadastrou.
- Feriados no horário da loja.

## Critérios de aceite
- **Dado** um aparelho com o mesmo preço em todas as cores, com capacidade e data conhecidas, **quando** o cliente pede o preço sem dizer a cor, **então** o valor e a parcela saem e a pergunta da mensagem é a cor.
- **Dado** preços diferentes por cor, **quando** o cliente pede o preço sem a cor, **então** a IA pede a cor antes do valor; na 3ª vez sai o mais caro.
- **Dado** a cor já dita, **então** ela não é perguntada de novo.
- **Dado** troca avaliada e desconto liberado antes da ficha, **então** a resposta traz à vista e parcela com o desconto e a troca.
- **Dado** um desconto já dado, **quando** o cliente pede o preço de novo, **então** o valor sai com o desconto.
- **Dado** o preço do concorrente coberto pela loja, **então** a resposta traz à vista e parcela com a troca.
- **Dado** uma troca avaliada acima do preço do aparelho desejado, **então** a troca usada na conta é no máximo esse preço, no preço, na proposta e na avaliação.
- **Dado** cada frase de troca × desejado da tabela, **então** a marca desejada é a esperada; a frase ambígua resulta em pergunta.
- **Dado** que a IA registra como desejado o aparelho que o cliente disse ter, **então** o registro é recusado com orientação.
- **Dado** um relógio às 20h15 e a loja das 9h às 18h, **então** o estado do turno diz a hora, "loja fechada, abre amanhã às 9h" e a saudação "boa noite".
- **Dado** uma ferramenta que falha uma vez, **então** a nova tentativa responde normalmente.
- **Dado** uma ferramenta que falha duas vezes, **então** a conversa vai ao vendedor com o motivo "consulta falhou", e nenhuma frase do sistema diz "já te confirmo".
- **Dado** uma resposta da LLM com "vou verificar e te retorno" ou "já te confirmo", **então** a validação de saída tira a frase.
- **Dado** uma resposta com garantia diferente da cadastrada, **então** a validação troca a frase pela garantia cadastrada.
- **Dado** uma loja sem garantia, **então** o onboarding não envia; a loja já liberada vê um aviso no painel e a IA diz que o vendedor confirma.
- Roteiro da Power continua verde no modo fake.

## Questões em aberto
- **Saudação**: a IA cumprimenta só na primeira mensagem da conversa ou do dia? Suposição: o código indica a saudação do período no estado, e o prompt diz para usar só ao abrir a conversa ou depois de um intervalo longo (mais de 6 h).
- **Ambiguidade de marca**: só quando a fala cita duas marcas e não há verbo de posse ou de desejo que separe. Suposição: a lista de frases da tabela é a referência dos testes.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Rascunho inicial |
| 2026-12-12 | Implementado na M39 |
