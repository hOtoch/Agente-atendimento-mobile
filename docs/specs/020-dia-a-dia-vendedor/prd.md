# PRD 020 — Dia a dia do vendedor: tela Hoje, menu de quatro itens e Conversas em Quadro/Lista

- **Status:** aprovado em 2026-12-08
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** milestone `M32 — Dia a dia do vendedor` (#359–#364)

## Pedido original
> Abrir a spec

Botão escolhido depois da M31: "Abra a spec da próxima milestone de experiência (tela Hoje, menu de quatro itens, Quadro/Lista em Conversas, cartões do Kanban e resumo do passe)". É a segunda milestone de experiência da repaginação, seguindo o protótipo aprovado (https://claude.ai/artifact/7uKK3JoFuciNmUknjCB1Qo) e a reclamação do dono (2026-12-08): "Está com muito textos na tela".

## Problema
Quem abre o painel cai direto num Kanban de cinco colunas e não sabe o que precisa da atenção dele agora. O menu tem seis itens (Kanban, Conversas, Onboarding, Simulador, Desempenho, Configurações), e Kanban e Conversas mostram os mesmos clientes em telas separadas. Os cartões do Kanban são texto miúdo do mesmo peso (nome, telefone, aparelho, valor, tempo), sem indicar o que está esperando há muito tempo. O resumo do passe (o que a IA prepara para o vendedor) é uma lista longa de rótulos e valores, quando o vendedor quer saber três coisas: o que o cliente quer, o que dá na troca e como paga.

## Objetivo
O vendedor abre o painel e vê em segundos quantos clientes a IA está atendendo, quem está esperando por ele e quanto vendeu hoje; navega por um menu curto; vê os clientes num quadro ou numa lista na mesma tela; e entende o passe da IA em três linhas.

## Quem usa
Vendedores e dono da loja no dia a dia (computador e celular). O admin da plataforma vê as mesmas telas quando escolhe uma loja.

## Como deve funcionar
1. **Entrada:** depois do login, a loja liberada (ou aguardando liberação) abre em **Hoje**. A loja que ainda não enviou o onboarding continua abrindo no onboarding.
2. **Hoje:** no topo, quatro números grandes: **Conversas abertas**, **Com a IA agora**, **Aguardando você** (em destaque) e **Vendas fechadas hoje** (com a soma em R$). Abaixo, **Precisa de você**: os clientes que a IA passou para a equipe e ninguém assumiu, do que espera há mais tempo para o mais recente, com nome, aparelho, há quanto tempo espera, valor e o botão **Assumir** (que abre a conversa). Ao lado, **Quem está atendendo** (IA × equipe, separados pela linha do eixo) e o funil (quantos clientes em cada etapa). Tudo se atualiza em tempo real, como o Kanban hoje.
3. **Menu:** quatro itens: **Hoje**, **Conversas**, **Desempenho**, **Ajustes**. Enquanto a loja não enviou o onboarding, aparece também **Minha loja** (o onboarding) no topo do menu. O admin continua vendo **Lojas** e **Qualidade da IA** antes desses.
4. **Ajustes:** a página de Configurações passa a se chamar **Ajustes** e ganha, no topo, dois atalhos: **Minha loja** (abre o onboarding, para rever as regras) e **Testar a IA** (abre o Simulador). O resto da página (Como sua IA atende, follow-up, ERP) continua igual.
5. **Conversas:** uma tela só, com a escolha **Quadro | Lista** no topo e o botão **Testar a IA**. Quadro = o Kanban; Lista = a caixa de entrada de hoje. A escolha fica no endereço (`?visao=quadro` ou `?visao=lista`) e o padrão é Quadro. Clicar num cartão do Quadro abre a conversa na Lista. O endereço antigo `/kanban` leva ao Quadro.
6. **Cartões do Quadro:** nome em destaque e valor em destaque; o aparelho como etiqueta; o canal (WhatsApp, chat web, Instagram) como ícone; quem atende (IA ou vendedor) como hoje; e o tempo na etapa com um ponto de urgência. Cada coluna mostra quantos clientes tem e a soma dos valores. Uma linha do eixo (o gradiente da marca) separa as três colunas da IA (Novo contato, Interesse identificado, Interesse qualificado) das duas da equipe (Com o vendedor, Venda fechada).
7. **Resumo do passe** (na ficha da conversa, quando a IA chamou um vendedor): três linhas, **Quer**, **Troca** e **Paga**, e o **Próximo passo** em destaque. O restante (motivo, observações, últimas mensagens, valores detalhados) fica num **Ver detalhes** que abre e fecha.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Conversas abertas | Clientes que não estão em Venda fechada |
| Com a IA agora | Clientes atendidos pela IA (dono "IA"), fora de Venda fechada |
| Aguardando você | Clientes que a IA passou para a equipe e ninguém assumiu (dono "aguardando vendedor") |
| Vendas fechadas hoje | Clientes em Venda fechada desde hoje (dia de Brasília), com a soma dos valores estimados; cliente sem valor conta na quantidade e não na soma |
| Ordem de "Precisa de você" | Quem espera há mais tempo primeiro (etapa mais antiga) |
| Ponto de urgência | **Alta** (amarelo) para cliente aguardando vendedor há 5 minutos ou mais; **ok** (verde) para Venda fechada; **normal** (neutro) nos demais. Sempre com texto ("há 18 min"), nunca só cor |
| Soma da coluna | Soma dos valores estimados da coluna, em R$; coluna sem valor nenhum mostra só a quantidade |
| Ícone do canal | WhatsApp, chat web (simulador) e Instagram com ícones distintos e nome acessível |
| Resumo do passe "Quer" | Aparelho desejado e cor, quando houver ("iPhone 15 128 GB preto") |
| Resumo do passe "Troca" | Aparelho de troca e valor ("iPhone 12 64 GB · R$ 1.400,00"); "Sem troca" quando não há |
| Resumo do passe "Paga" | Forma de pagamento e valor da proposta ("Pix · R$ 3.099,00"; "12x de R$ 280,00") |
| Próximo passo | O próximo passo que o resumo já traz; sem ele, o motivo do passe |

## Casos de borda
- Tempo real indisponível → Hoje e o Quadro mostram o aviso de hoje ("Tempo real indisponível, reconectando…") e recarregam ao voltar.
- Nenhum cliente esperando → "Precisa de você" mostra "Ninguém esperando por você agora" (uma frase).
- Loja sem nenhum cliente → os números aparecem zerados e o funil vazio, sem erro.
- Admin vendo a loja → Hoje mostra os números; o botão Assumir não aparece (só leitura, como em Conversas hoje).
- Celular (390 px) → os quatro números em duas colunas, "Precisa de você" acima de "Quem está atendendo", o Quadro rola dentro do próprio bloco e a página não rola para o lado.
- Endereços antigos (`/kanban`, favoritos, links de aviso) → continuam funcionando, levando à tela nova certa.

## Fora do escopo
- Menos texto em Desempenho, Lojas, Qualidade da IA e na parte de follow-up/ERP de Ajustes.
- Barra de navegação inferior no celular.
- Mudar regras de etapa, de quem pode mover cartões, do assumir/devolver ou do retorno da IA.
- Métricas novas no servidor: Hoje usa a mesma lista de clientes e os mesmos eventos em tempo real que o Kanban já usa.
- Animações do símbolo e o pattern da marca.

## Critérios de aceite
- [ ] **Dado** uma loja liberada **quando** entro **então** abro em Hoje; **dado** uma loja que não enviou o onboarding **então** abro no onboarding.
- [ ] **Dado** 6 clientes (2 com a IA, 1 aguardando vendedor há 18 min, 1 com vendedor, 2 em Venda fechada, um de hoje com R$ 5.180 e um de ontem) **quando** abro Hoje **então** vejo Conversas abertas 4, Com a IA agora 2, Aguardando você 1 e Vendas fechadas hoje 1 com R$ 5.180,00.
- [ ] **Dado** dois clientes aguardando (há 18 e há 4 min) **então** "Precisa de você" lista o de 18 min primeiro, com ponto de urgência alta nos dois, e Assumir abre a conversa dele.
- [ ] **Dado** um cliente que passa a aguardar vendedor (evento em tempo real) **então** ele aparece em "Precisa de você" sem recarregar.
- [ ] **Dado** o menu de uma loja liberada **então** vejo Hoje, Conversas, Desempenho e Ajustes; **dado** uma loja aguardando onboarding **então** vejo também Minha loja; **dado** o admin com loja escolhida **então** vejo Lojas e Qualidade da IA antes desses.
- [ ] **Dado** Ajustes **então** vejo os atalhos Minha loja e Testar a IA no topo e o resto da página como antes.
- [ ] **Dado** Conversas **quando** escolho Lista **então** o endereço vira `?visao=lista` e vejo a caixa de entrada; Quadro mostra o Kanban; abrir `/kanban` leva ao Quadro.
- [ ] **Dado** um cartão no Quadro **quando** clico no nome **então** abro a conversa dele na Lista.
- [ ] **Dado** o Quadro **então** cada coluna mostra a quantidade e a soma em R$, os cartões mostram canal, aparelho, valor, tempo e urgência, e a linha do eixo separa as colunas da IA das da equipe.
- [ ] **Dado** um passe com aparelho, troca e pagamento **então** o resumo mostra Quer, Troca e Paga em três linhas e o Próximo passo em destaque; o resto só aparece em Ver detalhes.
- [ ] **Dado** Hoje, Conversas e o resumo do passe **então** nenhum cartão tem mais de uma frase de apoio visível.
- [ ] **Dado** o celular (390 px) **então** Hoje e Conversas não rolam para o lado.
- [ ] **Dado** os fluxos de hoje (mover cartão, assumir, responder, devolver, resetar) **então** continuam funcionando.

## Questões em aberto
- Limite de urgência — suposição adotada: 5 minutos aguardando vendedor (o prazo padrão para a IA voltar a atender), fixo no painel por enquanto.
- Visão padrão de Conversas — suposição adotada: Quadro, como no protótipo.
- "Minha loja" no menu depois do envio do onboarding — suposição adotada: some do menu e fica como atalho em Ajustes.
- "Conversas abertas" sem considerar inatividade — suposição adotada: todo cliente fora de Venda fechada (o cartão não traz a última atividade; filtrar por inatividade fica para depois).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
