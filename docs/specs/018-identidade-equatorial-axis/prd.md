# PRD 018 — Identidade visual oficial "Equatorial Axis" no painel

- **Status:** aprovado em 2026-12-08
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** milestone `M30 — Identidade Equatorial Axis` (#336–#341)

## Pedido original
> Leia o contexto e a documentação desse projeto [...] me ajude com ideias para repaginarmos essa plataforma e aplicar a identidade visual salva no google drive [...] deixar essa plataforma mais autêntica e com uma ui/ux melhor, diminuindo a quantidade de texto e deixando ela mais visual e prático para o usuário comum.

Depois do protótipo aprovado (2026-12-08): "Direção aprovada. Abra a /nova-task da repaginação começando pela milestone de identidade (tokens, logo, favicon, DESIGN.md, login e shell)."

## Problema
O painel usa uma identidade provisória (azul-petróleo, âmbar para a IA, um globo cortado por uma linha), criada na spec 002. A marca oficial ficou pronta em 2026-12-08 (manual "Equatorial Axis" v1.0, na pasta do Drive "Equaitor — Identidade Visual Oficial") e é outra: fundo Deep Space, roxo e ciano, símbolo novo e o "AI" do nome em gradiente. Hoje quem abre o painel não reconhece a marca que está no cartão, na fachada e nas apresentações.

## Objetivo
O painel passa a ter a cara da marca oficial, nos temas escuro e claro, sem mudar nenhum fluxo nem tela: é troca de pele. As mudanças de experiência (tela Hoje, menu menor, Quadro/Lista, onboarding em capítulos) ficam para a milestone seguinte.

## Quem usa
Dono da loja, vendedores e a equipe EquAItor (admin), em todas as telas do painel.

## Como deve funcionar
1. A pessoa abre o endereço do painel e vê o login em fundo escuro (Deep Space), com o logo novo, o arco do horizonte ao fundo e a frase "Inteligência no seu eixo.".
2. Depois de entrar, a barra lateral é sempre escura, com o logo novo e a palavra "Atendimento" abaixo do nome (o nome do produto dentro da marca EquAItor). O nome da loja continua aparecendo.
3. Na primeira vez, o painel abre no tema escuro. O botão de tema troca para o claro e a escolha fica lembrada naquele navegador, como hoje.
4. Botões e links principais são ciano no tema escuro e roxo no tema claro.
5. Tudo que a IA fez leva o símbolo novo em gradiente e a palavra "IA" (no lugar do símbolo âmbar).
6. As etapas do funil continuam com uma cor cada; as cores que ficavam parecidas com o roxo e o ciano da marca mudam.
7. A aba do navegador mostra o ícone novo.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Primeiro acesso, sem tema escolhido, aparelho em modo claro | O painel abre escuro |
| A pessoa escolheu o tema claro antes desta mudança | O painel continua claro (a escolha salva vale) |
| Tema claro | Fundo Ice, cartões brancos, botão principal roxo; barra lateral e login continuam em Deep Space |
| Tema escuro | Fundo Deep Space, botão principal ciano com texto escuro |
| Conversa em que a IA atende (Kanban e Conversas) | Selo com o símbolo em gradiente e "IA"; o vendedor continua com selo neutro e "Vendedor" |
| Mensagem escrita pela IA | Símbolo em gradiente e "IA" no topo do balão; mensagem de pessoa não leva símbolo |
| Aviso, erro ou sucesso | Amarelo, vermelho e verde, como hoje; nunca roxo, ciano nem gradiente |
| Etapa do funil ou série de gráfico | Cor própria, que não se confunde com o roxo e o ciano da marca, inclusive para quem tem daltonismo |
| Gradiente roxo→ciano | Só no logo, no símbolo da IA, na linha do eixo e no arco do horizonte; nunca em botão, estado ou etapa |
| Logo sobre fundo claro | Símbolo em gradiente e nome em Deep Space, com o "AI" em gradiente |
| Logo na barra recolhida | Só o símbolo, com o nome "EquAItor" para leitor de tela |

## Casos de borda
- Navegador que bloqueia o armazenamento local → o painel abre escuro e a troca de tema vale até recarregar (como hoje).
- Texto em ciano sobre fundo claro não tem contraste → no tema claro o ciano nunca é cor de texto nem de botão; só aparece dentro do gradiente da marca.
- Roxo da marca como texto sobre Deep Space não tem contraste → no tema escuro, texto de destaque usa um roxo mais claro, derivado da marca.
- Símbolo em 16 px (aba do navegador, selo "IA") → versão simplificada, sem perder a leitura do anel e da lente.
- Vários símbolos na mesma tela (lista de conversas) → todos mantêm o gradiente (um símbolo não pode "apagar" o gradiente do outro).

## Fora do escopo
- Tela Hoje, menu de quatro itens, Quadro/Lista em Conversas, novo resumo do passe, onboarding em capítulos e redução de texto das telas (próxima milestone, de experiência).
- Barra de navegação inferior no celular.
- Marca própria por loja (o painel é sempre EquAItor).
- Mensagens que o cliente recebe no WhatsApp (não mencionam EquAItor).
- Materiais fora do painel (papelaria, redes, apresentações).
- Mudança de textos da interface além da frase do login e do descritor "Atendimento".

## Critérios de aceite
- [ ] **Dado** um navegador sem tema salvo **quando** abro o painel **então** ele aparece no tema escuro, com fundo Deep Space.
- [ ] **Dado** que eu já tinha escolhido o tema claro **quando** abro o painel **então** ele continua claro.
- [ ] **Dado** qualquer tema **quando** olho a barra lateral e a tela de login **então** as duas estão em Deep Space, com o logo novo (anel cortado pela lente, em gradiente roxo→ciano, e "AI" em gradiente).
- [ ] **Dado** a barra lateral aberta **quando** olho o topo **então** vejo "EquAItor", a palavra "Atendimento" e o nome da loja.
- [ ] **Dado** a tela de login **quando** ela carrega **então** mostra a frase "Inteligência no seu eixo." e o arco do horizonte, e cabe em 390 px de largura sem rolagem.
- [ ] **Dado** o tema escuro **quando** vejo um botão principal **então** ele é ciano com texto escuro; **dado** o tema claro **então** ele é roxo com texto branco; nos dois o contraste do texto é de pelo menos 4,5:1.
- [ ] **Dado** uma conversa atendida pela IA **quando** vejo o selo do dono e o balão da mensagem **então** aparecem o símbolo em gradiente e "IA", sem nenhum âmbar.
- [ ] **Dado** o Kanban e os gráficos de Desempenho **quando** comparo as cores de etapa e de série com o roxo e o ciano da marca **então** nenhuma se confunde com elas (validação de contraste e de daltonismo registrada no DESIGN.md, nos dois temas).
- [ ] **Dado** a aba do navegador **quando** o painel está aberto **então** o ícone é o símbolo novo.
- [ ] **Dado** a vitrine `/design` **quando** abro a seção Marca **então** ela mostra logo, símbolo, cores, linha do eixo e horizonte da identidade nova, nos dois temas.
- [ ] **Dado** o `DESIGN.md` **quando** leio **então** ele descreve a identidade nova (cores, logo, assinatura da IA, uso do gradiente, tema padrão) e não cita mais azul-petróleo nem âmbar.
- [ ] **Dado** qualquer tela **quando** uso o painel **então** os fluxos, textos e posições continuam os mesmos de antes (só a aparência mudou).

## Questões em aberto
- Os arquivos do manual avisam que o traçado é uma "reconstrução visual da referência aprovada, não traçado idêntico" — suposição adotada: usamos os vetores SVG da pasta "03 — Vetores SVG e PDF" como estão; se a marca for redesenhada, troca-se o componente do logo.
- O manual pede "validar registro de marca" antes de produzir — suposição adotada: é assunto do dono, não bloqueia o painel.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial, a partir do protótipo aprovado e de três respostas do dono (tema padrão escuro; etapas mantêm cor, ajustadas; frase do login "Inteligência no seu eixo.") |
