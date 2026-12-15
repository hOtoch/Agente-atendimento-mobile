# PRD 042 — Cadastro do ERP do jeito de cada loja (regras, pendentes e sugestão por IA)

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md) (servidor e comando; as telas e a API delas vêm na spec seguinte das telas do cadastro do ERP, com este mesmo PRD)
- **Jira:** [EQ-296](https://otochpower.atlassian.net/browse/EQ-296) (subtarefas EQ-297, EQ-299 a EQ-305)

## Pedido original
> A gente tem um problema em relação a essa sincronização, pois o Higor (dono da Laviola) já tem um padrão de cadastro no
> Mercado Phone dele, principalmente a questão do tipo de cada produto, que ele diferencia entre iOS/Android e isso serve
> para questões fiscais. A ideia aqui vai ser adaptar nosso código para seguir o padrão de cadastro do Higor; caso algum
> item esteja fora desse padrão ou haja dúvidas em relação à transformação do produto vindo do ERP para o nosso sistema,
> deixar os itens pendentes. Podemos utilizar um modelo de IA para fazer essa adaptação dos itens.

## Problema
A sincronização com o Mercado Phone só entende o cadastro da loja demo: tipo de produto "Celular", estado e capacidade em
texto, disponibilidade "Disponível para venda" e marca no campo próprio. Cada loja cadastra do seu jeito, e o cadastro
serve a outras coisas (fiscal), então não dá para pedir que o cliente mude.

Caso real (Laviola Phones, diagnóstico de 2026-12-15): desde a conexão, em 11/12, toda sincronização lê 1013 itens e
**descarta todos** como "não é celular". O estoque da loja na IA está vazio e ninguém percebeu por três dias. O cadastro dela:

| O que lemos hoje | Como está na Laviola |
|---|---|
| Tipo "Celular" | Tipos `ANDROID` (43 itens) e `IOS` (29); os outros são capinhas, peças, carregadores etc. |
| Estado em texto (NOVO/SEMINOVO) | Só o código do estado; o texto está na descrição ("Estado: SEMINOVO") |
| Capacidade em texto ("128GB") | Só o código, ou nada; a capacidade está na descrição ("64GB ROM", "4GB RAM 128GB") |
| "Disponível para venda" | A maioria vem "DISPONÍVEL." |
| Marca no campo próprio | Os Androids vêm sem marca; o nome traz a marca ("MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI …") |

## Objetivo
Cada loja continua cadastrando do seu jeito no ERP e os aparelhos dela chegam certos à IA de atendimento. O que o código
não consegue traduzir com segurança fica **pendente**, com uma sugestão da IA, até alguém confirmar. Confirmado uma vez,
vale para os próximos. E se a sincronização parar de trazer aparelhos, alguém fica sabendo no mesmo dia.

## Quem usa
- **Dono da loja**: configura as regras do cadastro dele, confirma ou corrige os pendentes e corrige aparelhos importados.
- **Admin geral (nossa equipe)**: faz o mesmo por qualquer loja (implantação de cliente novo) e vê na tela Lojas quais
  lojas estão com problema na sincronização.
- **Cliente final**: não vê nada novo; passa a receber ofertas dos aparelhos reais da loja.

## Como deve funcionar
1. **Regras do cadastro da loja** (Ajustes > ERP, dono ou admin). A tela mostra o que veio do ERP da loja, com contagem e
   exemplos, e a pessoa marca:
   - quais **tipos de produto são celular** (ex.: `ANDROID` e `IOS`). "Celular" já vem marcado, como hoje;
   - quais **textos de disponibilidade querem dizer "à venda"** (ex.: "DISPONÍVEL." e "Disponível para venda").
     "Disponível para venda" já vem marcado.
2. **Tradução automática** a cada sincronização: para os itens dos tipos de celular, o código preenche modelo, marca,
   capacidade, estado e cor com o que o ERP mandar. Quando o campo próprio faltar, usa o código do ERP já aprendido e,
   por último, a descrição do produto, mas só quando não houver dúvida (ex.: "Estado: SEMINOVO"; "4GB RAM 128GB" → 128GB,
   porque a RAM vem marcada).
3. **O que não fecha vira pendente**, com o motivo: tipo ainda não classificado que parece celular (tem IMEI ou nome de
   aparelho); texto de disponibilidade ainda não classificado; modelo, marca, capacidade ou estado sem certeza. Pendente
   **não vai para a IA de atendimento**. Capinhas, peças e outros acessórios continuam descartados em silêncio, como hoje.
4. **Sugestão da IA nos pendentes**: um modelo barato propõe o modelo limpo, a marca, a capacidade, o estado e a cor de
   cada pendente. O código confere a sugestão (capacidade numa lista conhecida, estado novo/seminovo, marca existente) e
   joga fora o que não passar. A IA **nunca** mexe em preço, quantidade nem disponibilidade, que vêm sempre do ERP. Ela roda
   uma vez por item e só de novo se o cadastro do item mudar no ERP, com teto diário por loja.
5. **Fila de pendentes** (dono ou admin): cada pendente mostra o que veio do ERP, o motivo e a sugestão. A pessoa
   **confirma**, **corrige** ou marca **"não é celular"**. Ao confirmar, o aparelho entra no estoque da IA na hora, e a
   decisão **vira regra da loja**: confirmar um "Moto G6 Plus" vale para os próximos Moto G6 Plus que chegarem, com IMEI,
   cor e capacidade diferentes; marcar um tipo ou um texto de disponibilidade vale para todos os itens com ele.
6. **Correção de aparelho importado**: no estoque vindo do ERP, dono ou admin pode corrigir modelo, marca, capacidade, cor e
   estado (preço e quantidade não). A correção vira regra e sobrevive às próximas sincronizações.
7. **Alertas** no painel da loja (ERP em Ajustes e topo do painel) e na tela Lojas do admin, quando:
   - a sincronização importa **zero** aparelhos;
   - importa **menos da metade** da última sincronização boa;
   - há pendentes esperando há **mais de 1 dia**.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Laviola, tipo `IOS` marcado como celular, "DISPONÍVEL." marcado como à venda; item "IPHONE 13 - WHITE - 128GB - Estado: NOVO" com marca Apple e preço R$ 3.850 | Entra no estoque: iPhone 13, Apple, 128GB, branco, novo, R$ 3.850 no Pix |
| Laviola, tipo `ANDROID` marcado; "MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI 351…" sem marca no ERP | Pendente "modelo sem certeza", com sugestão: Moto G6 Plus, Motorola, 64GB, seminovo. Ao confirmar, entra na hora |
| Depois da confirmação acima, chega outro "MOTOROLA G6 PLUS 128GB SEMINOVO - IMEI 359…" | Entra sozinho (regra da loja), com 128GB e o preço do ERP |
| Laviola ainda sem regras; itens do tipo `ANDROID` com IMEI | Pendentes "tipo não classificado"; a tela pergunta: "ANDROID: 43 itens, ex. Moto G6 Plus. É celular?" |
| Item de celular com disponibilidade "RESERVADO", texto nunca visto | Pendente "disponibilidade não classificada"; marcar "não é à venda" vale para todos com esse texto e eles saem da fila |
| Item "4330639 - BATERIA IPHONE 11 PRO", tipo `SUBSTITUÍÇÃO`, marcado como peça | Descartado em silêncio (não é celular), como hoje |
| Descrição "LG K61 128GB 4GB RAM": capacidade | 128GB; o 4GB é RAM |
| Descrição com dois armazenamentos sem RAM marcada ("64GB 128GB") | Pendente "capacidade sem certeza"; o código não escolhe |
| IA sugere capacidade "100GB" ou estado "recondicionado" | A sugestão é descartada; o item fica pendente sem esse campo para a pessoa preencher |
| Preço R$ 0,01 ou zero num celular | Descartado como "sem preço", como hoje; a IA não inventa preço |
| Loja demo (unidade 4), sem nenhuma regra nova | Os 384 aparelhos de hoje continuam entrando iguais (mesmo SKU, modelo, capacidade, estado e preço). Os que hoje são descartados por falta de marca, capacidade ou estado entram se a descrição resolver sem dúvida, ou vão para a fila |
| Sincronização importa 0 aparelhos | Mantém o estoque anterior (como hoje) e mostra o alerta no painel da loja e na tela Lojas |
| Última sincronização boa importou 300; a de agora importou 120 | Aplica o estoque novo e alerta "caiu mais da metade" |
| Pendente criado ontem às 10h e ainda sem decisão hoje às 11h | Alerta "pendentes esperando há mais de 1 dia" |
| Teto diário da IA atingido na loja | Os pendentes seguintes ficam sem sugestão até o dia seguinte; dá para confirmar e corrigir à mão normalmente |

## Casos de borda
- **ERP fora ou chave recusada** → como hoje: mantém o estoque, fila e regras intactas.
- **IA fora ou com erro** → o pendente fica sem sugestão e tenta de novo na próxima sincronização; a sincronização não falha por isso.
- **Item pendente sumiu do ERP** (vendido ou excluído) → sai da fila na próxima sincronização.
- **Item confirmado mudou no ERP** (ex.: trocaram o estado) → o código traduz de novo. Se a regra da loja ainda servir,
  continua no estoque; se o item ficar com dúvida, volta para a fila.
- **Regra contraditória** (alguém corrige o modelo de um item que já caía numa regra) → vale a decisão mais recente, e ela
  passa a valer para os próximos.
- **Item "não é celular"** → sai da fila e não volta, mesmo nas próximas sincronizações, até alguém desfazer na tela.
- **Duas pessoas confirmando o mesmo pendente** → a primeira vale; a segunda vê que já foi resolvido.
- **Loja com filtro de loja (duas lojas na mesma unidade)** → regras e fila são de cada loja; itens de outra loja nem entram na fila.

## Fora do escopo
- Escrever ou corrigir o cadastro no Mercado Phone: só adaptamos a leitura.
- Uma loja nossa lendo várias unidades do ERP (lojas com vários pontos).
- Aviso por WhatsApp ou e-mail: alerta só no painel e na tela Lojas.
- Editar preço e quantidade de aparelho vindo do ERP.
- Outros ERPs além do Mercado Phone (o desenho não deve impedir, mas não entra agora).

## Critérios de aceite
- [ ] **Dado** a Laviola com `ANDROID` e `IOS` marcados como celular e "DISPONÍVEL." como à venda **quando** a sincronização roda
      **então** os iPhones com estado e capacidade na descrição entram no estoque, e os Androids sem certeza aparecem na fila com sugestão.
- [ ] **Dado** um pendente com sugestão **quando** o dono confirma **então** o aparelho entra no estoque da IA na hora, e
      um item novo do mesmo modelo (outro IMEI, cor e capacidade) entra sozinho na próxima sincronização.
- [ ] **Dado** um tipo de produto nunca classificado com itens que parecem celular **quando** sincroniza **então** os itens ficam
      pendentes e a tela pergunta se o tipo é celular, com contagem e exemplos; marcar resolve todos.
- [ ] **Dado** um texto de disponibilidade nunca classificado **quando** sincroniza **então** os aparelhos com ele ficam
      pendentes; marcar "à venda" ou "não é à venda" vale para todos.
- [ ] **Dado** um pendente **quando** a IA sugere **então** preço, quantidade e disponibilidade não mudam, e capacidade ou
      estado fora da lista são descartados pelo código.
- [ ] **Dado** o teto diário da IA atingido **quando** surgem novos pendentes **então** eles ficam sem sugestão até o dia
      seguinte e podem ser confirmados à mão.
- [ ] **Dado** um aparelho importado com modelo errado **quando** o dono corrige o modelo **então** a correção aparece na IA
      e continua depois das próximas sincronizações; preço e quantidade não são editáveis.
- [ ] **Dado** a loja demo sem regras novas **quando** sincroniza **então** todo aparelho que entrava antes continua entrando
      igual; só os que antes eram descartados por falta de marca, capacidade ou estado podem mudar (entrar ou ir para a fila).
- [ ] **Dado** uma sincronização que importa zero, ou menos da metade da última boa, ou pendentes com mais de 1 dia **quando**
      o dono abre o painel **então** vê o alerta, e o admin vê o selo da loja na tela Lojas.
- [ ] **Dado** um item marcado "não é celular" **quando** as próximas sincronizações rodam **então** ele não volta à fila.
- [ ] **Dado** o caso real da Laviola (itens de 2026-12-15, anonimizados, sem IMEI) **quando** os testes rodam **então** um
      teste de regressão reproduz o descarte total de antes e passa com as regras da loja (CLAUDE.md §1.8).

## Questões em aberto
- O que "DISPONÍVEL." quer dizer para o Higor? — suposição: é "à venda". Quem decide é a loja, marcando na tela; o
  código não assume.
- Tipos como "LAVIOLA PROTECT" ou "DRONE" podem ter celular? — suposição: não. Se tiverem IMEI ou nome de aparelho,
  aparecem na pergunta do tipo e a loja decide.
- `valorVenda` é o preço à vista no Pix também na Laviola? — suposição: sim, como já decidido para a demo (context.md §10, 2026-11-22).
- Teto diário da IA — suposição: 200 itens por loja por dia, com modelo barato (custo estimado na tech-spec).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Aprovado. Na tech-spec o trabalho foi dividido (limite de 3 ondas): a 042 entrega o servidor e um comando na VPS para regras e pendentes; a spec das telas entrega a API das telas, as telas (regras, fila, correção) e os alertas no painel e na tela Lojas, com este PRD. O critério da loja demo foi reescrito: o que hoje é descartado por falta de dado pode entrar ou ir para a fila, porque esses itens são justamente os que a fila resolve |
