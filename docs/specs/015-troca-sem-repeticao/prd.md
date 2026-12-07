# PRD 015 — Troca sem repetição, mensagens curtas e as pontas soltas da conversa de 2026-12-07

- **Status:** aprovado em 2026-12-07
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M27 — Troca sem repetição e mensagens curtas (#297–#301)

## Pedido original
> peguei um problema de conversaçao grande, vamos resolver ele primeiro, olha a conversa abaixo, a IA ficou repetindo o valor
> do aparelho de troca em toda mensagem. Alguns pontos que podemos melhorar nessa conversa: 1. O agente so passa o valor do
> aparelho de troca ao final da avaliaçao, caso o cliente peça antes o agente deve informar o valor maximo que o aparelho pode
> valer sem avarias, porem apenas se o cliente pedir. 2. Nao repetir frases dessa forma em mensagens subsequentes. 3. Para
> mensagens grandes, o ideal seria quebrar a mensagem em mensagens menores, fazendo varios envios em vez de apenas 1 texto grande.

## Problema
Conversa real do dono no simulador (2026-12-07, loja demo): cliente quer um iPhone 16 Pro Max 256GB (Desert Titanium) e dá um
iPhone 11 256GB na troca.
- **Repetição**: da capacidade até a bateria, **cinco respostas seguidas** repetiram a mesma frase: "Pela tabela, seu iPhone 11
  256GB vale até R$ 1.050,00 se estiver sem detalhes [...] Com a troca, o iPhone 16 Pro Max 256GB novo fica a partir de
  R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no cartão." O código cola a estimativa em toda resposta da avaliação.
- **Valor cedo demais**: a estimativa sai assim que o cliente diz modelo e capacidade (decisão da spec 010), sem o cliente pedir.
- **Mensagens longas**: cada resposta é um bloco único de 3–4 frases; no WhatsApp isso cansa.
- **Foto ignorada**: "Tem foto do desert?" e a IA falou da cor sem mandar foto (hoje a foto só sai depois de escolhidos modelo,
  capacidade e cor).
- **Parcelamento sem a troca**: na simulação pedida, a IA mostrou R$ 5.000 / 18x de R$ 324 (preço cheio), esquecendo a troca já avaliada.
- **"Dá pra parcelar até quanto sem juros?"** não foi respondido; a loja não tem como dizer "sem juros até Nx".
- **Desconto surpresa**: "Desconto: R$ 100,00" apareceu só no resumo do pedido (oportunidade única por compra com mais de 14 dias), sem a IA falar.

## Objetivo
A avaliação da troca volta a ser uma conversa: perguntas curtas, sem repetir valor; o valor da troca sai **uma vez**, no fim
(ou o máximo sem avarias, se o cliente pedir antes). Respostas longas chegam em mensagens curtas. Preço, parcelas, juros,
desconto e foto ficam coerentes com o que o cliente pediu.

## Quem usa
Cliente final (WhatsApp, Instagram) e o dono da loja (simulador e tela de Preço do painel).

## Como deve funcionar
1. **Avaliação da troca**: o cliente diz o usado; a IA pergunta, uma por vez, capacidade, tela, traseira, carcaça e bateria,
   **sem dizer valor**.
2. **Fim da avaliação** (última resposta de estado): numa resposta só, a IA diz o valor estimado da troca (pré-análise, a loja
   confirma em mãos) e o preço do aparelho com a troca (Pix e cartão). Depois segue para data e pagamento **sem repetir** esses valores.
3. **Cliente pede o valor antes do fim** ("quanto vale o meu?"): a IA diz **uma vez** o máximo sem avarias ("sem nenhuma avaria
   ele vale até R$ 1.050; fecho o valor depois de mais umas perguntas"), sem o preço com troca, e volta à pergunta da avaliação.
4. **Nada de frase repetida**: uma frase com valor ou aviso que a IA já disse não volta na resposta seguinte, a menos que o
   cliente peça de novo.
5. **Mensagens curtas**: resposta com mais de ~300 caracteres sai em **até 3 mensagens**, cortadas entre parágrafos (ou frases),
   com "digitando..." e ~1,5 s entre elas; a pergunta fica sempre na última. O resumo "Confere seu pedido" continua uma mensagem
   só. Vale para WhatsApp, Instagram e simulador.
6. **Foto pedida**: "tem foto do X / da cor Y?" → a IA manda a foto do modelo na cor pedida, mesmo antes da escolha final.
   Sem foto daquela cor: "não tenho foto dessa cor aqui agora" e segue (não manda de outra cor).
7. **Parcelamento com troca**: depois que a troca foi avaliada, todo preço e simulação de parcelas que a IA diz já desconta a troca.
8. **Sem juros até Nx**: nova configuração na tela de Preço do painel: "parcelas sem juros até N". A IA responde "sem juros em
   até 3x de R$ X; acima disso tem a taxa do cartão", e as parcelas até N não levam taxa.
9. **Desconto da oportunidade única**: quando o cliente diz uma data que dá o desconto, a IA avisa naquela resposta ("como a
   compra é pra daqui a mais de 2 semanas, você ganha R$ 100 de desconto"); o resumo só confirma.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente: "um iPhone 11" → "256gb" | IA pergunta da tela; **nenhum** valor de troca |
| Cliente responde tela, traseira e carcaça "não" | Cada resposta da IA tem só a confirmação curta + a próxima pergunta; nenhum "R$" de troca |
| Cliente responde a bateria (92%) | IA: troca estimada em R$ 1.050,00 (pré-análise) + "com a troca, o iPhone 16 Pro Max 256GB fica R$ 3.950,00 no Pix ou 18x de R$ 255,96" + pergunta da data |
| Próxima resposta (data) | Não repete R$ 1.050 nem R$ 3.950 |
| Cliente, depois da capacidade: "quanto vale o meu?" | "Sem nenhuma avaria ele vale até R$ 1.050,00" (sem preço com troca) + a pergunta pendente da avaliação |
| Cliente pergunta de novo o valor | A IA pode repetir (o cliente pediu) |
| Resposta de 450 caracteres em 3 parágrafos | 3 mensagens, a pergunta na última |
| Resposta de 200 caracteres | 1 mensagem |
| Resumo "Confere seu pedido" | 1 mensagem |
| "Tem foto do desert?" (16 Pro Max já citado) com foto cadastrada | Envia a foto do 16 Pro Max Desert Titanium |
| Mesmo pedido sem foto da cor | "Não tenho foto dessa cor aqui agora" e segue; nada de outra cor |
| Troca avaliada (R$ 1.050), cliente: "faz em 10x" | Parcela sobre R$ 3.950 (preço − troca), não sobre R$ 5.000 |
| Loja com "sem juros até 3x"; cliente: "até quanto sem juros?" | "Sem juros em até 3x de R$ X; acima disso tem a taxa do cartão" |
| Loja com "sem juros até 3x"; 3x de R$ 3.950 | R$ 1.316,67 (sem taxa); 4x já leva a taxa de 4x |
| Loja que não repassa a taxa | "Sem juros em até 18x" (o máximo de parcelas), como hoje |
| Cliente diz "mês que vem" (≥ 14 dias, oportunidade única ativa de R$ 100) | A IA avisa o desconto de R$ 100 naquela resposta; o resumo mostra a linha do desconto |
| Data com menos de 14 dias | Sem desconto, nada é dito |

## Casos de borda
- Usado fora da tabela da loja → como hoje (a loja avalia em mãos), sem valor em nenhum momento.
- Cliente responde várias condições numa mensagem só (inclusive a bateria) → o valor sai na resposta em que a avaliação fecha.
- Cliente pede o valor antes e a avaliação fecha na resposta seguinte → o fim da avaliação traz o valor estimado (é a primeira vez que ele sai).
- Cliente sem aparelho de interesse ainda escolhido → no fim da avaliação sai só o valor da troca; o preço com troca vem quando houver aparelho.
- Corte em mensagens não pode partir valor, lista ou link no meio; uma lista com marcadores fica inteira na mesma mensagem.
- Mensagem com áudio (resposta em voz) → não é quebrada.
- Falha ao enviar a 2ª ou 3ª parte → as partes seguintes não são enviadas e o erro é registrado como hoje; nada é reenviado em duplicata.
- "Sem juros até N" maior que o máximo de parcelas da loja → recusado na tela ("não pode passar do máximo de parcelas").

## Fora do escopo
- Mudar a tabela de avaliação, os critérios de condição ou a ordem das perguntas da avaliação.
- Mandar foto de outra cor quando falta a cor pedida; galeria com várias fotos.
- Mudar a regra da oportunidade única (dias, valor) ou a negociação de desconto.
- Quebra de mensagens em áudio.

## Critérios de aceite
- [ ] **Dado** a conversa real de 2026-12-07 (troca de iPhone 11 256GB) **quando** o cliente responde capacidade, tela, traseira e carcaça **então** nenhuma resposta traz valor da troca nem preço com troca.
- [ ] **Dado** a última resposta da avaliação (bateria) **quando** a IA responde **então** traz uma vez o valor estimado da troca e o preço com troca (Pix e cartão), e a resposta seguinte não repete esses valores.
- [ ] **Dado** o cliente perguntando o valor do usado antes do fim **quando** a IA responde **então** diz só o máximo sem avarias, uma vez, e volta à pergunta pendente.
- [ ] **Dado** uma frase com valor ou aviso dita numa resposta **quando** a próxima resposta a repete sem o cliente pedir **então** a frase repetida é retirada.
- [ ] **Dado** uma resposta com mais de ~300 caracteres **quando** é enviada **então** sai em até 3 mensagens (pergunta na última, sem partir valor ou lista), em WhatsApp, Instagram e simulador; o resumo do pedido sai inteiro.
- [ ] **Dado** "tem foto do desert?" com foto cadastrada **quando** a IA responde **então** a foto é enviada; sem foto da cor **então** a IA diz que não tem e não manda outra.
- [ ] **Dado** troca avaliada **quando** o cliente pede uma simulação de parcelas **então** o valor já desconta a troca.
- [ ] **Dado** a loja com "sem juros até 3x" **quando** o cliente pergunta até quanto sem juros **então** a IA responde com as 3x sem taxa, e as parcelas até 3x não levam taxa; a tela de Preço salva e mostra a configuração.
- [ ] **Dado** uma data que ativa a oportunidade única **quando** o cliente a diz **então** a IA avisa o desconto naquela resposta.
- [ ] O caso real de 2026-12-07 vira teste de regressão (CLAUDE.md §1.8) e entra no roteiro da Power o que só a LLM real pega.
- [ ] Nenhum teste chama LLM ou API paga.

## Questões em aberto
- Valor padrão de "sem juros até N" para lojas existentes — suposição: 1 (só à vista sem juros, como hoje quando a loja repassa a taxa); ignorado quando a loja não repassa a taxa.
- Pausa entre as partes — suposição: ~1,5 s com "digitando..." no WhatsApp; no simulador as partes aparecem em sequência.
- Limite de ~300 caracteres — suposição inicial, ajustável por configuração.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-07 | Rascunho inicial (entrevista: valor da troca + preço com troca só no fim; máximo sem avarias se o cliente pedir antes; até 3 mensagens por parágrafo em todos os canais; foto pedida antes da escolha; parcelamento desconta a troca; nova config "sem juros até Nx"; desconto da oportunidade única avisado na data). Muda a decisão de 2026-12-05 (spec 010) de dar a estimativa assim que modelo e capacidade são conhecidos |
| 2026-12-07 | Implementada na M27 (#297–#301) |
