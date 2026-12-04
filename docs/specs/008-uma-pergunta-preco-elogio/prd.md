# PRD 008 — Uma pergunta por mensagem, preço na hora e elogio no lugar certo

- **Status:** aprovado em 2026-12-04 · implementado em 2026-12-04 (M20)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M20 — Uma pergunta, preço na hora e elogio no lugar (#206, #207)

## Pedido original
> faça isso.

Resposta à oferta feita depois dos evals reais de 2026-12-04 (`main` em `482f680`, agente `gpt-6-luna`): abrir uma task para os itens 1 e 3 do resumo, que o código controla e que já têm conversas reais para virar teste de regressão:
- **item 1:** duas perguntas numa mensagem na hora de combinar a retirada (`quer_24x` no eval geral e `troca` no roteiro da Power, que já tinha falhado igual em 2026-12-01);
- **item 3:** cliente formal (`formal` no roteiro): o preço pedido na 1ª mensagem só saiu na 3ª resposta, a abertura saiu fora de ordem ("Ótima escolha… Boa tarde. Sou Lucas") e a mensagem final do fechamento usa emojis.

Na entrevista (2026-12-04), o dono decidiu:
- duas perguntas na mesma mensagem: o sistema **corta sempre**, em qualquer mensagem, e não só na retirada;
- retirada com o dia da compra já combinado: a IA **pergunta só o horário**, propondo o dia;
- a mensagem final do fechamento (🎉📅📍🕘 e o "Fechado!") **fica como está**.

## Problema
As conversas abaixo são dos evals reais de 2026-12-04 (clientes simulados, sem dado pessoal).

1. **Duas perguntas na mesma frase passam.** O método pede uma pergunta por mensagem, e o sistema já limpa a segunda pergunta quando ela vem **numa linha separada**. Quando vem na mesma linha, passa:
   - "Fechou, pedido confirmado. Como você vai comprar hoje, prefere retirar na loja hoje? Que horário fica melhor?" (`troca`);
   - "Pedido confirmado! Pra retirar na loja, você consegue passar hoje? Se sim, qual horário…" (`quer_24x`);
   - "Anotei que tem algumas marquinhas leves na carcaça. Qual a saúde da bateria? Você consegue mandar um print…" (`troca`, no WhatsApp).
   Na retirada, a própria instrução do sistema induz o erro: depois do "sim" ao pedido, ela manda "pergunte o dia e o horário".
2. **O preço pedido de cara não saiu na hora.** O cliente formal abriu com "Gostaria de informações sobre o iPhone 15 Pro Max 256 GB seminovo, valor à vista." O aparelho já estava definido (só havia uma opção), então o preço estava liberado pela regra de 2026-11-30 (preço em até 2 mensagens), e o sistema calculou R$ 6.499,00 naquele turno. A IA respondeu perguntando da troca, sem o valor, e o preço só saiu na 3ª resposta, depois de o cliente pedir de novo.
3. **O elogio entrou antes do cumprimento, e em dobro.** Quando a IA não elogia a escolha, o sistema acrescenta um elogio no começo da resposta. Nessa conversa a própria IA abriu com cumprimento e apresentação, e o resultado foi: "Ótima escolha: os 256GB dão espaço de sobra. Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares. (…) A cor é muito elegante. Você vai dar um aparelho usado na troca?". O elogio ficou antes do "Boa tarde", e o "A cor é muito elegante" da IA não foi reconhecido como elogio, então saíram dois.

## Objetivo
O código garante três regras do atendimento que hoje dependem da LLM: uma pergunta por mensagem, o preço na mesma resposta quando o cliente pede e o sistema já calculou, e o elogio depois do cumprimento, uma vez só.

## Quem usa
O cliente final, no WhatsApp e no chat web. O dono da loja percebe pelo atendimento e pelos evals.

## Como deve funcionar
1. **Antes de enviar qualquer resposta**, o sistema confere as perguntas. Com duas ou mais, fica a primeira, e as outras saem, na mesma linha ou em linhas diferentes. As frases sem pergunta ficam. Cumprimento ("tudo bem?", "tudo certo?") não conta como pergunta.
2. **Depois do "sim" ao pedido, na retirada na loja:**
   - se a ficha tem o dia da compra e a loja abre nesse dia, a IA pergunta só o horário, já propondo o dia e dizendo o horário da loja: "Que horas fica melhor para você retirar hoje na loja? Ela abre das 9h às 18h.";
   - sem dia combinado, ou se a loja não abre nesse dia, a pergunta é "Qual dia e horário fica bom para você retirar na loja?".
   O tratamento pedido pelo cliente vale também aqui ("para o senhor").
3. **Quando o cliente pede o preço** e o sistema calculou o valor do aparelho naquele mesmo turno, a resposta leva o valor. Vai a frase do sistema, com a pergunta da data da compra, como manda a regra de 2026-11-30. Se a IA tinha escrito outra pergunta (a da troca, por exemplo), ela sai e fica para a próxima mensagem.
4. **Quando o sistema acrescenta o elogio da escolha:**
   - se a resposta começa com cumprimento ou apresentação, o elogio entra logo depois deles;
   - se a IA já elogiou o aparelho com as próprias palavras ("A cor é muito elegante"), o sistema não acrescenta outro.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| A IA escreve "Fechou, pedido confirmado. Como você vai comprar hoje, prefere retirar na loja hoje? Que horário fica melhor?" | Sai "Fechou, pedido confirmado. Como você vai comprar hoje, prefere retirar na loja hoje?" |
| A IA escreve "Anotei que tem algumas marquinhas leves na carcaça. Qual a saúde da bateria? Você consegue mandar um print?" | Sai "Anotei que tem algumas marquinhas leves na carcaça. Qual a saúde da bateria?" |
| A IA escreve "Oi, tudo bem? Qual modelo você procura?" | Sai igual: o cumprimento não conta |
| A IA escreve uma lista de opções e uma pergunta no fim | Sai igual |
| Pedido confirmado, compra "hoje" (sexta), loja aberta das 9h às 18h, só retirada | Pergunta pronta: "Que horas fica melhor para você retirar hoje na loja? Ela abre das 9h às 18h." |
| O mesmo, com o tratamento "o senhor" | "Que horas fica melhor para o senhor retirar hoje na loja? Ela abre das 9h às 18h." |
| Compra para daqui a 20 dias, num dia em que a loja abre | Pergunta só o horário daquele dia, com o dia escrito ("no dia 10/12") |
| Compra "hoje" num domingo, com a loja fechada | "Qual dia e horário fica bom para você retirar na loja?" |
| A loja também entrega por motoboy | Primeiro "Você prefere retirar na loja ou receber por motoboy?" (como hoje); escolhida a retirada, vale a regra acima |
| Cliente formal pede o valor à vista na 1ª mensagem, o item fica definido e o sistema calcula R$ 6.499,00 no turno, mas a IA pergunta da troca sem o valor | A resposta sai com o valor ("sai por *R$ 6.499,00* à vista no Pix…") e a pergunta da data da compra; a pergunta da troca sai |
| O cliente pede o preço, mas o preço ainda não está liberado (aparelho não definido, 1º pedido) | Nada muda: vale a regra de 2026-11-30 |
| A IA abre com "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares." e não elogia a escolha | O elogio entra depois da apresentação: "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares. Ótima escolha: os 256GB dão espaço de sobra. …" |
| A IA já escreveu "A cor é muito elegante." sobre o item confirmado | O sistema não acrescenta outro elogio |

## Casos de borda
- **Pergunta dentro de mensagem pronta do sistema** (ficha, fechamento): essas mensagens já têm uma pergunta só e não são alteradas.
- **Loja sem horário cadastrado para o dia:** pergunta de dia e horário, sem citar o horário da loja.
- **Compra "hoje" depois do fechamento da loja:** pergunta de dia e horário (o dia de hoje não serve).
- **A IA escreve a pergunta pronta com outras palavras:** a regra da pergunta única segura o resultado (no máximo uma pergunta).
- **O preço vai na resposta e a IA também escreveu o valor certo:** não duplica.
- **A IA escreveu um valor diferente do calculado:** continua valendo a barreira que já existe (valores só de ferramenta). Esta task não muda isso.

## Fora do escopo
- A mensagem final do fechamento (🎉📅📍🕘 e o "Fechado!"): fica como está, por decisão do dono.
- O elogio genérico ou ausente dos casos `picadas` e `reset_whatsapp` (item 2 do resumo dos evals).
- O erro de ferramenta em `orcamento`, o juiz do `pedido_humano` e a bandeira do cartão perguntada de novo em `quer_24x`.
- Garantir o preço quando a IA nem consulta o preço no turno: fica a regra atual (o 2º pedido libera).
- Mudar o roteiro da Power, o eval ou o juiz.

## Critérios de aceite
Cada um vira teste com a resposta real da LLM (evals de 2026-12-04) como entrada, sem chamar a LLM.
- [ ] **Dado** a resposta "Fechou, pedido confirmado. Como você vai comprar hoje, prefere retirar na loja hoje? Que horário fica melhor?", **quando** o sistema prepara o envio, **então** sai só a primeira pergunta.
- [ ] **Dado** a resposta "Anotei que tem algumas marquinhas leves na carcaça. Qual a saúde da bateria? Você consegue mandar um print?", **quando** o sistema prepara o envio, **então** sai só "Qual a saúde da bateria?" como pergunta.
- [ ] **Dado** "Oi, tudo bem? Qual modelo você procura?", **quando** o sistema prepara o envio, **então** a mensagem não muda.
- [ ] **Dado** um pedido confirmado com compra "hoje" numa sexta e a loja aberta das 9h às 18h, **quando** a IA vai combinar a retirada, **então** a pergunta pronta pede só o horário de hoje e cita o horário da loja (e usa "o senhor" se o cliente pediu).
- [ ] **Dado** uma compra sem data, ou num dia em que a loja fecha, **quando** a IA vai combinar a retirada, **então** a pergunta pronta é "Qual dia e horário fica bom para você retirar na loja?".
- [ ] **Dado** o cliente formal pedindo o valor à vista na 1ª mensagem e o sistema calculando R$ 6.499,00 no turno, **quando** a IA responde perguntando da troca sem o valor, **então** a resposta enviada traz o valor e a pergunta da data da compra, e não a da troca.
- [ ] **Dado** a abertura "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares." sem elogio e com item confirmado, **quando** o sistema acrescenta o elogio, **então** ele entra depois da apresentação.
- [ ] **Dado** uma resposta que já diz "A cor é muito elegante." sobre o item confirmado, **quando** o sistema confere o elogio, **então** não acrescenta outro.
- [ ] **Dado** a mudança, **quando** o CI roda o eval e o roteiro da Power em modo fake, **então** os dois continuam passando.

## Questões em aberto
- Com duas perguntas, qual fica? Suposição: a primeira. Normalmente é a do passo atual, e a pergunta pronta do sistema vem primeiro.
- Na resposta em que o sistema põe o preço, a pergunta da IA sai mesmo se não for a da troca? Suposição: sim. A mensagem do preço já termina com a pergunta da data da compra, e a regra da pergunta única vale.
- Confirmação com LLM real: os evals reais custam dinheiro e só rodam com o OK do dono. Suposição: a aceitação é pelos testes com as respostas reais; uma rodada real depois do merge é opcional.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-04 | Rascunho inicial |
| 2026-12-04 | Aprovado; publicado como M20 (#206, #207) |
| 2026-12-04 | Implementado (M20) |
