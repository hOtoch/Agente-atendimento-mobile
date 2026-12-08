# PRD 019 — Onboarding em 3 capítulos e menos texto

- **Status:** aprovado em 2026-12-08 (o dono autorizou aprovar o PRD e a tech-spec automaticamente e começar a execução)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** milestone `M31 — Onboarding em capítulos` (#348–#354)

## Pedido original
> mas a versao que esta rodando localmente nao tem nada a ver com o projeto que voce me mostrou de previa. Está com muito textos na tela, principalmente o onboarding, voce so alterou a cor da plataforma e colocou a nova logo.

> sim, pode aprovar automaticamente o prd e o tech spec e começar a execucao

Contexto: a M30 (spec 018) trocou só a identidade visual. O protótipo aprovado (https://claude.ai/artifact/7uKK3JoFuciNmUknjCB1Qo) mostra o onboarding em três capítulos, com perguntas em botões grandes e um exemplo ao vivo de preço. Esta é a primeira de duas milestones de experiência.

## Problema
O onboarding é a primeira tela que o dono da loja vê e hoje parece um formulário de sistema: 11 abas numa fileira que rola, um título e um parágrafo em cada aba, uma dica em quase todo cartão (25 dicas e 38 textos de apoio nas telas do onboarding), e a aba "Sobre o seu negócio" com 10 perguntas de uma vez. Quem não é técnico não sabe onde está, quanto falta, nem o efeito do que está configurando (por exemplo, quanto fica a parcela com a regra que acabou de escolher).

## Objetivo
O dono percorre o onboarding em três passos claros, lendo pouco: vê em que capítulo está e quanto falta, responde uma coisa por vez, abre a explicação só quando quer e vê na hora como o cliente vai receber o preço. Nada do que é configurado muda: só a forma de apresentar.

## Quem usa
Dono da loja (principalmente no primeiro acesso) e a equipe EquAItor, que ajusta o onboarding pelo login de admin.

## Como deve funcionar
1. No topo, três cartões de capítulo, na ordem: **1. Sua loja**, **2. Suas regras**, **3. Conectar**. Cada um mostra o estado em uma palavra ("Pronto", "Agora", "A seguir") e, no capítulo atual, a etapa ("2 de 4"). Abaixo, a barra de progresso geral ("5 de 10 etapas prontas").
2. Dentro do capítulo, uma etapa por vez, com o título curto da etapa e, no máximo, uma frase de apoio. As etapas do capítulo aparecem como uma fileira pequena de marcadores clicáveis (com ✓ quando prontas), sem a fileira de 11 abas.
3. Rodapé com **Voltar** e **Salvar e continuar**, que passa para a próxima etapa (e para o próximo capítulo no fim de um).
4. Clicar num capítulo leva à primeira etapa pendente dele (ou à primeira, se todas estiverem prontas).
5. **Sobre o seu negócio**: uma pergunta por tela, com "Pergunta 3 de 10", botões grandes e **Próxima**. O que já foi respondido fica salvo ao avançar. Depois da liberação da loja, a aba mostra as respostas como um resumo só de leitura.
6. Explicações longas saem da tela e ficam atrás de um botão **?** ao lado do título da pergunta; ao clicar, a explicação abre logo abaixo e fecha no mesmo botão.
7. **Regras de preço**: ao lado das perguntas (abaixo, no celular), o cartão **Como o cliente vai ver**, com um aparelho de exemplo de R$ 3.000,00 (o valor pode ser trocado) e os valores calculados pelo sistema com as regras que estão na tela, mesmo antes de salvar: no Pix, no débito, a maior parcela e o "sem juros até Nx", quando houver.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Capítulos | Sua loja = Negócio, Dados da loja, Vendedores e Atendimento (opcional); Suas regras = Preço, Pagamento, Taxas, Troca e Estoque; Conectar = WhatsApp e Revisão e envio |
| Estado do capítulo | "Pronto" quando todas as etapas obrigatórias dele estão completas (adiada para a reunião conta como completa, como hoje); "Agora" para o capítulo da etapa aberta; "A seguir" para os demais |
| Abrir o onboarding sem `?passo=` | Abre na primeira etapa pendente, como hoje |
| Link do aviso do topo (`?passo=taxas`) | Abre a etapa Taxas, dentro do capítulo Suas regras |
| Preço de exemplo R$ 3.000, Pix com 5% de desconto | Pix: R$ 2.850,00 |
| Preço R$ 3.000, até 12x, loja não repassa a taxa | Cartão: 12x de R$ 250,00 |
| Preço R$ 3.000, até 12x, repassa a taxa, taxa de 12x cadastrada | Cartão: 12x com a maior taxa entre as bandeiras (a mesma conta que a IA usa) |
| Repassa a taxa e ainda não há taxas cadastradas | O cartão mostra "Depende das taxas da maquininha" com um link para a etapa Taxas; Pix e débito sem taxa continuam aparecendo |
| Sem juros até 6x e repassa a taxa | Aparece "Sem juros em até 6x de R$ 500,00" |
| Campo do preço com valor inválido (ex.: parcelas 30) | O exemplo mostra "Ajuste os campos destacados para ver o exemplo"; o erro do campo aparece como hoje ao salvar |
| Débito desligado na etapa Pagamento | O exemplo não mostra o débito |
| Cartão com explicação longa | Fica só o título (e no máximo uma frase curta); o resto vai para o "?" |

## Casos de borda
- Falha ao calcular o exemplo (sem conexão) → o cartão mostra "Não foi possível calcular agora" e o resto da tela segue funcionando.
- Digitação rápida nas regras → o exemplo espera o dono parar de digitar (cerca de meio segundo) antes de recalcular e nunca mostra um resultado antigo por cima de um novo.
- Etapa opcional (Atendimento) → não conta para o "Pronto" do capítulo nem para a barra, como hoje; o botão do rodapé segue "Pular por agora".
- Admin vendo a loja → o onboarding funciona igual (o admin já altera configuração); a aba Negócio segue as regras de edição de hoje.
- Celular (390 px) → os três capítulos cabem sem rolagem lateral (empilhados ou compactos), e o exemplo de preço vai para baixo das perguntas.

## Fora do escopo
- Tela Hoje, menu de quatro itens, Quadro/Lista em Conversas, cartões do Kanban e resumo do passe (milestone seguinte).
- Reduzir texto em Desempenho, Configurações, Conversas e Lojas.
- Mudar o que é configurado, as validações, a ordem das abas no servidor ou o que conta como completo.
- As grades (taxas, troca, estoque, vendedores) por dentro: só o texto ao redor delas muda.
- Trocar as planilhas modelo.

## Critérios de aceite
- [ ] **Dado** o onboarding aberto **quando** olho o topo **então** vejo os três capítulos com o estado de cada um e não vejo mais a fileira de 11 abas.
- [ ] **Dado** que estou na etapa Dados da loja **quando** olho o capítulo Sua loja **então** ele mostra "Agora" e "2 de 4"; Suas regras e Conectar mostram "A seguir".
- [ ] **Dado** todas as etapas obrigatórias de Sua loja completas **então** o capítulo mostra "Pronto", mesmo com Atendimento em branco.
- [ ] **Dado** que clico em Suas regras **então** abro a primeira etapa pendente desse capítulo.
- [ ] **Dado** a última etapa de um capítulo **quando** salvo e continuo **então** vou para a primeira etapa do capítulo seguinte.
- [ ] **Dado** o link `?passo=taxas` **quando** abro o onboarding **então** caio na etapa Taxas, com Suas regras como capítulo atual.
- [ ] **Dado** a etapa Sobre o seu negócio editável **então** vejo uma pergunta por vez, com "Pergunta N de 10", e **Próxima** salva o que já respondi.
- [ ] **Dado** a etapa Sobre o seu negócio depois da liberação **então** vejo as respostas como resumo só de leitura.
- [ ] **Dado** um cartão com explicação longa **quando** clico no "?" **então** a explicação aparece logo abaixo; clico de novo e ela some; o botão tem nome acessível ("Ajuda: <pergunta>") e indica se está aberto.
- [ ] **Dado** as telas do onboarding **então** nenhum cartão tem mais de uma frase de apoio visível sem clicar no "?".
- [ ] **Dado** a etapa Regras de preço **quando** mudo o desconto do Pix para 5% **então** o exemplo mostra Pix R$ 2.850,00 sem eu salvar.
- [ ] **Dado** até 12x sem repasse de taxa **então** o exemplo mostra "12x de R$ 250,00".
- [ ] **Dado** repasse de taxa sem taxas cadastradas **então** o exemplo diz que depende das taxas e leva à etapa Taxas.
- [ ] **Dado** um campo inválido nas regras de preço **então** o exemplo pede para ajustar os campos, sem mostrar números.
- [ ] **Dado** o celular (390 px) **então** os capítulos e o exemplo de preço cabem sem rolagem lateral.
- [ ] **Dado** o fluxo completo **então** salvar, adiar para a reunião, importar planilha, conectar o WhatsApp e enviar o onboarding funcionam como antes.

## Questões em aberto
- Nomes e agrupamento dos capítulos — suposição adotada: os do protótipo aprovado (Sua loja, Suas regras, Conectar), com Vendedores em Sua loja e Estoque em Suas regras.
- Preço do exemplo — suposição adotada: R$ 3.000,00, editável no próprio cartão (não é salvo).
- Gradiente na barra de progresso, como no protótipo — suposição adotada: não; a regra da spec 018 limita o gradiente à marca e à IA, e a barra segue o componente `Progresso` atual.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial e aprovação automática autorizada pelo dono |
