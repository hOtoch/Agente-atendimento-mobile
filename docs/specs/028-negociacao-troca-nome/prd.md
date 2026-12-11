# PRD 028 — Nome do WhatsApp, valor da troca opcional e negociação sem repetir a ficha

- **Status:** aprovado em 2026-12-11 (aprovação automática autorizada pelo dono)
- **Origem:** conversa de teste do dono em 2026-12-11 (iPhone 15 Pro Max 256GB seminovo com um iPhone 12 128GB na troca) e três pedidos novos do dono no mesmo dia.

## Problemas da conversa de 2026-12-11
1. **O preço com troca saiu antes da data da compra.** Ao fechar a avaliação do usado, a estimativa já trouxe "com a troca fica R$ 3.470,00 no Pix". Logo em seguida a IA disse que precisava da data para passar o valor. A estimativa (`registrar_usado`) não passa pela trava de preço da spec 023.
2. **"Consegue melhorar esse valor?" não virou desconto.** A IA repetiu o preço e ofereceu outra cor **mais cara**, com um valor sem a troca ao lado de outro com a troca.
3. **"Vi mais barato em outra loja" foi ignorado.** Não havia valor, mas a regra manda perguntar quanto estava.
4. **"3.470 tá puxado"** não foi tratado como desinteresse. A IA fez duas perguntas na mesma mensagem (data e forma de pagamento).
5. **Contraproposta com valor** ("se fizer 3.300 no Pix eu fecho hoje"): a ficha saiu com R$ 100 de desconto e a IA não disse nada sobre os R$ 3.300.
6. **A mensagem final omitiu a linha do desconto** que a ficha mostrava.

## Pedidos novos do dono
7. **Nome pelo WhatsApp.** A IA chama o cliente pelo nome do perfil do WhatsApp.
   - Usa só o primeiro nome, sem emoji.
   - Se o perfil não parecer nome de pessoa ("Loja do Zé", "Assistência 24h", só emoji ou número), pergunta "como posso te chamar?" uma vez.
   - Se o cliente disser o nome ("meu nome é Ricardo"), passa a usar o que ele disse.
8. **Valor do usado só com a opção da loja.**
   - Nova opção no passo Troca do painel: "Mostrar ao cliente quanto vale o aparelho da troca". Ela começa **desmarcada** em todas as lojas, inclusive nas que já existem.
   - **Desmarcada:**
     - a IA não diz por conta própria quanto vale o usado; mostra só o valor final do aparelho com a troca já descontada;
     - a ficha e a mensagem final dizem "troca do seu iPhone 12 já descontada", sem o valor;
     - se o cliente perguntar diretamente quanto vale o aparelho dele, a IA diz o valor da pré-análise.
   - **Marcada:** fica como hoje.
9. **Desconto sem repetir a ficha.**
   - Ao conseguir um desconto, a IA diz quanto conseguiu, o valor novo e pergunta se faz sentido ("Consegui R$ 100: fica R$ 3.370,00 no Pix. Fechamos assim?"). Ela não reenvia a ficha.
   - Novo desconto antes da confirmação só atualiza o valor, em uma frase.
   - Quando o cliente aceita, sai a ficha final de confirmação, uma vez só, com o desconto. A confirmação dela segue para o fechamento como hoje.

## Comportamento esperado
- **Preço com troca:** só depois da data da compra.
  - Sem data, a avaliação fechada não traz o preço com a troca. Ela traz o valor do usado, se a opção da loja estiver marcada, ou só o aviso de que a troca será descontada, e a próxima pergunta é a data.
  - Com a data, o preço com a troca sai normalmente.
- **Pedido de desconto com o preço já mostrado:** sempre passa pela ferramenta de desconto (degrau ou cor mais barata).
  - O código confere que a ferramenta foi chamada.
  - Uma cor alternativa só é oferecida se for mais barata.
  - Valores lado a lado sempre na mesma base: os dois com a troca ou os dois sem.
- **Concorrente:**
  - Sem valor ("vi mais barato"), a IA pergunta quanto estava.
  - Com valor, o código compara, como no M35.
- **Contraproposta do cliente com valor** ("faz 3.300?"): é tratada como o preço de um concorrente.
  - O código libera degraus até chegar ao valor pedido ou ao teto.
  - Se não chegar, a IA diz até onde chega e chama o vendedor.
- **"Tá puxado", "tá salgado", "achei caro":** contam como desinteresse e disparam a oferta da cor mais barata ou o degrau de desconto.
- **Mensagem final:** repete as linhas da ficha, inclusive o desconto.

## Fora do escopo (spec 029, respostas confiáveis)
- Aceite condicional ("se a garantia estiver ok eu fecho") virando pedido fechado.
- A promessa "peço para confirmarem a garantia" não cumprida.
- O horário da retirada inventado.
- O cadastro de garantia, nota fiscal e procedência.

## Critérios de aceite
1. A avaliação fechada sem data não traz o preço com a troca; com a data, traz. É a regressão do caso de 2026-12-11.
2. "Consegue melhorar esse valor?" com o preço mostrado sem chamada de `liberar_desconto` faz o verificador pedir a chamada. A alternativa de cor mais cara nunca é oferecida como resposta a pedido de desconto.
3. "Vi mais barato em outra loja" sem valor leva a resposta a perguntar o valor. "Faz 3.300 no Pix?" passa pela comparação, com degraus até o valor ou o teto.
4. "Tá puxado" conta como desinteresse.
5. A mensagem final tem a linha do desconto quando houve desconto.
6. Nome:
   - "Murillo Pinna" no perfil → "Murillo";
   - "🔥Mari🔥" → "Mari";
   - "Loja do Zé" → sem nome e a IA pergunta uma vez;
   - "meu nome é Ricardo" → "Ricardo".
7. Opção da troca:
   - desmarcada: estimativa, ficha e fechamento sem o valor do usado, e com ele só se o cliente perguntar;
   - marcada: como hoje;
   - migration com padrão `false`;
   - a API e o painel leem e gravam a opção.
8. Desconto com a ficha já enviada: a resposta é a frase do desconto, sem a ficha. O aceite seguinte gera a ficha uma vez, com o desconto.
