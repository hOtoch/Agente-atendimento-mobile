# PRD 010 — Preço sem trava e nenhuma pergunta repetida

- **Status:** aprovado em 2026-12-05 · implementado em 2026-12-05 (M22)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M22 — Preço sem trava e nenhuma pergunta repetida (#235–#240)

## Pedido original
> spec B: preço sem trava e anti-repetição

Origem: relatório externo da bateria de testes de 02 e 03/12/2026 na loja demo (22 personas no chat web). O relatório não entra no repositório. A spec 009 (M21) cobriu a parte "não perder lead". Esta spec cobre a parte "preço segurado em loop" e "mesma pergunta repetida", itens 5 e 6 do plano de correção do relatório.

Decisões do dono:
- **em 2026-12-04, antes da entrevista:**
  - a IA **nunca pergunta a bandeira do cartão**. A parcela é calculada sempre pela **maior taxa** entre as bandeiras e dita como "até Nx de R$ X";
  - a **data prevista da compra não trava** a estimativa da parcela nem a do valor da troca. Ela continua valendo para a oportunidade única e para o fechamento;
- **na entrevista de 2026-12-05:**
  - **valor da troca:** com o modelo e a capacidade do usado, a IA já diz "até R$ X se estiver sem detalhes" e segue perguntando o estado. Com o estado completo, dá o valor estimado. Os dois são pré-análise, confirmada na loja;
  - **diferença a pagar:** com o preço do aparelho e a estimativa da troca, a IA já mostra a diferença no Pix e no cartão, sem esperar a data e a forma de pagamento;
  - **parcelas:** sem número pedido, mostra o máximo da loja; com número pedido (10x, 12x), mostra esse número;
  - **sem repetir pergunta:** a mesma pergunta nunca sai em duas respostas seguidas. Na segunda vez, a IA assume o padrão do assunto e avança. Os padrões estão em "Regras";
  - **preço do aparelho:** a regra de 30/11 continua. Com o produto definido, o preço sai no 1º pedido; só com o modelo, sai a faixa "a partir de" no 2º pedido;
  - **custo do roteiro com a LLM real:** o teto sobe de US$ 0,50 para **US$ 0,70** por rodada, no deploy e no teste automático de perfil, para caberem 3 casos novos.

## Problema
No teste, o preço some quando o cliente dá os dados aos poucos ou pergunta do parcelamento:
- **cliente de gíria trocando o iPhone 13:** 7 mensagens e nenhum valor. A última dele era "passa a visão". A IA perguntou a capacidade 6 vezes seguidas;
- **cliente de parcelamento:** 5 mensagens sem nenhum valor, nem o preço à vista;
- **cliente com tudo na 1ª mensagem** (15 Pro 256 preto, troca do 12 com bateria, estado e data, Pix): não recebeu o valor da troca. Só recebeu preço quando tirou a troca;
- **parcela negada:** o cliente de orçamento recebeu "18x de R$ 191,73" e, na mensagem seguinte, o 12x foi negado "por falta da bandeira";
- **pergunta repetida:**
  - "Qual cor?" saiu 7 vezes na conversa de desconto, inclusive depois de "qual o menor preço final mesmo?";
  - o cliente idoso ouviu a pergunta do orçamento 4 vezes e nunca recebeu uma sugestão de modelo.

Causa no código:
- o valor da troca e qualquer parcela que não seja a máxima só saem pela proposta completa, que exige a ficha inteira: estado do usado, data, forma de pagamento e bandeira;
- nada impede a IA de mandar a mesma pergunta resposta após resposta.

## Objetivo
O cliente recebe um valor estimado, incluindo o da troca, até a 2ª resposta da IA. Nenhuma pergunta sai duas vezes seguidas. A proposta final continua sendo confirmada na ficha de confirmação, como hoje.

## Quem usa
- **Cliente final**, no WhatsApp e no chat web: recebe valor cedo, sem interrogatório.
- **Vendedor**: recebe o lead com a ficha preenchida como hoje. A bandeira não vem mais, porque a loja vê o cartão na hora.
- **Dono da loja**: nada muda no painel.

## Como deve funcionar
1. **Preço do aparelho:** como hoje. Com o produto definido, sai no 1º pedido: o preço à vista e "até Nx de R$ X" no cartão. Só com o modelo, sai "a partir de" no 2º pedido.
2. **Valor da troca, em dois passos:**
   - assim que o cliente diz o modelo e a capacidade do usado: "o seu 13 de 128GB vale **até** R$ 2.000 na troca, se estiver sem detalhes". Na mesma mensagem vem a próxima pergunta do estado;
   - com tela, traseira, carcaça e bateria respondidos: "pelo que você me contou, o seu 13 fica em torno de R$ 1.620 na troca". A IA sempre diz que é uma pré-análise, confirmada na loja com o aparelho em mãos;
   - se o cliente já contou parte do estado (ex.: "tela trincada"), o "até" já desconta o que ele contou. O que ele não contou conta como sem detalhe.
3. **Diferença a pagar:** com o preço do aparelho e a estimativa da troca, a IA mostra "dando o seu 13, fica R$ 3.100 de diferença no Pix ou até 12x de R$ 310 no cartão". Enquanto o estado não estiver completo, a diferença também vem como estimativa: "a partir de".
4. **Parcelas:**
   - sem número pedido: o máximo da loja;
   - com número pedido: aquele número, se a loja parcela até ali;
   - sempre pela maior taxa entre as bandeiras, dito como "até Nx de R$ X". A IA nunca pergunta a bandeira, nem para a proposta final.
5. **Data e forma de pagamento** não seguram nenhuma estimativa. A IA continua perguntando, uma coisa por vez, porque são necessárias para a proposta final e para a oportunidade única.
6. **Proposta final** (ficha de confirmação e fechamento): continua exigindo o produto, a troca avaliada (se houver), a data e a forma de pagamento. Só a bandeira sai da lista. A parcela da proposta final também é "até", pela maior taxa.
7. **Nenhuma pergunta repetida em sequência.** Se a IA perguntou algo e o cliente não respondeu, na resposta seguinte ela não pergunta o mesmo. Ela assume o padrão do assunto e avança. O sistema confere isso em toda resposta.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| "aceita meu 13 na troca?" e depois "128, bateria 82, tela trincada" | 1ª resposta: pergunta a capacidade do 13 (ou já dá o "até", se o cliente disse). 2ª resposta: o valor estimado da troca do 13 de 128GB com tela trincada, já com o desconto de tela. A bateria de 82% só desconta se estiver abaixo do limite da tabela |
| O cliente só diz "tenho um 13 de 128 pra dar" | "Vale até R$ <valor sem detalhes da tabela> se estiver sem detalhes", mais uma pergunta do estado |
| O 13 de 128GB vale R$ 2.000 sem detalhes; desconto de tela R$ 380; o cliente disse "tela trincada" | "Até R$ 1.620" enquanto faltam traseira, carcaça e bateria |
| Aparelho de R$ 5.000 e troca estimada de R$ 1.620 | "Fica R$ 3.380 de diferença no Pix ou até 12x de R$ <conta pela maior taxa> no cartão" |
| "quanto fica em 10x?" com o aparelho definido, sem bandeira nem data | O valor de 10x pela maior taxa, como "10x de até R$ X". Nunca "preciso da bandeira" |
| "quanto fica em 24x?" numa loja que parcela até 18x | Diz que parcela até 18x e mostra o 18x |
| Loja que não parcela no cartão | Só o valor à vista, como hoje |
| A IA perguntou "Qual capacidade?" e o cliente respondeu "passa a visão" | A resposta seguinte não pergunta a capacidade: dá o preço "a partir de" da menor capacidade com estoque e as outras capacidades |
| A IA perguntou "Qual cor?" e o cliente perguntou "qual o menor preço final?" | Não pergunta a cor de novo: responde o preço. A cor só é perguntada na hora de fechar, e a IA nunca escolhe a cor pelo cliente |
| A IA perguntou o orçamento e o cliente não disse | Na resposta seguinte, sugere 2 ou 3 iPhones de entrada com preço, em vez de perguntar o orçamento de novo |
| A IA perguntou a data e o cliente ignorou | Na resposta seguinte não pergunta a data: segue com o que falta (a estimativa não depende dela). Volta a perguntar depois, se for preciso para fechar |
| A IA perguntou a forma de pagamento e o cliente ignorou | Na resposta seguinte não repete: mostra o Pix e o máximo no cartão |
| Cliente com tudo na 1ª mensagem: 15 Pro 256 preto, troca do 12 com estado completo, data e Pix | 1ª resposta: o preço do 15 Pro, o valor estimado da troca do 12 e a diferença no Pix |

## Casos de borda
- **Usado fora da tabela da loja** (ex.: iPhone XR): como hoje, a IA diz que a avaliação é feita na loja e dá o preço do aparelho sem desconto da troca. Não inventa valor.
- **A troca vale mais que o aparelho:** a diferença é zero, nunca negativa. A IA diz que a troca cobre o aparelho, sem prometer devolver a sobra, como já é a regra da proposta.
- **Loja sem taxa cadastrada para o número pedido:** usa a taxa de referência, como hoje ("igual" = Mastercard). Sem nenhuma taxa: diz só o valor à vista.
- **O cliente muda o usado ou o aparelho:** a estimativa refaz com o novo dado. O padrão assumido de um assunto vale só até o cliente responder.
- **O cliente responde a pergunta depois** (ex.: diz a capacidade duas mensagens mais tarde): o dado vale normalmente e substitui o padrão.
- **A pergunta repetida vem dentro de uma mensagem pronta do sistema** (ficha de confirmação, pergunta da retirada): a regra vale do mesmo jeito. Se o cliente ignorou a pergunta da retirada, a IA não a manda de novo seguida; responde o que ele perguntou e retoma depois.
- **O cliente pede a mesma coisa duas vezes** (ex.: "e o preço?" de novo): responder de novo não é repetição de pergunta. A regra é só sobre perguntas da IA.

## Fora do escopo
- Catálogo (cores duplicadas, máximo de 3 opções, equivalentes da mesma linha) e cadastro da loja (garantia, nota fiscal, juros, moedas, embalagem, entrega): spec C.
- Mudar quando sai o preço do aparelho (continua: produto definido ou 2º pedido).
- Taxa de juros por parcela dita ao cliente ("qual o juros?"): depende do cadastro, spec C.
- Desconto no débito e pagamento dividido (metade no Pix, metade no cartão): spec C.
- Erros de fato (anotar caixa que não existe, escolher cor sozinho com elogio) e tom (vocativo sem gíria, 1ª frase em português na conversa em espanhol): ficam para outra spec. Aqui entra só a parte da cor: a IA não pergunta a cor antes do preço nem escolhe por ele.

## Critérios de aceite
- [ ] **Dado** o cliente que pediu o preço com o aparelho definido **quando** pergunta "quanto fica em 10x?" sem ter dito a bandeira nem a data **então** recebe o valor de 10x pela maior taxa, como "até", e nenhuma pergunta de bandeira.
- [ ] **Dado** a ficha com troca **quando** o cliente informa modelo e capacidade do usado **então** a resposta traz "até R$ X" pela tabela da loja (valor sem detalhes, menos os descontos que ele já contou) e uma pergunta do estado.
- [ ] **Dado** o estado do usado completo **quando** a IA responde **então** traz o valor estimado da troca calculado pela tabela, com o aviso de pré-análise, sem exigir data, forma de pagamento nem bandeira.
- [ ] **Dado** o preço do aparelho e a estimativa da troca **quando** a IA responde **então** mostra a diferença no Pix e o parcelamento máximo (ou o número pedido) pela maior taxa, nunca negativa.
- [ ] **Dado** o usado fora da tabela **quando** o cliente informa o modelo **então** a IA diz que a avaliação é na loja e não cita valor de troca.
- [ ] **Dado** a ficha sem bandeira **quando** a IA monta a proposta final **então** a ficha de confirmação sai, com a parcela "até" pela maior taxa. A bandeira não é mais pendência.
- [ ] **Dado** a ficha sem data **quando** o cliente pede a estimativa da parcela ou da troca **então** recebe a estimativa. A ficha de confirmação final continua pedindo a data.
- [ ] **Dado** que a IA perguntou X na resposta anterior e o cliente não respondeu **quando** a IA monta a próxima resposta **então** ela não pergunta X de novo e aplica o padrão do assunto (capacidade: "a partir de" da menor com estoque; cor: só no fechamento; orçamento: 2 ou 3 iPhones de entrada com preço; data: segue sem ela; pagamento: Pix e máximo no cartão).
- [ ] **Dado** os casos do roteiro da Power para as personas 2 (gíria com troca do 13), 14 (parcelamento) e 22 (tudo na 1ª mensagem) **quando** o roteiro roda **então** cada um recebe valor, incluindo o da troca quando há troca, até a 2ª resposta, e nenhum tem pergunta repetida em sequência. Isso vale no roteiro grátis (CI) e no real, sob o teto novo de US$ 0,70.
- [ ] **Dado** o deploy e o teste automático de perfil **quando** rodam o roteiro real **então** o teto padrão é US$ 0,70, e o CLAUDE.md §1.6 registra a mudança.

## Questões em aberto
- **"Até R$ X" com o estado parcial:** o que o cliente não contou conta como sem detalhe. Isso pode prometer mais do que o aparelho vale. Suposição adotada: aceitável, porque é dito como "até" e "pré-análise, confirmada na loja", como já é a regra da avaliação (context.md §3).
- **Valor de "R$ 3.100" nos exemplos:** é ilustrativo. Os testes usam a tabela e as taxas da loja demo.
- **Detectar "mesma pergunta":** a comparação é por assunto (capacidade, cor, orçamento, data, pagamento, troca e estado do usado), não por texto exato. Suposição adotada: perguntas que não se encaixam em nenhum assunto (ex.: "posso te ajudar com mais alguma coisa?") ficam fora da regra.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-05 | Rascunho inicial |
| 2026-12-05 | Implementado no M22 |
