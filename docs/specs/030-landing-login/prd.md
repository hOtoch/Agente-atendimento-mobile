# PRD 030 — Landing page da EquAItor e novo login em duas colunas

- **Status:** aprovado em 2026-12-12
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** épico [SCRUM-161](https://otochpower.atlassian.net/browse/SCRUM-161) `M40 — Landing page e novo login` (SCRUM-162 a SCRUM-165)

## Pedido original
> Dado o contexto da identidade visual que enviei, quero que gere uma previa de uma landing page que levará para a pagina de login. Alem disso, quero deixar a tela de login mais bonita, com o formulario de login do lado direito e o lado esquerdo uma imagem ou algum elemento que identifique a equaitor. Quero apenas uma previa primeiro, nao precisa implementar agora.

A prévia foi publicada num canvas de design (landing e duas opções de login). O dono escolheu a **opção A (o eixo)**. Respostas da entrevista (2026-12-12): no endereço principal, **visitante vê a landing e quem já entrou vai direto ao painel**; **sem contato por enquanto**; a linha "Esqueceu a senha?" **não entra**; os textos ficam **como na prévia**.

## Problema
Quem abre o endereço da EquAItor sem estar logado cai direto num formulário de e-mail e senha. Não há nada que diga o que é o produto, e a tela de login mostra a marca só num logo pequeno acima do formulário. Para quem recebe o link pela primeira vez, a primeira impressão é a de uma tela de sistema, não a de um produto.

## Objetivo
O endereço principal apresenta a EquAItor em uma página curta, de bater o olho, e leva ao login. O login passa a mostrar a marca com destaque: o símbolo do eixo à esquerda e o formulário à direita.

## Quem usa
- **Visitante** (dono de loja que ainda não conhece a EquAItor, ou alguém que recebeu o link): vê a landing.
- **Dono da loja, vendedor e admin** (quem já tem login): entram pelo novo login. Com a sessão aberta, continuam indo direto ao painel.

## Como deve funcionar
1. **Endereço principal sem sessão:** abre a landing, sempre no fundo escuro da marca (Deep Space), qualquer que seja o tema escolhido no painel.
2. **Endereço principal com sessão aberta:** vai direto ao painel, como hoje (admin para Lojas, loja que ainda não enviou o onboarding para Minha loja, os demais para Hoje). A landing não aparece nem por um instante.
3. **Topo da landing:** o logo à esquerda; à direita, "Como funciona" e "O painel" (rolam até a seção) e o botão **Entrar**, que leva ao login.
4. **Abertura:** a linha pequena "Atendimento no WhatsApp", o título **"A IA atende. Seu vendedor fecha."**, a frase "Do primeiro oi no WhatsApp até a venda pronta para fechar." e dois botões: **Entrar no painel** (login) e **Ver como funciona** (rola até a seção). Ao lado, uma conversa de exemplo: o cliente pergunta por um aparelho, a IA responde com o preço e oferece a troca, e a conversa termina em "Passamos este cliente para você".
5. **Como funciona:** três passos sobre a linha do eixo. Os dois primeiros levam a marca da IA e o terceiro, "Seu time":
   - **Atende na hora** — "Responde no WhatsApp assim que o cliente chama."
   - **Entende e calcula** — "Descobre o que o cliente quer e já passa o valor."
   - **Fecha a venda** — "O vendedor recebe a conversa pronta para fechar."
6. **Tudo num painel só:** seis cartões, cada um com ícone, título e uma frase:
   - **Conversas** — "Todas as conversas da loja num lugar só."
   - **Funil de vendas** — "Cada cliente na etapa certa, do contato à venda."
   - **Preço certo** — "Preço, troca e parcelas saem das suas tabelas."
   - **Follow-up** — "A IA retoma o cliente que parou de responder."
   - **Desempenho** — "Veja quanto a IA atendeu e quanto virou venda."
   - **Do seu jeito** — "A IA fala com o tom e as regras da sua loja."
7. **Fecho:** o símbolo, a assinatura **"Inteligência no seu eixo."**, o botão **Entrar no painel** e, ao fundo, o arco do horizonte. Rodapé com o logo e "© 2026 EquAItor".
8. **Login (opção A):** tela em duas colunas, sempre em Deep Space.
   - **Esquerda:** o logo no alto (leva de volta à landing); no centro, o símbolo grande com as órbitas e a linha do eixo cruzando o painel de ponta a ponta; embaixo, "Inteligência no seu eixo." e "A IA atende. Seu vendedor fecha."
   - **Direita:** o formulário de hoje, sem mudança de comportamento: título "Entrar", "Acesse o painel de atendimento da loja.", e-mail, senha (com o botão de mostrar), a verificação de humano quando ligada, as mensagens de erro e o botão Entrar.
9. **Celular:** a landing empilha as seções. No login, a coluna da esquerda some e ficam o logo (que leva à landing) e o formulário, cabendo na tela sem rolar.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Visitante sem sessão abre o endereço principal | Vê a landing |
| Dono de loja com a sessão aberta abre o endereço principal | Vai para Hoje, sem ver a landing |
| Admin com a sessão aberta abre o endereço principal | Vai para Lojas |
| Loja que ainda não enviou o onboarding, com a sessão aberta | Vai para Minha loja (o onboarding) |
| Sessão vencida (o navegador ainda guarda o acesso antigo) abre o endereço principal | Cai no login, como hoje acontece em qualquer tela; depois de entrar, vai para o painel |
| Clique em "Entrar" ou "Entrar no painel" na landing | Abre o login |
| Clique em "Como funciona", "O painel" ou "Ver como funciona" | A página rola até a seção |
| Clique no logo do login | Volta para a landing |
| Login com e-mail e senha certos | Entra no painel, como hoje (inclusive voltando para a tela que a pessoa tentou abrir) |
| Senha errada, muitas tentativas, verificação de humano recusada | As mesmas mensagens de hoje |
| Conversa de exemplo da landing | Mostra o preço do aparelho e o valor final com a troca ("Com o seu iPhone 12 na troca, fica R$ 2.899,00 no Pix."); **não** mostra quanto vale o usado, igual ao padrão das lojas |
| Painel no tema claro | Landing e login continuam escuros |
| Texto de apoio da landing | No máximo 60 caracteres e uma frase, como no resto do painel; a conversa de exemplo fica fora da regra, por ser um exemplo de conversa |

Conversa de exemplo (valores ilustrativos, sem nome de loja nem de cliente):
1. Cliente: "Oi, tem iPhone 15 de 128?"
2. IA: "Tem sim. No Pix sai por R$ 4.299,00. Quer dar seu usado na troca?"
3. Cliente: "Tenho um iPhone 12, com a tela boa."
4. IA: "Com o seu iPhone 12 na troca, fica R$ 2.899,00 no Pix."
5. Cartão final: "Passamos este cliente para você" / "Venda pronta para o vendedor fechar".

## Casos de borda
- Sair do painel ("Sair") → continua indo para o login, como hoje.
- Quem já está com a sessão aberta e abre o login direto → vê o formulário, como hoje.
- Celular (390 px) → nenhuma tela rola para o lado; o login cabe sem rolar para baixo.
- Tela larga (1440 px ou mais) → o conteúdo da landing fica centralizado, sem esticar; no login, o formulário mantém a largura e a coluna da marca ocupa o resto.
- Leitor de tela → o símbolo grande, as órbitas, a linha do eixo e o arco são decoração e ficam fora da leitura; a conversa de exemplo é lida como texto; cada tela tem um único título principal.
- Navegador sem JavaScript ou buscador → a landing aparece inteira (é uma página de conteúdo).
- Link antigo que aponta para o login com o destino de volta (`?volta=`) → continua funcionando.

## Fora do escopo
- Contato para quem ainda não é cliente (WhatsApp, e-mail ou formulário): entra depois, numa tarefa pequena.
- "Esqueci a senha" e a linha "Esqueceu a senha? Fale com a EquAItor.".
- Cadastro público, preços, planos, depoimentos, perguntas frequentes.
- Outras páginas públicas (termos, privacidade).
- Animações, medição de visitas e ajustes finos para buscadores (mapa do site, imagem de compartilhamento).
- Tema claro na landing e no login.
- A opção B do login (a conversa).
- Qualquer mudança no servidor, nas regras de login ou na sessão.

## Critérios de aceite
- [ ] **Dado** um visitante sem sessão **quando** abre o endereço principal **então** vê a landing com o título "A IA atende. Seu vendedor fecha." e o botão "Entrar no painel".
- [ ] **Dado** alguém com a sessão aberta **quando** abre o endereço principal **então** vai para o painel (Lojas, Minha loja ou Hoje, conforme o caso) sem ver a landing.
- [ ] **Dado** a landing aberta **quando** clico em "Entrar" (topo) ou "Entrar no painel" (abertura e fecho) **então** o login abre.
- [ ] **Dado** a landing aberta **quando** clico em "Como funciona", "O painel" ou "Ver como funciona" **então** a página rola até a seção certa.
- [ ] **Dado** a landing **então** ela mostra os três passos (dois da IA, um de "Seu time") e os seis cartões com os textos deste PRD.
- [ ] **Dado** a conversa de exemplo **então** ela mostra o valor final com a troca e não mostra o valor do aparelho usado.
- [ ] **Dado** o login num computador **então** o formulário fica à direita e, à esquerda, aparecem o símbolo grande com a linha do eixo e "Inteligência no seu eixo.".
- [ ] **Dado** o login **quando** entro com e-mail e senha certos **então** chego ao painel como hoje; com senha errada, muitas tentativas ou verificação recusada, vejo as mesmas mensagens de hoje.
- [ ] **Dado** o login **quando** clico no logo **então** volto para a landing.
- [ ] **Dado** um celular (390 px) **então** a landing e o login não rolam para o lado, e o login mostra só o logo e o formulário, sem rolar para baixo.
- [ ] **Dado** o painel no tema claro **quando** abro a landing ou o login **então** as duas continuam escuras.
- [ ] **Dado** os textos de apoio da landing **então** todos têm no máximo 60 caracteres e uma frase (o teste de textos do painel passa).
- [ ] **Dado** o guia visual (`DESIGN.md`) e a vitrine `/design` **então** descrevem a landing, o novo login e a arte do eixo.

## Questões em aberto
- A frase da abertura na prévia tinha 62 caracteres ("…até a venda pronta para o seu time.") — suposição adotada: encurtar para "Do primeiro oi no WhatsApp até a venda pronta para fechar." (58), para caber na regra de 60 do painel.
- Buscadores podem listar a landing? — suposição adotada: sim; a página leva título e descrição, sem mais ajustes.
- Contato para quem não é cliente — fica para depois (decisão do dono); a landing só leva ao login.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial, a partir da prévia e da entrevista |
| 2026-12-12 | Aprovado pelo dono |
| 2026-12-12 | Implementada na M40 (SCRUM-162 a SCRUM-165) |
| 2026-12-12 | Depois de ver a M40 em produção, o dono pediu para voltar o login à versão anterior ("pode voltar o login para a versao passada"). O item 8 de "Como deve funcionar", o item 9 no que fala do login, e os critérios de aceite do login em duas colunas e do logo que volta para a landing ficam revogados: o login é a tela de uma coluna de antes da M40. Landing e desvio de quem já entrou não mudam (SCRUM-176) |
