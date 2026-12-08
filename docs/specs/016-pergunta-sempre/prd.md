# PRD 016 — Toda resposta puxa o próximo passo (e a dica da bateria depois da pergunta)

- **Status:** aprovado em 2026-12-08
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M28 — Toda resposta puxa o próximo passo (#307, #308)

## Pedido original
> Analise a conversa abaixo. Anotei alguns pontos de melhoria: 1. Na frase "Anotei que a carcaça tem marcas. Você pode conferir em Ajustes > Bateria > Saúde da Bateria. Qual é a saúde da bateria?" a ordem esta errada, devemos mostrar onde conferir a saude depois de fazer a pergunta. 2. Em uma das respostas da IA, ela so respondeu o cliente e nao tentou evoluir a conversa. Adicione uma regra para a IA sempre fazer uma pergunta ao final da fala, buscando preencher as variaveis faltantes para o fechamento do acordo.

## Problema
Conversa de teste de 2026-12-07 (iPhone 13 de 128GB na troca por um iPhone 16 de 256GB seminovo):

1. **Dica antes da pergunta.** A IA mandou "Anotei que a carcaça tem marcas. Você pode conferir em Ajustes > Bateria > Saúde da Bateria. Qual é a saúde da bateria?". O cliente lê onde conferir antes de saber o que vai conferir. Hoje o sistema move de propósito a pergunta para o fim da mensagem, e por isso a dica fica antes.
2. **Resposta que não puxa o próximo passo.** No meio da avaliação do usado, o cliente disse "também não, mas me fale o valor do iphone 16 primeiro". A IA respondeu só "O iPhone 16 de 256GB seminovo, na cor White, custa R$ 4.400,00 à vista no Pix ou em até 18x de R$ 285,12 no cartão." e parou. O cliente respondeu "entendi" e só então veio a pergunta da carcaça. O prompt já manda terminar com uma pergunta, mas a IA esqueceu e nada no sistema segurou.

## Objetivo
Toda resposta da IA leva o atendimento adiante com uma pergunta sobre o que ainda falta para fechar o acordo, e a ordem que a IA escolhe para a pergunta e a explicação dela é respeitada (a dica de onde conferir vem depois da pergunta).

## Quem usa
Cliente final no WhatsApp e no webchat. Indiretamente, o dono da loja, que perde vendas quando a conversa morre num "entendi".

## Como deve funcionar
1. A IA continua orientada a terminar toda mensagem com uma pergunta sobre o próximo item que falta para fechar (regra reforçada no prompt).
2. Ao pedir a saúde da bateria, a IA pergunta primeiro e depois diz onde conferir: "Qual é a saúde da bateria? Você confere em Ajustes > Bateria > Saúde da Bateria."
3. O sistema deixa de reordenar a mensagem: a pergunta fica onde a IA a colocou.
4. Se a mensagem que vai sair não tem nenhuma pergunta e ainda falta informação na ficha, o sistema acrescenta no fim uma pergunta pronta, com as nossas palavras, sobre o próximo item que falta, na mesma ordem em que a IA perguntaria.
5. Quando o cliente pede o preço no meio da avaliação do usado, depois do valor vem a próxima pergunta da avaliação, não a data da compra.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Falta a bateria do usado | "Qual é a saúde da bateria? Você confere em Ajustes > Bateria > Saúde da Bateria." (a pergunta antes da dica) |
| A IA escreve uma pergunta e depois uma explicação | A mensagem sai na ordem em que a IA escreveu; nada é movido |
| Caso de 2026-12-07: preço pedido no meio da avaliação, falta a carcaça, e a IA manda só o preço | Sai o preço e, no fim, "A carcaça (laterais e bordas) tem marcas ou amassados?" |
| Preço pedido no meio da avaliação do usado | A pergunta depois do valor é a próxima da avaliação (tela, vidro traseiro, carcaça ou bateria), não "Para quando você pensa em comprar?" |
| Preço pedido com a avaliação terminada e sem data de compra | Continua "Para quando você pensa em comprar?" (como hoje) |
| Mensagem sem pergunta e falta a forma de pagamento | Acrescenta a pergunta da forma de pagamento, só com as formas que a loja aceita |
| Mensagem já tem uma pergunta (em qualquer lugar) | Nada é acrescentado |
| Passou a conversa para o vendedor | Pode terminar sem pergunta |
| Mensagem do acordo fechado e o agradecimento depois dela | Pode terminar sem pergunta |
| Cliente se despediu ("obrigado, até mais") | Responde a despedida sem puxar pergunta |
| Nada falta na ficha | O sistema não inventa pergunta |

## Casos de borda
- Item que o cliente ignorou e o sistema já assumiu um padrão → não é perguntado de novo; vai para o próximo que falta.
- A bandeira do cartão nunca é perguntada (regra que já existe) → o sistema pula esse item.
- Falta a capacidade ou a cor e a pergunta acrescentada pede uma escolha → as opções aparecem junto, como já acontece hoje com escolha sem opções.
- Mensagem pronta do sistema (ficha de confirmação, acordo fechado) → não é alterada.

## Fora do escopo
- Mudar a ordem das perguntas da ficha ou criar perguntas novas.
- Perguntas do agendamento da retirada depois da ficha (continuam com a IA e o prompt de hoje).
- Corrigir outros pontos da conversa de 2026-12-07 que não foram pedidos.

## Critérios de aceite
- [ ] **Dado** que falta a bateria do usado **quando** a IA pede a saúde da bateria **então** a instrução do sistema manda perguntar primeiro e dizer onde conferir depois.
- [ ] **Dado** a mensagem "Qual é a saúde da bateria? Você pode conferir em Ajustes > Bateria > Saúde da Bateria." **quando** ela passa pela checagem final **então** sai na mesma ordem.
- [ ] **Dado** o caso de 2026-12-07 (falta a carcaça, a IA manda só o preço do iPhone 16) **quando** a resposta sai **então** termina com a pergunta da carcaça.
- [ ] **Dado** que o cliente pede o preço com a avaliação do usado pela metade **quando** o sistema monta o texto do preço **então** a pergunta final é a próxima da avaliação.
- [ ] **Dado** uma mensagem sem pergunta **quando** a conversa foi passada ao vendedor, o acordo foi fechado, o cliente se despediu ou nada falta na ficha **então** nada é acrescentado.
- [ ] **Dado** uma mensagem que já tem pergunta **quando** ela sai **então** nada é acrescentado.
- [ ] **Dado** um item ignorado pelo cliente **quando** o sistema acrescenta a pergunta **então** pergunta o próximo item, não o ignorado.
- [ ] O prompt diz que toda mensagem termina com uma pergunta sobre o próximo item que falta para fechar o acordo, com as exceções acima.

## Questões em aberto
- Despedida do cliente: reconhecida por regras simples ("obrigado", "até mais", "tchau", "valeu" sem outra pergunta) — suposição adotada: na dúvida, trata como despedida e não acrescenta nada (melhor não puxar do que insistir).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
| 2026-12-08 | Implementada no M28 (#307, #308) |
