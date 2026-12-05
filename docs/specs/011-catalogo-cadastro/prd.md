# PRD 011 — Catálogo limpo e cadastro que responde

- **Status:** aprovado em 2026-12-05 · implementado em 2026-12-05 (M23)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M23 — Catálogo limpo e cadastro que responde (#248–#254)

## Pedido original
> spec C: catálogo e cadastro da loja (itens 7 e 8 do relatório de testes de 2026-12-03)

Origem: relatório externo da bateria de testes de 02 e 03/12/2026 na loja demo (22 personas no chat web). O relatório não entra no repositório. A spec 009 (M21) e a spec 010 (M22) cobriram os itens 3 a 6. Esta spec cobre os itens 7 (catálogo), 8 (cadastro da loja) e 9 (erro técnico que chega ao cliente).

Decisões do dono na entrevista de 2026-12-05:
- **moedas:** a loja marca no cadastro as moedas que aceita (dólar, guarani). A IA diz o que a loja aceita e que a cotação é a do dia, na loja. **Não converte preço**;
- **pagamento misto** ("metade no Pix, metade no cartão"): o código calcula com a regra de entrada + cartão que já existe, com a entrada paga no Pix. Só vale se a loja aceita entrada + cartão. **A parte do Pix não ganha o desconto do Pix**: o desconto vale só para quem paga tudo no Pix;
- **juros:** a IA responde com o valor da parcela e o total no cartão, calculados pelo código. Se a loja não repassa a taxa, diz "sem juros". Não mostra a porcentagem;
- **débito:** regra própria no cadastro. A loja escolhe entre débito pelo preço normal, com a taxa da maquininha (como hoje) ou com desconto de X%;
- **cadastro novo:** nota fiscal (emite ou não), garantia separada para novo e seminovo e um campo livre "outras informações". Embalagem para presente, estacionamento e afins entram no campo livre;
- **equivalente** (aparelho pedido fora do estoque): até 3 aparelhos do **mesmo nível** (entrada, intermediário ou topo), **de qualquer marca**, os mais novos primeiro;
- **um passo acima:** só o mesmo aparelho com mais memória ou um modelo mais novo da mesma linha. Aparelho de geração anterior nunca é "acima", mesmo sendo mais caro;
- **cor sem nome no ERP:** a unidade fica fora da lista de cores;
- **muitas cores:** a IA mostra as 3 com mais unidades e diz quantas cores mais existem. Só lista o resto se o cliente pedir;
- **item 9** entra nesta spec.

## Problema
No teste, o catálogo apareceu sujo e a IA ficou sem resposta para perguntas comuns:
- **cores duplicadas:** "Desert" e "Desert Titanium" como duas opções, "Natural Titanium" duas vezes, e uma opção "sem cor informada";
- **listas longas:** 8 a 10 cores numa mensagem só (iPhone 14 e 16 Pro Max);
- **equivalente sem sentido:**
  - Galaxy S24 virou Samsung A21s, um aparelho de entrada de 2020;
  - S24 FE virou A37;
- **"um passo acima" errado:** na sugestão de presente, o iPhone 13 Pro Max apareceu como "um passo acima" do iPhone 17;
- **erro técnico:** no iPhone 12 mini rosa, a mensagem "a consulta ao estoque apresentou um erro" chegou ao cliente;
- **perguntas sem resposta:**
  - garantia do seminovo: "o vendedor confirma esse dado";
  - nota fiscal: "não tenho a informação";
  - taxa de juros do parcelamento: nenhuma resposta em 3 tentativas;
  - desconto no débito: "vejo quando a ficha estiver pronta";
  - pagar em dólar ou guarani: nenhuma resposta;
  - metade no Pix e metade no cartão: transbordo e silêncio;
  - embalagem para presente: "não consigo confirmar".

Causa no código:
- **cores:**
  - "Desert" não é reconhecido como apelido de "Desert Titanium";
  - a conferência do estoque ao vivo regrava a cor crua do ERP por cima da cor já unificada;
  - a cor vazia do ERP vira uma opção chamada "não informada";
- **muitas cores:** a frase "também tem..." lista todas as cores que sobram;
- **equivalente:**
  - o nível dos aparelhos é calculado errado (o A21s entra como intermediário, junto com o S24);
  - a geração compara números de linhas diferentes (A21 contra S24);
- **passo acima:** é o próximo mais caro, de qualquer modelo;
- **cadastro:**
  - não há campo de nota fiscal, moeda, débito com desconto nem texto livre;
  - a garantia é um texto só;
  - a IA não reconhece as perguntas de juros, débito, moeda e pagamento misto.

## Objetivo
Toda lista de aparelhos e cores que a IA mostra é limpa, curta e faz sentido para o cliente. As perguntas comuns de pagamento e de loja têm resposta na hora, com dados do cadastro e valores calculados pelo código.

## Quem usa
- **Cliente final** no WhatsApp ou no chat web: recebe opções limpas e resposta às perguntas laterais.
- **Dono da loja** no painel: preenche os campos novos do cadastro (onboarding e configurações).

## Como deve funcionar
1. **Cores.** A IA lista cada cor uma vez só, com o nome unificado ("Titânio Deserto" ou "Desert Titanium", nunca as duas). Unidades sem cor no ERP não aparecem na lista de cores. Se só existe a unidade sem cor, a IA diz que a cor é confirmada com o vendedor.
2. **Muitas cores.** Com mais de 3 cores, a IA mostra as 3 com mais unidades e diz quantas cores mais existem ("tenho mais 5 cores, quer que eu mande?"). Se o cliente pedir, a IA manda as outras.
3. **Equivalente.** O cliente pede um aparelho que a loja não tem. A IA diz que não tem e sugere até 3 aparelhos do mesmo nível, de qualquer marca, os mais novos primeiro. Ela nunca sugere aparelho de outro nível no lugar do pedido.
4. **Um passo acima.** Na recomendação por orçamento, a opção "um passo acima" é o mesmo aparelho com mais memória ou um modelo mais novo da mesma linha. Se não houver, a recomendação sai sem essa opção.
5. **Cadastro.** No painel, o dono da loja preenche:
   - **perfil:** nota fiscal (emite ou não, com observação curta), garantia do novo, garantia do seminovo e "outras informações" (texto livre);
   - **pagamento:** moedas aceitas e regra do débito.
6. **Perguntas laterais.** A IA responde com o cadastro e segue com a próxima pergunta da venda:
   - **garantia:** a do novo ou a do seminovo, conforme o aparelho da conversa (sem aparelho definido, as duas);
   - **nota fiscal:** o que a loja marcou;
   - **juros:** a parcela e o total no cartão, calculados pelo código. Se a loja não repassa a taxa, "sem juros";
   - **débito:** o valor no débito, calculado pela regra da loja;
   - **moeda:** as moedas que a loja aceita e que a cotação é a do dia, na loja;
   - **pagamento misto:** o valor da parte no Pix e as parcelas do resto no cartão;
   - **outros assuntos** (embalagem, estacionamento...): o que estiver em "outras informações". Só sem nada cadastrado a IA diz que o vendedor confirma.
7. **Falha na consulta do estoque.** A IA diz que vai confirmar e já volta, sem "erro", "sistema", "indisponível" ou outro termo técnico.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| ERP traz "Desert" e "Desert Titanium" no iPhone 16 Pro | Uma cor só na lista, com as unidades somadas |
| ERP traz uma unidade do iPhone 14 sem cor e outra Preta | A lista de cores tem só Preto |
| Só existe a unidade sem cor | A IA oferece o aparelho e diz que a cor é confirmada com o vendedor |
| Conferência ao vivo do estoque com a cor crua "Desert" | A cor gravada continua a unificada; nenhuma cor duplica |
| iPhone 16 Pro Max com 8 cores | 3 cores (as com mais unidades) e "tenho mais 5 cores"; o nome das outras 5 não aparece |
| Cliente pede "quais as outras cores?" | A IA lista as cores que faltaram |
| Cliente pede Galaxy S24, fora do estoque; a loja tem iPhone 15, A21s e A55 | Sugere o iPhone 15 (topo). Nunca o A21s (entrada). O A55 entra só se for do mesmo nível |
| Cliente pede S24 FE, fora do estoque | Sugestões do mesmo nível do S24 FE, nunca A37 se ele for de outro nível |
| Nenhum aparelho do mesmo nível no estoque | A IA diz que não tem e pergunta o orçamento |
| Orçamento de R$ 4.000, iPhone 17 no orçamento e iPhone 13 Pro Max mais caro | O 13 Pro Max nunca aparece como "um passo acima" |
| iPhone 15 128GB no orçamento e iPhone 15 256GB um pouco acima | "Um passo acima": o 15 de 256GB |
| Cliente pergunta "tem garantia o seminovo?" com garantia do seminovo "90 dias" | "O seminovo tem 90 dias de garantia" e a próxima pergunta |
| Cliente pergunta "emite nota?" com nota fiscal marcada "sim" | "Sim, emitimos nota fiscal" |
| Cliente pergunta "qual o juros em 10x?" num aparelho de R$ 4.000 | Valor da parcela em 10x e o total no cartão (código), e o valor no Pix |
| Mesma pergunta numa loja que não repassa a taxa | "Sem juros: 10x de R$ 400" |
| Cliente pergunta "tem desconto no débito?" com regra "desconto de 3%" | O valor no débito com 3% de desconto (código) |
| Mesma pergunta com regra "preço normal" | O débito sai pelo preço normal; o desconto é só no Pix |
| Cliente pergunta "aceita dólar?" com dólar e guarani marcados | "Aceitamos dólar e guarani; a cotação é a do dia, na loja" |
| Mesma pergunta sem moeda marcada | "Aceitamos só real" |
| Cliente quer "metade no Pix, metade no cartão" num aparelho de R$ 4.000, loja aceita entrada + cartão | Entrada de R$ 2.000 no Pix, sem desconto do Pix, e o resto em até Nx no cartão (código) |
| Mesma pergunta numa loja que não aceita entrada + cartão | A IA diz que a loja não divide o pagamento e oferece Pix ou cartão |
| Cliente pergunta "tem embalagem para presente?" com "Embrulhamos para presente sem custo" em outras informações | A IA responde com isso |
| Mesma pergunta sem nada sobre o assunto cadastrado | "O vendedor confirma esse detalhe" e a próxima pergunta |
| Consulta ao estoque falha | "Não consegui ver isso agora, já te confirmo", sem "erro", "sistema" ou "indisponível" |

## Casos de borda
- **Loja antiga, só com o texto de garantia de hoje** → o texto antigo vale para os dois tipos até o dono preencher os campos novos. Nada some para a loja.
- **Débito desligado** no pagamento da loja → a regra do débito não aparece no painel e a IA diz que a loja não aceita débito.
- **Pagamento misto com proporção diferente** ("R$ 1.000 no Pix e o resto no cartão") → o código usa o valor que o cliente disse como entrada.
- **Entrada maior que o preço** no pagamento misto → a IA sugere pagar tudo no Pix.
- **Cliente pede "celular" sem modelo** → não há equivalente: segue a recomendação por orçamento.
- **Aparelho sem nível conhecido** (modelo fora da tabela) → sem equivalente; a IA pergunta o orçamento.
- **"Outras informações" com preço ou promoção** → a IA não usa valores desse texto: preço e desconto vêm só do código.

## Fora do escopo
- Conversão de preço para dólar ou guarani e cotação no painel.
- Embalagem para presente como campo próprio (entra em "outras informações").
- Desconto do Pix proporcional à parte paga no Pix.
- Porcentagem da taxa de juros na resposta.
- Pagamento misto de Pix com débito, ou dividido em dois cartões.
- Os itens 1 e 2 do relatório (trava da API com muitas conversas e WhatsApp sem resposta).

## Critérios de aceite
- [ ] **Dado** o ERP com "Desert" e "Desert Titanium" no iPhone 16 Pro **quando** o cliente pergunta as cores **então** aparece uma cor só, com as unidades somadas.
- [ ] **Dado** uma unidade sem cor e uma Preta **quando** a IA lista as cores **então** só aparece Preto.
- [ ] **Dado** só a unidade sem cor **quando** o cliente pergunta as cores **então** a IA diz que a cor é confirmada com o vendedor.
- [ ] **Dado** a cor unificada gravada **quando** a conferência ao vivo traz a cor crua do ERP **então** a cor gravada não muda.
- [ ] **Dado** um modelo com 8 cores **quando** o cliente pergunta as cores **então** a IA mostra 3 e diz "mais 5", sem o nome das outras.
- [ ] **Dado** o cliente que pede as outras cores **quando** a IA responde **então** ela lista as cores restantes.
- [ ] **Dado** o Galaxy S24 fora do estoque **quando** o cliente pede **então** os equivalentes são todos de nível topo; o A21s nunca aparece.
- [ ] **Dado** os níveis corrigidos **quando** o código classifica A21s, A55, S24 e S24 FE **então** o A21s é entrada e o S24 é topo.
- [ ] **Dado** nenhum aparelho do mesmo nível **quando** o pedido está fora do estoque **então** a IA pergunta o orçamento, sem equivalente.
- [ ] **Dado** a recomendação por orçamento **quando** o próximo mais caro é de geração anterior **então** ele não aparece como "um passo acima".
- [ ] **Dado** a garantia do seminovo cadastrada **quando** o cliente pergunta a garantia de um seminovo **então** a IA responde com ela.
- [ ] **Dado** a loja antiga só com o texto de garantia **quando** o cliente pergunta **então** a IA responde com o texto antigo.
- [ ] **Dado** nota fiscal "sim" **quando** o cliente pergunta se emite nota **então** a IA confirma.
- [ ] **Dado** um aparelho de R$ 4.000 **quando** o cliente pergunta o juros em 10x **então** a IA responde com a parcela e o total calculados pelo código, ou "sem juros" se a loja não repassa a taxa.
- [ ] **Dado** a regra do débito com desconto de 3% **quando** o cliente pergunta do débito **então** o valor sai com 3% de desconto, calculado pelo código.
- [ ] **Dado** dólar e guarani marcados **quando** o cliente pergunta se aceita dólar **então** a IA diz as moedas aceitas e que a cotação é a do dia, na loja, sem converter.
- [ ] **Dado** a loja que aceita entrada + cartão **quando** o cliente pede metade no Pix e metade no cartão **então** a IA mostra a entrada no Pix sem desconto e as parcelas do resto, calculadas pelo código.
- [ ] **Dado** "outras informações" com a embalagem para presente **quando** o cliente pergunta da embalagem **então** a IA responde com esse texto.
- [ ] **Dado** a consulta ao estoque falhando **quando** a IA responde **então** o texto não tem "erro", "sistema" nem "indisponível".
- [ ] **Dado** o painel **quando** o dono abre o perfil e o pagamento **então** ele vê e salva os campos novos.
- [ ] O roteiro da Power continua passando no modo simulado.

## Questões em aberto
- Tabela de níveis dos aparelhos (quais modelos são entrada, intermediário e topo, por marca) — suposição adotada: a tech-spec traz a tabela por regras de nome, com testes para as marcas do estoque da loja demo (Apple, Samsung, Motorola, Xiaomi).
- "Mais novos primeiro" entre marcas diferentes — suposição adotada: pelo ano de lançamento do modelo, calculado pelo código a partir do nome.
- Tamanho do campo "outras informações" — suposição adotada: até 1.000 caracteres.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-05 | Rascunho inicial |
| 2026-12-05 | Aprovado pelo dono |
