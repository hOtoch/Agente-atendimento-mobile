# PRD 002 — Identidade visual EquAItor

- **Status:** aprovado em 2026-12-01
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M15 — Identidade visual EquAItor (#133–#139)

## Pedido original
> Quero aprimorar o design e ui/ux desse sistema. O projeto atual era apenas um prototipo, dessa forma, como vamos virar projeto, quero criar uma identidade visual para o sistema, a ideia é que o nome do projeto se chame EquAItor, juntando a ideia do Equador (linha do equador que divide o mundo) com IA. Me de sugestoes do que podemos alterar e um caminho a ser seguido para mantermos no DESIGN.md.

## Problema
O painel nasceu como protótipo e não tem marca:
- a barra lateral e a aba do navegador dizem só "Atendimento Mobile"; o favicon e os arquivos de `public/` são os padrões do Next;
- o visual é o padrão do shadcn (azul genérico, fonte Geist), sem nada que o diferencie como produto;
- o login é um formulário solto, sem marca;
- a barra lateral tem largura fixa e não recolhe, então o painel é ruim de usar no celular;
- o tema escuro existe nos tokens, mas o usuário não tem como ativá-lo (só a vitrine `/design` alterna);
- o `DESIGN.md` descreve tokens e componentes, mas não diz o que é a marca nem como usá-la.

Como o sistema vai virar produto vendido para várias lojas (a Power é a primeira), ele precisa de uma identidade própria e de um guia que mantenha essa identidade daqui para a frente.

## Objetivo
O painel passa a ser o **EquAItor**: marca própria (nome, símbolo, cores, tipografia, voz), aplicada no login, na navegação, no chat público e na vitrine, com o `DESIGN.md` como guia oficial da marca e do design system.

## Quem usa
- **Dono da loja e vendedor**: usam o painel EquAItor no dia a dia, no computador e no celular.
- **Cliente final da loja**: vê o chat público com a marca da loja e um selo discreto "feito com EquAItor".
- **Equipe de desenvolvimento**: segue o `DESIGN.md` para criar telas novas sem desviar da marca.

## Conceito da marca
- **Nome**: EquAItor, sempre escrito assim, com o "AI" em destaque no logotipo.
- **Ideia**: a linha do equador divide e equilibra dois hemisférios. No produto, esses lados são a IA e o vendedor, o atendimento automático e o humano. A IA atende, qualifica e entrega a venda pronta para a pessoa.
- **Símbolo**: um círculo (o globo) cortado por uma linha horizontal (o equador). É um desenho simples, legível em 16 px.
- **Direção visual "equilíbrio sóbrio"**: azul-petróleo profundo como cor da marca e um acento âmbar (o sol do equador) reservado à IA. Fundo neutro levemente frio. Visual profissional, calmo e denso, de painel operacional.
- **Tipografia**: Sora nos títulos e na marca; Inter no texto, nas tabelas e nas listas; uma fonte mono para números e códigos.
- **Voz**: direta, em pt-BR, sem jargão técnico, falando com o vendedor como colega ("Passamos este cliente para você", e não "Lead transferido com sucesso").

## Como deve funcionar
1. **Login**: tela com o logo EquAItor, uma frase curta do produto e o formulário. Funciona no celular.
2. **Navegação**: a barra lateral mostra o logo EquAItor no topo e, logo abaixo, o nome da loja logada (a conta). No computador ela pode ser recolhida só para ícones, e o painel lembra a escolha. No celular ela vira um menu que abre por um botão.
3. **Tema**: o painel abre no tema do aparelho (claro ou escuro). Um botão na barra lateral troca o tema, e a escolha fica lembrada naquele navegador.
4. **Assinatura da IA**: tudo o que é obra da IA usa o texto "IA" acompanhado do símbolo do equador em âmbar: o dono da conversa, os balões da IA na inbox, o resumo do handoff e o indicador da IA no kanban. O vendedor nunca confunde o que a IA fez com o que uma pessoa fez.
5. **Chat público** (`/chat/<loja>`): o nome da loja aparece em destaque e há um selo discreto "feito com EquAItor" no rodapé. As mensagens continuam falando como a loja.
6. **Aba do navegador**: título "<Página> · EquAItor" e favicon com o símbolo.
7. **Cabeçalhos, estados vazios e carregamento**: seguem o mesmo padrão em todas as páginas, com tipografia e cores da marca.
8. **Vitrine `/design`**: ganha uma seção de marca (logo e variações, paleta da marca, paleta funcional, tipografia, assinatura da IA, exemplos de certo e errado).
9. **DESIGN.md**: vira o guia oficial, com conceito, uso do logo (áreas de respiro, tamanhos mínimos, fundos permitidos, o que não fazer), paleta da marca separada da paleta funcional, tipografia, voz e tom com exemplos, assinatura da IA e as regras que já existem.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Vendedor da Power entra no painel | Vê o logo EquAItor no topo da barra e "Power" (nome da loja) como conta logada |
| Conversa está com a IA | O indicador de dono mostra o símbolo em âmbar + "IA"; com o vendedor, o indicador é neutro + "Vendedor" |
| Cliente final abre `/chat/power` | Vê "Power" em destaque e "feito com EquAItor" pequeno no rodapé; nenhuma mensagem fala em EquAItor |
| Computador em modo escuro, primeira visita | Painel abre escuro; ao clicar no botão de tema, fica claro e continua claro ao recarregar |
| Tela de 390 px de largura (celular) | Sem rolagem horizontal da página; o menu abre por um botão e fecha ao escolher um item |
| Barra recolhida no computador | Só ícones, cada um com o nome ao passar o mouse e para leitor de tela; a escolha é lembrada |
| Etapa "com o vendedor" e avisos | Continuam com cores de informação distintas do âmbar da IA; cor de marca nunca indica estado |

## Casos de borda
- O navegador bloqueia o armazenamento local → o tema segue o do aparelho e a barra fica aberta; nada quebra.
- Nome da loja muito longo → é cortado com reticências na barra e aparece inteiro ao passar o mouse.
- Loja sem nome carregado ainda (sessão carregando) → espaço reservado, sem pular o layout.
- Favicon em aba pequena ou com fundo escuro → o símbolo continua legível nos dois casos.
- Daltonismo → as cores da marca, das etapas e dos gráficos continuam distinguíveis (validação de paleta refeita), e estado nunca é indicado só por cor.

## Fora do escopo
- Personalização de marca por loja (logo e cor da loja no painel, white-label).
- Renomear o repositório, pacotes, banco ou código do backend; e-mails; site de marketing.
- Qualquer mudança nas mensagens do agente no WhatsApp ou no chat (ele continua falando como a loja).
- Redesenho de UX de cada tela (kanban, conversas, onboarding, desempenho, configurações): só herdam marca, cores, fontes e cabeçalho. O polimento de cada uma vira task própria depois.
- Logo profissional feito por designer: o SVG desta task pode ser trocado depois sem mexer nas telas.

## Critérios de aceite
- [ ] **Dado** um usuário logado **quando** abre qualquer página do painel **então** vê o logo EquAItor no topo da barra, o nome da loja como conta, e a aba do navegador mostra "<Página> · EquAItor" com o favicon do símbolo.
- [ ] **Dado** o usuário fora da sessão **quando** abre `/login` **então** vê o logo, a frase do produto e o formulário, sem rolagem horizontal em 390 px.
- [ ] **Dado** o aparelho em modo escuro e nenhuma preferência salva **quando** o painel abre **então** está no tema escuro; **quando** o usuário troca pelo botão **então** a troca vale na hora e continua após recarregar.
- [ ] **Dado** a tela de computador **quando** o usuário recolhe a barra **então** só os ícones aparecem, com nome acessível, e a escolha continua após recarregar.
- [ ] **Dado** a tela de 390 px **quando** o usuário abre o menu e escolhe um item **então** navega e o menu fecha; nenhuma página principal tem rolagem horizontal.
- [ ] **Dado** uma conversa com a IA **quando** aparece no kanban, na inbox ou no resumo do handoff **então** o dono mostra o símbolo âmbar + "IA"; com o vendedor, nada de âmbar.
- [ ] **Dado** o cliente final **quando** abre `/chat/<loja>` **então** vê o nome da loja em destaque e "feito com EquAItor" no rodapé.
- [ ] **Dado** a vitrine `/design` **quando** aberta **então** mostra a seção de marca (logo e variações, paletas, tipografia, assinatura da IA) nos dois temas.
- [ ] **Dado** os tokens novos **quando** a paleta é validada **então** passa nos critérios de contraste e daltonismo do `DESIGN.md` nos dois temas, e o teste de "nada de cor fixa" continua verde.
- [ ] **Dado** o `DESIGN.md` **quando** alguém vai criar uma tela nova **então** encontra conceito, uso do logo, paletas, tipografia, voz e tom com exemplos e a assinatura da IA.

## Questões em aberto
- O âmbar da IA fica perto do amarelo de "atenção" e do laranja da etapa "com o vendedor". Suposição adotada: o âmbar da IA aparece só como marca pequena (o símbolo e um ponto), nunca como fundo de alerta, e a tech-spec ajusta o tom da etapa "com o vendedor" e do aviso se a validação de paleta mostrar que eles se confundem.
- Frase do produto no login. Suposição: "A IA que atende, qualifica e entrega a venda pronta para o seu time." Dá para trocar no PR.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-01 | Rascunho inicial |
