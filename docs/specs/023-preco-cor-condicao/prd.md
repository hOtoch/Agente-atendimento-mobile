# PRD 023 — Preço por aparelho, condição e data; cor só quando muda o valor; lista de cores

- **Status:** aprovado em 2026-12-10
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M34 — Preço sem enrolação e lista de cores (#388 a #392)

## Pedido original
> A questão do preço deve ficar presa apenas na escolha do aparelho, capacidade e data de compra, a cor deve ser solicitada mas caso o cliente não escolha alguma devemos seguir com a exibição do valor [...] e caso o cliente ao receber o valor demonstrar desinteresse ou pedir desconto, podemos oferecer a cor do aparelho mais barata. Além disso, [...] a exibição das cores deve ser feita em lista com a primeira letra em maiúsculo e deve ser exibida todas as cores de uma vez.
>
> (ajuste do dono, 2026-12-10) Vamos manter a trava para a condição; caso o cliente não informe a condição, oferecemos a opção nova e a seminova, destacando primeiro a opção nova. Sobre a cor: caso as cores gerem diferença de preço para o mesmo aparelho + condição, a IA deve insistir para que o cliente escolha uma cor, informando que precisa dessa informação para passar o valor. Caso a cor não altere o valor, já pode passar o valor sem precisar da escolha do cliente.

## Problema
Na rodada 4 de testes (2026-12-09), a maior causa de falha foi o preço preso atrás de perguntas. O cliente pedia o valor e a IA perguntava a cor, depois novo ou seminovo, e respondia com "a partir de R$ X". Em um caso foram 4 mensagens sem preço. Em outro, a IA disse que "o valor depende da cor" quando as duas cores tinham o mesmo preço. As cores apareciam soltas na frase, no máximo 3 por vez, e a cliente que pedia uma cor que não existia não recebia as alternativas.

## Objetivo
O cliente sabe exatamente o que falta para receber o preço e recebe o valor exato assim que isso estiver respondido. A cor só segura o preço quando muda o valor. As cores aparecem todas de uma vez, numa lista fácil de ler.

## Quem usa
Cliente final (WhatsApp e site); dono da loja, que quer o preço dito cedo e sem erro.

## Como deve funcionar
1. O cliente fala o aparelho. A IA pergunta o que falta, uma coisa por mensagem: **capacidade** e **data da compra**.
2. Com modelo, capacidade e data respondidos:
   - **Condição não informada** (novo ou seminovo) e as duas existem: a IA mostra os **dois preços, o novo primeiro**, e pergunta qual ele prefere.
   - **Condição informada** (ou só uma existe): segue para a cor.
3. **Cor:**
   - Se todas as cores daquele aparelho + condição têm **o mesmo preço**, o valor sai na hora. A IA pode perguntar a cor depois, mas o preço não espera.
   - Se as cores têm **preços diferentes**, a IA mostra a lista de cores e diz que precisa da cor para passar o valor exato. Se o cliente pedir o preço sem escolher, ela **insiste** (mesma explicação).
   - Se, depois da insistência, o cliente disser "tanto faz" ou ignorar a pergunta de novo, o valor sai pela **cor mais cara**, citando a cor.
4. **Lista de cores:** sempre todas as cores disponíveis de uma vez, uma por linha, com a primeira letra maiúscula. Quando a cor pedida não existe: "Não temos rosa nessa versão, mas temos:" seguido da lista.
5. **Negociação:** se, depois de ver o preço, o cliente pedir desconto ou mostrar desinteresse ("tá caro", "vou pensar", "achei salgado") e existir **cor mais barata** do mesmo aparelho + condição, a IA oferece essa cor com o valor dela antes de qualquer degrau de desconto. Uma vez por conversa. Sem cor mais barata, segue a negociação de hoje (degraus de desconto).
6. Parcela e valor no cartão sempre calculados a partir do valor exato da opção mostrada.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| "Quanto tá o iPhone 15?" (nada mais dito) | Sem valor. Pergunta a capacidade |
| iPhone 15 128GB, sem data, cliente pede o preço pela 2ª e 3ª vez | Sem valor. A IA explica que precisa saber para quando é a compra e pergunta a data (trava total) |
| iPhone 15 128GB, "compro essa semana", condição não dita, novo R$ 5.499 e seminovo R$ 4.299 | "Novo: R$ 5.499 à vista; seminovo: R$ 4.299 à vista" (novo primeiro, com parcela de cada) + "qual prefere?" |
| iPhone 15 128GB novo, data dita, cores Preto e Azul a R$ 5.499 | Valor exato na hora (R$ 5.499) sem esperar a cor |
| iPhone 15 128GB novo, data dita, Preto R$ 5.499 e Rosa R$ 5.299 | Lista "- Preto / - Rosa" e "preciso da cor para te passar o valor exato". Sem valor |
| Mesmo caso, cliente: "só me fala o preço" | A IA insiste: lista de novo (ou cita) e explica por que precisa da cor. Sem valor |
| Mesmo caso, depois da insistência: "tanto faz" | "Na cor Preto sai por R$ 5.499 à vista" (a mais cara) |
| Viu R$ 5.499 (Preto) e respondeu "achei caro" | "Na cor Rosa sai por R$ 5.299 à vista" (oferta da cor mais barata), uma vez |
| Viu R$ 5.299 (Rosa, já a mais barata) e pediu desconto | Fluxo de desconto de hoje (`liberar_desconto`) |
| Cliente pede "tem lilás?" e não há lilás | "Não temos lilás nessa versão, mas temos:" + lista com todas as cores |
| Modelo com 6 cores | As 6 na lista, sem "tenho mais 3, quer ver?" |

Formato da lista:
```
- Preto
- Azul
- Rosa
```

## Casos de borda
- Só uma condição em estoque → não há escolha de condição; segue para a cor.
- Só uma cor em estoque → não há pergunta de cor; o valor sai.
- Condição não informada e, dentro de uma condição, as cores têm preços diferentes → nos dois preços aparece o valor da cor mais cara de cada condição; a escolha da cor vem depois da condição (ver Questões em aberto).
- Cor sem cadastro no ERP ("não informada") → não entra na lista; se for a única, segue a regra de hoje ("cor a confirmar com o vendedor") e o valor sai.
- Cliente responde a data com "ainda não sei" → conta como respondida (não trava para sempre).
- Cliente muda a capacidade ou a condição depois do preço → o valor é recalculado para a nova opção; a oferta da cor mais barata pode acontecer de novo para o novo aparelho.
- Orçamento informado e nada cabe → regra de hoje (sem valores, recomenda opção dentro do orçamento).

## Fora do escopo
- Política de desconto cadastrável por loja, resposta ao preço do concorrente e o resto dos itens da rodada 4 (vão em specs seguintes).
- Troca: a estimativa e o valor da troca continuam com as regras de hoje.
- Proposta completa (`calcular_proposta`) e fechamento: sem mudança.
- Mudança de tela no painel.

## Critérios de aceite
- [ ] **Dado** modelo e capacidade sem data **quando** o cliente pede o preço (1ª, 2ª ou 3ª vez) **então** nenhum valor sai e a IA pergunta a data.
- [ ] **Dado** modelo sem capacidade **quando** o cliente pede o preço **então** nenhum valor (nem "a partir de") sai e a IA pergunta a capacidade.
- [ ] **Dado** modelo, capacidade e data, condição não dita e as duas condições em estoque **quando** pede o preço **então** saem os dois preços, o novo primeiro, cada um com o parcelamento, e a pergunta de qual prefere.
- [ ] **Dado** aparelho + condição com todas as cores no mesmo preço **quando** pede o preço **então** o valor exato sai sem a cor escolhida.
- [ ] **Dado** aparelho + condição com cores de preços diferentes **quando** pede o preço sem cor **então** sai a lista de cores e o aviso de que a cor define o valor, sem nenhum valor.
- [ ] **Dado** o caso anterior já insistido **quando** o cliente diz "tanto faz" ou ignora a cor **então** sai o valor da cor mais cara, com o nome da cor.
- [ ] **Dado** preço mostrado de uma cor que não é a mais barata **quando** o cliente pede desconto ou diz que achou caro **então** a IA oferece a cor mais barata com o valor dela, uma vez, antes dos degraus de desconto.
- [ ] **Dado** um modelo com N cores **quando** a IA lista as cores **então** aparecem as N, uma por linha com "- " e primeira letra maiúscula, sem limite de 3.
- [ ] **Dado** cor pedida inexistente **quando** a IA responde **então** diz que não tem essa cor e lista todas as disponíveis.
- [ ] Os casos da rodada 4 (preço preso atrás da cor, "depende da cor" com cores no mesmo preço, cor pedida inexistente sem alternativas) viram testes de regressão.

## Questões em aberto
- Condição não dita **e** cores com preços diferentes dentro da condição: qual valor aparece em "novo" e "seminovo"? — suposição adotada: o da cor mais cara de cada condição (coerente com o "tanto faz"), sem "a partir de"; depois da escolha da condição, a regra da cor vale normalmente.
- O que conta como "desinteresse" — suposição adotada: lista fixa de expressões no código ("caro", "salgado", "vou pensar", "tá puxado", "não compensa", "fora do orçamento" e similares) mais o pedido de desconto que já é detectado hoje.
- Capacidade ignorada (hoje gera faixa "a partir de") — suposição adotada: a faixa deixa de existir; a IA pergunta a capacidade de novo, listando as capacidades.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-10 | Rascunho inicial |
