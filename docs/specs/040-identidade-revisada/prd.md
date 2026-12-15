# PRD 040 — Identidade visual revisada pelo designer

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-276](https://otochpower.atlassian.net/browse/EQ-276) (subtarefas EQ-277 a EQ-280)

## Pedido original
> Verifique se você tem acesso ao seguinte drive contendo a identidade visual atualizada, caso tenha já verifique o que temos que implementar no nosso site para seguir essa identidade. (…) pode criar a task.

Material: pasta "EQUALTOR" no Google Drive (designer, 2026-12-13): LOGO (logotipo, isotipo e imagotipo, com e sem fundo), PALETA, TIPOGRAFIA (Axiforma) e PATTERN.

## Problema
O painel segue a identidade "Equatorial Axis" (spec 018). O designer revisou a marca: a paleta mudou (preto neutro no lugar do azul-escuro, ciano e claro ajustados, sem o cinza Graphite), a fonte passou a ser a Axiforma, o símbolo foi redesenhado (anel mais fino, eixo mais longo e fino), o logotipo ganhou o ® e a frase da marca mudou. Hoje o painel, o login e a landing mostram a versão antiga.

## Objetivo
O painel, o login, a landing, o ícone da aba e o `DESIGN.md` seguem a identidade revisada, mantendo a legibilidade e os contrastes validados da spec 018.

## Quem usa
Dono da loja e vendedor (painel), visitante (landing e login), admin da plataforma.

## Como deve funcionar
1. Quem abre o painel no tema escuro vê fundo preto neutro (#0C0C0C) em vez do azul-escuro; cartões e bordas são cinzas neutros.
2. No tema claro o fundo é o claro novo (#EBEEF2), com cartões brancos.
3. A ação principal continua roxa no claro e ciano no escuro, com o ciano novo (#00DAFF). O gradiente do roxo ao ciano continua só na marca e na IA.
4. Títulos e texto da interface usam Axiforma; números, preços e códigos continuam na fonte monoespaçada.
5. O logo e o símbolo são os desenhos novos do designer (por enquanto reconstruídos a partir dos PNGs; ver Questões em aberto), em todo lugar onde aparecem (barra lateral, login, landing, selo e balão da IA, ícone da aba, vitrine `/design`).
6. O ® aparece só nos logos grandes (login e topo da landing); na barra lateral e nos tamanhos pequenos ele não aparece.
7. A frase da marca passa a ser "Inteligência de negócio através de IA." no login, na landing e na vitrine.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Vendedor no tema escuro | Fundo #0C0C0C, texto claro; nenhum azul-escuro nas superfícies |
| Botão principal no escuro | Ciano #00DAFF com texto preto, contraste ≥ 4,5:1 |
| Botão principal no claro | Roxo #7C3AED com texto branco, contraste ≥ 4,5:1 |
| Etapas do kanban e gráficos | Continuam distinguíveis entre si e da marca/IA (mesmos critérios da spec 018), revalidados sobre os fundos novos |
| Logo no login | Completo, grande, com ® |
| Logo na barra lateral | Completo com "Atendimento", sem ®; recolhida: só o símbolo |
| Ícone da aba | Símbolo novo sobre quadrado #0C0C0C |

## Casos de borda
- Fonte demora a carregar → o texto aparece numa fonte do sistema e troca sem pular a tela (carregamento da própria fonte local, sem servidor externo).
- Quem já escolheu o tema claro → continua no claro, com as cores novas.
- Telas que citam a paleta antiga pelo nome ("Deep Space", "Graphite", "Ice") na vitrine `/design` → passam a citar os nomes novos.

## Fora do escopo
- Padrão (logo repetido em grade): fica para materiais de marketing.
- Mudar layout, textos ou fluxos das telas (só cor, fonte, logo e a frase da marca).
- Cores de estado (sucesso, atenção, erro), salvo se a revalidação reprovar.
- Comprar a licença da fonte (o dono cuida; ver Questões em aberto).

## Critérios de aceite
- [ ] **Dado** o tema escuro **quando** abro qualquer tela do painel **então** o fundo é #0C0C0C e as superfícies são cinzas neutros.
- [ ] **Dado** o tema claro **quando** abro o painel **então** o fundo é #EBEEF2.
- [ ] **Dado** qualquer tema **quando** vejo um botão principal **então** ele tem contraste ≥ 4,5:1, e o ciano é #00DAFF.
- [ ] **Dado** os tokens novos **quando** o teste da paleta roda **então** todos os contrastes e separações da spec 018 passam nos dois temas.
- [ ] **Dado** qualquer tela **quando** leio títulos e texto **então** a fonte é Axiforma; preços e números seguem monoespaçados.
- [ ] **Dado** o login e a landing **quando** abro **então** vejo o logo novo com ® e a frase "Inteligência de negócio através de IA."
- [ ] **Dado** a barra lateral **quando** abro **então** vejo o logo novo sem ®, com "Atendimento".
- [ ] **Dado** uma conversa atendida pela IA **quando** abro a inbox **então** o selo e o balão da IA mostram o símbolo novo em gradiente.
- [ ] **Dado** o navegador **quando** olho a aba **então** o ícone é o símbolo novo sobre fundo #0C0C0C.
- [ ] **Dado** a vitrine `/design` **quando** abro a seção Marca **então** ela mostra a paleta nova, a Axiforma, o logo e a frase novos.
- [ ] **Dado** o `DESIGN.md` **quando** leio **então** ele descreve a identidade revisada (paleta, fonte, logo, frase) e não cita mais Deep Space, Sora, Inter nem a frase antiga como vigentes.

## Questões em aberto
- **Licença Web da Axiforma**: o dono autorizou usar os arquivos da pasta do Drive e vai providenciar a licença Web depois (2026-12-15). Suposição: o repositório é privado e a licença sai antes ou logo depois do deploy; o risco de uso sem licença Web é do dono, que decidiu assim.
- **SVGs do logo**: o designer mandou só PNG. Decisão do dono (2026-12-15): não esperar; usamos a reconstrução em `vetores/` (símbolo pela geometria medida, logotipo pela Axiforma Medium encaixada no PNG; 89 a 97% de coincidência). Quando o designer mandar os SVGs, eles substituem a reconstrução numa tarefa própria ([EQ-285](https://otochpower.atlassian.net/browse/EQ-285)).
- **Nomes das cores**: a paleta nova não tem nomes. Suposição: mantemos "Purple" e "Axis Cyan" para as pontas do gradiente e chamamos os neutros de "Preto" (#0C0C0C) e "Claro" (#EBEEF2).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Logo reconstruído a partir dos PNGs (`vetores/`) em vez de esperar os SVGs do designer |
| 2026-12-15 | Implementada (EQ-277 a EQ-280) |
