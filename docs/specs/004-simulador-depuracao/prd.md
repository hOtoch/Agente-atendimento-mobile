# PRD 004 — Simulador com barra de depuração e fim do chat público

- **Status:** aprovado em 2026-12-02 · implementado em 2026-12-03 (M17)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M17 — Simulador com barra de depuração (#159–#163)

## Pedido original
> Pode remover essa opçao, aumente a tela do simulador adicionando aquelas informacoes das variaveis, trace, etc. em uma barra lateral. Alem de uma opçao de compartilhar a conversa atraves de um link.

Na entrevista, o usuário tirou o compartilhamento da conversa por link ("Esquece essa feature de compartilhar a conversa, vamos apenas criar a barra lateral") e pediu para desligar o chat público `/chat/<loja>`.

## Problema
- O Simulador mostra só o chat. Para saber o que a IA fez num turno é preciso sair dele e abrir a conversa em **Conversas** → **Ver rastro**. A ficha e o custo também ficam em outra tela.
- O chat ocupa uma coluna estreita e sobra espaço vazio ao lado, onde hoje fica só o "Link para o avaliador".
- Esse link é o chat público da loja (`/chat/<loja>`, sem login). Desde o M16, numa loja ainda não liberada, a IA não responde a quem abre o link: o avaliador escreve e fica sem resposta. Depois da liberação, o link deixa qualquer pessoa usar a IA paga da loja sem login.

## Objetivo
O dono da loja (e a nossa equipe) testa a IA no Simulador e vê, na mesma tela e a cada resposta, o que a IA fez: o rastro do turno, a ficha do lead, o custo e o estado completo. O chat público sem login deixa de existir: a IA atende só pelo WhatsApp e pelo Simulador do painel.

## Quem usa
- **Dono da loja**: testa a IA antes e depois da liberação e entende por que ela respondeu daquele jeito.
- **Equipe EquAItor**: depura o comportamento da IA numa conversa de teste, sem caçar o lead em Conversas.
- **Cliente final**: não usa o Simulador. Perde o chat público, que deixa de existir.

## Como deve funcionar
1. **Simulador** (`/simulador`) ocupa a largura da tela em duas colunas. À esquerda fica o chat, mais alto e mais largo que hoje. À direita fica a **barra de depuração**.
2. A barra tem um **resumo no topo**: custo total da conversa em US$, tokens de entrada e saída, número de rodadas e a etapa do Kanban do lead.
3. Abaixo do resumo, três abas:
   - **Rastro**: uma rodada por cartão, a mais recente em cima, com o mesmo conteúdo de "Ver rastro" em Conversas (entradas, mudanças no estado, ferramentas com entrada e saída, chamadas à IA com tokens, cache, tempo e custo, texto final, eventos e erros). A rodada mais recente vem aberta e as outras recolhidas.
   - **Ficha**: os mesmos dados da ficha em Conversas (etapa, aparelho, usado/troca, pagamento, pendências, proposta, resumo do handoff), só para leitura: sem "Recomeçar do zero", sem mudar etapa.
   - **Estado (JSON)**: o estado completo do atendimento em JSON formatado, com botão **Copiar**.
4. A barra **atualiza sozinha** quando chega uma resposta da IA (ou do vendedor) no chat. Há também um botão **Atualizar**.
5. **Nova conversa** limpa o chat e a barra. A barra volta ao estado vazio até a primeira mensagem.
6. No celular e no tablet, a barra vira um botão **Depuração** no topo do Simulador, que abre a barra numa gaveta lateral.
7. O cartão "Link para o avaliador" sai do Simulador.
8. O **chat público deixa de existir**. Quem abre `/chat/<loja>` vê a página de "não encontrado". A API não abre mais conversa de chat sem login: toda conversa de chat web nasce no Simulador, com o dono logado.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Dono manda "tem iPhone 13?" no Simulador e a IA responde | Em poucos segundos a barra mostra a Rodada 1 com a ferramenta de estoque, as chamadas à IA e o custo; o resumo mostra o total da conversa |
| Conversa com 3 rodadas de US$ 0,004, 0,006 e 0,005 | Resumo: "US$ 0,015 · 3 rodadas" |
| Uma rodada usou um modelo sem preço cadastrado | O custo da rodada aparece como "sem preço"; o total soma só as rodadas com preço e avisa "custo parcial" |
| Loja não liberada, dono testa no Simulador | A IA responde (como no M16) e a barra mostra o rastro normalmente |
| A IA está em pausa porque um vendedor assumiu o lead | A barra mostra a etapa e a ficha; o rastro não ganha rodada nova, porque a IA não respondeu |
| Alguém abre `/chat/<loja>` | Página de "não encontrado" |
| Alguém chama a API de chat web sem login, com uma conversa que não foi aberta pelo Simulador | Recusado; nada entra na fila da IA |

## Casos de borda
- A rota do rastro ou da ficha falha → a barra mostra "Não foi possível carregar" com **Tentar de novo**; o chat continua funcionando.
- A primeira mensagem ainda não virou lead (a IA ainda está processando) → a barra mostra "Aguardando a primeira resposta" até o lead existir.
- O rastro expirou (mais de `RASTRO_DIAS` dias) → a aba Rastro mostra "Sem rodadas registradas" e as outras abas continuam.
- O lead da conversa do Simulador foi apagado em Conversas ("Recomeçar do zero") → a barra volta ao estado vazio; a próxima mensagem cria um lead novo.
- A conversa do Simulador expirou no servidor (30 dias) → o chat pede **Nova conversa**, como hoje.
- Conversas de chat público antigas que já estão no banco → continuam em Kanban e Conversas como estão. Só não chegam mensagens novas por esse canal.

## Fora do escopo
- Compartilhar a conversa do Simulador por link (retirado pelo usuário na entrevista).
- Editar o estado ou a ficha pela barra, ou reenviar uma rodada.
- Mostrar o prompt completo enviado à IA. O rastro de hoje não guarda o prompt, e esta task não muda o que o rastro grava.
- Barra de depuração na tela Conversas (lá continua o "Ver rastro" de hoje).
- Apagar conversas antigas do chat público.

## Critérios de aceite
- [ ] **Dado** o Simulador aberto num computador **quando** a tela carrega **então** o chat fica à esquerda, maior que hoje, e a barra de depuração à direita, sem o "Link para o avaliador".
- [ ] **Dado** uma conversa nova no Simulador **quando** a IA responde à primeira mensagem **então** a barra mostra a Rodada 1 no Rastro, a ficha na aba Ficha, o JSON na aba Estado e o custo no resumo, sem recarregar a página.
- [ ] **Dado** uma conversa com várias rodadas **quando** a barra carrega **então** a mais recente aparece em cima e aberta, e o resumo soma o custo e os tokens de todas.
- [ ] **Dado** uma rodada com modelo sem preço **quando** o resumo é calculado **então** ele soma só o que tem preço e mostra "custo parcial".
- [ ] **Dado** a aba Estado **quando** o dono clica em Copiar **então** o JSON vai para a área de transferência.
- [ ] **Dado** o Simulador com conversa e barra preenchidas **quando** o dono clica em Nova conversa **então** o chat e a barra ficam vazios.
- [ ] **Dado** a rota do rastro fora do ar **quando** a barra tenta carregar **então** aparece "Não foi possível carregar" com Tentar de novo, e o chat continua mandando mensagens.
- [ ] **Dado** uma tela de celular (390 px) **quando** o dono toca em Depuração **então** a barra abre numa gaveta com as mesmas abas.
- [ ] **Dado** qualquer pessoa **quando** abre `/chat/<loja>` **então** vê a página de não encontrado.
- [ ] **Dado** uma chamada sem login à API de chat web **quando** tenta abrir conversa ou mandar mensagem numa conversa que não foi aberta pelo Simulador **então** é recusada e nada vai para a fila da IA.

## Questões em aberto
- O que entra em "variáveis": suposição adotada: o estado completo do atendimento que o servidor já guarda (ficha, desconto, proposta, handoff, marcos), em JSON. O prompt enviado à IA não entra (fora do escopo).
- Ordem de entrega: suposição adotada: branch própria a partir da branch do PR #156 (decisão do usuário), com PR separado que entra depois do #156.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-02 | Rascunho inicial |
