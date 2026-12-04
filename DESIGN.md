# DESIGN.md — EquAItor: guia da marca e do design system

Fonte da verdade visual do painel (`frontend/`). Em conflito com qualquer outro arquivo, este vence.
Vitrine viva em **`/design`**: a seção "Marca" mostra o que está aqui, nos dois temas.

Partes: 1 Marca · 2 Logo · 3 Cor · 4 Tipografia · 5 Voz e tom · 6 Assinatura da IA · 7 Layout e navegação · 8 Design system (tokens, regras de uso, componentes, gráficos, etapas, DataGrid).

---

## 1. Marca

**Nome.** EquAItor, sempre escrito assim: "Equ" + "AI" + "tor". No logotipo o "AI" aparece em destaque (âmbar). Em texto corrido, mantenha a grafia, sem caixa alta ("EQUAITOR") nem baixa ("equaitor").

**Conceito.** A linha do equador divide e equilibra dois hemisférios. No produto, esses lados são a **IA** e o **vendedor**: o atendimento automático e o humano. A IA atende, qualifica e entrega a venda pronta para a pessoa; o vendedor decide e fecha.

**Símbolo.** Um círculo (o globo) cortado por uma linha horizontal (o equador). Desenho simples, legível em 16 px. Componente `SimboloEquador` (§2).

**Direção visual: "equilíbrio sóbrio".** Azul-petróleo profundo como cor da marca e um acento âmbar (o sol do equador) reservado à IA. Fundo neutro levemente frio. Painel **operacional**: sóbrio, denso, legível, em **pt-BR**, para vendedor e gerente em sessões longas.

- **Sóbrio**: superfícies neutras e frias; cor é informação (etapa, estado) ou assinatura (marca, IA), nunca decoração.
- **Denso**: texto base 14 px, espaçamento em múltiplos de 4 px, listas e cards compactos.
- **Legível**: contraste alto, hierarquia por peso e tamanho (não por cor), ícones sempre com rótulo na navegação (ou `aria-label` + `title` quando a barra está recolhida).
- **Tema claro e escuro** desde o início; ambos usam os mesmos nomes de token.
- Idioma da interface e das datas: pt-BR; moeda em R$.

**O que a marca é.** Um colega competente: calmo, direto, que mostra o que a IA fez e deixa a decisão com a pessoa.
**O que a marca não é.** Futurista (nada de brilho, gradiente, robô), alarmista (nada de vermelho ou âmbar para chamar atenção) nem informal demais (sem gíria, sem emoji na interface).

Personalização de marca por loja está fora do escopo: o painel é sempre EquAItor. O chat web existe só dentro do painel (Simulador); não há tela pública com a marca da loja.

---

## 2. Logo

Componentes em `frontend/src/components/ui/marca.tsx` (SVG inline, `currentColor` e classes de token; nada de cor fixa):

| Variação | Componente | Quando usar |
|---|---|---|
| Completo | `<Logotipo />` (`tamanho` `sm` / `md` / `lg`) | Topo da barra lateral aberta, barra do celular, login (`lg`) |
| Compacto | `<Logotipo compacto />` | Barra recolhida e qualquer espaço estreito; só o símbolo, com o nome acessível "EquAItor" |
| Selo | `<SeloEquaitor />` | Só na vitrine `/design` ("feito com" + logotipo `sm`); a tela pública que o usava saiu no M17 |
| Símbolo solto | `<SimboloEquador tamanho tom titulo />` | Assinatura da IA (§6), ícones de marca |

- **Acessibilidade.** O logotipo é um único `role="img"` com nome "EquAItor"; o texto e o símbolo dentro dele são decorativos. `SimboloEquador` é `aria-hidden` por padrão; passe `titulo` para virar `role="img"`. Em telas com o logo no celular e na barra lateral, o nome aparece duas vezes no DOM (cada um em seu `header`/`aside`).
- **Tons do símbolo** (`tom`): `marca` (`text-brand`, padrão), `ia` (`text-ia`), `atual` (herda a cor do texto).
- **Tamanhos do símbolo**: `xs` 16 px (mínimo absoluto, traço de 1,6 px), `sm` 20 px, `md` 24 px, `lg` 32 px.
- **Respiro mínimo**: uma vez a altura do símbolo em volta do logo, livre de texto, bordas e outros elementos.
- **Tamanho mínimo**: 16 px de altura (o símbolo `xs`). Abaixo disso, não use o logo.
- **Fundos permitidos**: `background`, `card`, `muted` e `sidebar` (tokens de superfície, nos dois temas). Não coloque o logo sobre `primary`/`brand` (azul sobre azul some), sobre `ia`, sobre cores de estado ou sobre fotos. Se o símbolo âmbar precisa ficar sobre um fundo `primary`/`brand`, ele vai dentro de um chip `bg-card` (é o que o balão da IA faz), porque âmbar sobre petróleo some no tema escuro.
- **Favicon**: `frontend/src/app/icon.svg` (convenção do App Router). É o **único lugar com cor fixa permitida**: o ícone da aba vive fora da página e não enxerga as variáveis CSS, então leva `oklch(...)` literais, com `prefers-color-scheme` para o escuro (globo `oklch(0.40 0.09 220)` no claro e `oklch(0.82 0.08 220)` no escuro, equador no âmbar da IA). Se `--brand` ou `--ia` mudarem, atualize o arquivo junto.

**Não faça:**
1. **Esticar ou achatar** o logo: mantenha a proporção; dimensione só por `tamanho`.
2. **Recolorir fora dos tokens**: nada de cor própria, nem de preto/branco crus. Só os tons `marca`, `ia` e `atual`.
3. **Girar ou inclinar**: o equador é sempre horizontal.
4. **Contornar, sombrear ou aplicar efeito** (outline, glow, gradiente, sombra).
5. **Usar o âmbar no logo inteiro**: o âmbar é só o "AI" e a linha do equador; o globo e o resto do nome são `brand`. Âmbar em tudo vira a assinatura da IA e perde o significado.

---

## 3. Cor

Duas paletas que nunca se misturam:

- **Paleta da marca** (`brand`, `ia`): identidade e assinatura.
- **Paleta funcional** (`success`, `warning`, `danger`, `stage-*`, `chart-*`): informação.

**Regra de ouro: cor de marca nunca indica estado, e cor de estado nunca enfeita.** O âmbar (`ia`) não é aviso e o amarelo (`warning`) não é a IA.

### Paleta da marca

| Token | Classe Tailwind | Claro | Escuro | Papel |
|---|---|---|---|---|
| `--brand` | `bg-brand`, `text-brand` | `oklch(0.40 0.09 220)` | `oklch(0.74 0.1 215)` | Azul-petróleo: a marca e a ação principal. `--primary`, `--sidebar-primary` e `--ring` seguem a marca |
| `--brand-foreground` | `text-brand-foreground` | `oklch(0.985 0 0)` | `oklch(0.18 0.03 230)` | Texto sobre `brand` / `primary` |
| `--ia` | `text-ia`, `fill-ia`, `bg-ia` | `oklch(0.65 0.14 65)` | `oklch(0.76 0.16 62)` | Âmbar: **só a IA**, como símbolo ou realce pequeno |
| `--ia-foreground` | `text-ia-foreground` | `oklch(0.2 0.03 65)` | `oklch(0.2 0.03 62)` | Texto sobre `ia` |
| `--ia-muted` | `bg-ia-muted` | `oklch(0.95 0.05 75)` | `oklch(0.3 0.06 65)` | Fundo suave do selo da IA (`DonoBadge ia`) |

### Paleta funcional

| Grupo | Tokens | Claro | Escuro |
|---|---|---|---|
| Sucesso | `--success` | `oklch(0.55 0.14 150)` | `oklch(0.72 0.15 150)` |
| Atenção | `--warning` | `oklch(0.84 0.15 92)` (amarelo) | `oklch(0.9 0.14 100)` |
| Erro | `--danger` (`--destructive` é alias) | `oklch(0.55 0.21 27)` | `oklch(0.7 0.19 25)` |
| Etapas do kanban | `--stage-novo-contato` | `oklch(0.62 0.03 255)` | `oklch(0.72 0.03 255)` |
| | `--stage-interesse-identificado` | `oklch(0.62 0.13 235)` | `oklch(0.74 0.12 235)` |
| | `--stage-interesse-qualificado` | `oklch(0.6 0.15 285)` | `oklch(0.72 0.14 285)` |
| | `--stage-com-vendedor` | `oklch(0.6 0.18 340)` (rosa) | `oklch(0.74 0.15 350)` |
| | `--stage-venda-fechada` | `oklch(0.58 0.14 150)` | `oklch(0.72 0.15 150)` |
| Gráficos | `--chart-1` a `--chart-5` | `0.62 0.13 235`, `0.64 0.15 62`, `0.58 0.15 285`, `0.56 0.14 150`, `0.6 0.03 255` | L entre 0,65 e 0,66, mesmos matizes |

### Superfícies (frias, matiz 225–235)

| Token | Claro | Escuro |
|---|---|---|
| `--background` | `oklch(0.985 0.003 230)` | `oklch(0.17 0.016 235)` |
| `--card`, `--popover` | `oklch(1 0 0)` | `oklch(0.21 0.018 235)` |
| `--muted` | `oklch(0.96 0.006 230)` | `oklch(0.25 0.018 235)` |
| `--sidebar` | `oklch(0.97 0.005 230)` | `oklch(0.2 0.017 235)` |
| `--foreground` | `oklch(0.21 0.02 235)` | `oklch(0.96 0.006 230)` |
| `--muted-foreground` | `oklch(0.5 0.02 235)` | `oklch(0.72 0.02 230)` |

A lista completa de tokens (secundário, accent, bordas, sidebar) fica em `frontend/src/styles/tokens.css`, a única fonte de valores.

### Validação (`validate_palette` da skill `dataviz`)

Rodada na issue #133, nos dois temas. Critérios: ΔE OKLab ≥ 15 em visão normal e ≥ 8 sob protanopia/deuteranopia entre `ia` e as cores vizinhas; contraste ≥ 4,5:1 para `brand` × `primary-foreground`; ≥ 3:1 para `ia` (símbolo e texto grande) contra `card` e `background`.

| Par | Claro | Escuro |
|---|---|---|
| `ia` × `warning` | ΔE 20,4 (pior daltônico 19,2) | ΔE 17,3 (pior daltônico 13,7) |
| `ia` × `stage-com-vendedor` | ΔE 22,4 (pior daltônico 18,8) | ΔE 18,3 (pior daltônico 16,4) |
| `brand` × `primary-foreground` | 8,35:1 | 8,40:1 |
| `ia` × `card` | 3,36:1 | 7,90:1 |
| `ia` × `background` | 3,21:1 | 8,52:1 |

Ajustes que a validação forçou (o âmbar da IA foi o ponto fixo):
- `--ia` claro caiu para `oklch(0.65 0.14 65)`: com `0.75` o contraste contra o card seria 2,3:1.
- `--warning` virou **amarelo** e `--stage-com-vendedor` virou **rosa**, para se separar do âmbar. Antes ambos eram laranja/âmbar e se confundiam com a IA.
- `chart-*` não mudou.

### Regras de uso derivadas

1. **`--warning` é cor de ícone e de fundo, não de texto em fundo claro** (o amarelo não tem contraste como texto). Aviso em texto usa `muted-foreground` com o ícone em `text-warning` (ex.: "Tempo real indisponível, reconectando…" na inbox e no kanban).
2. **Âmbar sobre fundo `primary`/`brand` vai dentro de um chip `bg-card`** (âmbar sobre petróleo some no tema escuro).
3. **`DonoBadge ia`**: o símbolo âmbar sobre `bg-ia-muted` fica em ~2,8:1 no claro. É aceito porque o texto "IA" carrega o significado e o símbolo é decorativo. Não replique esse par com um símbolo que seja a única informação.
4. **Nada de informação só por cor**: etapa, estado e variação sempre têm texto (e seta, nos indicadores).

---

## 4. Tipografia

Três famílias, carregadas por `next/font/google` no layout raiz e ligadas em `globals.css`:

| Família | Token / classe | Uso |
|---|---|---|
| **Sora** | `--font-heading` · `font-heading` | A marca (logotipo) e os títulos (h1, h2, h3) do design system: `PageHeader`, `CardTitle`, `CartaoGrafico`, `EmptyState`, `DialogTitle`, `SheetTitle` |
| **Inter** | `--font-sans` · `font-sans` (padrão do `<html>`) | Texto da interface: descrições, tabelas, listas, formulários, rótulos |
| **Geist Mono** | `--font-mono` · `font-mono` | Preços, números de tabela, códigos, IDs |

Escala (painel denso):

| Papel | Classes |
|---|---|
| Texto base | `text-base` = 14 px (`--font-size-base`), entrelinha `--line-height-base` |
| Texto de apoio, rótulos, dicas | `text-sm` / `text-xs`, `text-muted-foreground` |
| Título de página (`PageHeader` h1) | Sora, `font-heading text-xl font-semibold` |
| Título de seção (h2, h3, card, diálogo) | Sora, `font-heading text-base` (`font-semibold` ou `font-medium`) |
| Logotipo | `sm` `text-base`, `md` `text-xl`, `lg` `text-3xl`, Sora `font-semibold`, "AI" em `font-bold` |

Todo título de componente do design system usa `font-heading`; título novo em feature também. Hierarquia por peso e tamanho, não por cor. Números que se comparam (preços, parcelas) em `font-mono`, alinhados à direita.

---

## 5. Voz e tom

Falamos com o vendedor como um colega: direto, em pt-BR, sem jargão técnico, sem culpar o usuário e sempre dizendo o que fazer em seguida.

**Princípios**
1. **Diga o que aconteceu e o que fazer.** "Não foi possível salvar. Verifique a conexão e tente de novo."
2. **Palavras do balcão, não do sistema.** "Conversa", "cliente", "vendedor"; nunca "payload", "lead transferido", "entidade", "stream".
3. **Curto e específico.** Uma frase; a causa só quando ajuda a agir.
4. **Sem alarme.** Erro é erro, não grita: sem CAIXA ALTA, sem ponto de exclamação, sem emoji.
5. **A IA é a IA.** Dizemos "a IA" quando foi ela; a decisão de negócio (venda fechada) é do vendedor.
6. **Acentos e pontuação corretos**, números e datas em pt-BR, moeda em R$.

**Em vez de / escreva** (as frases à direita são as do painel hoje):

| Em vez de | Escreva |
|---|---|
| "Erro 500: falha na operação" | "Não foi possível salvar. Verifique a conexão e tente de novo." |
| "Validação falhou" | "Corrija os campos destacados e salve de novo." |
| "Nenhum registro encontrado" | "Nenhuma conversa ainda" |
| "WebSocket desconectado" | "Tempo real indisponível, reconectando…" |
| "Transição de estágio inválida" | "Só o vendedor move para Venda fechada." |
| "Falha no sync ERP; rollback executado" | "A sincronização falhou. O estoque anterior foi mantido." |
| "Entidade removida com sucesso" | "Conversa apagada" |
| "Dataset vazio para o período selecionado" | "Ainda não há dados neste período" |
| "Lead transferido com sucesso" | "Passamos este cliente para você" |

Mensagens de erro de formulário aparecem junto ao campo (`Campo`, com `aria-describedby`) e, quando a ação falha como um todo, num toast (`useToast`).

---

## 6. Assinatura da IA

Tudo o que é obra da IA leva o **símbolo do equador em âmbar (`text-ia`) + o texto "IA"**. O vendedor nunca confunde o que a IA fez com o que uma pessoa fez.

**Onde aparece**
| Lugar | Como | Componente |
|---|---|---|
| Dono da conversa (kanban e inbox) | Selo `bg-ia-muted` com símbolo `xs` + "IA"; o vendedor é um selo neutro com "Vendedor" | `DonoBadge dono="ia"` |
| Balão de mensagem da IA (inbox) | Símbolo âmbar `size-3` dentro de um chip `bg-card` + autor ("IA") acima do texto | `MessageBubble origem="ia"` (`origem="pessoa"` = sem símbolo) |
| Resumo do handoff (inbox) | Símbolo âmbar no título "Resumo do handoff" e "Preparado pela IA" abaixo | `painel-ficha.tsx` |

**Onde não aparece**
- No que é do vendedor (`DonoBadge vendedor`, balões `origem="pessoa"`, mensagens do cliente).
- Como **fundo de alerta**, indicador de estado, etapa do kanban ou cor de botão: o âmbar é só assinatura.
- Nas conversas com o cliente (WhatsApp e Simulador): as mensagens falam como a loja e não mencionam EquAItor.

O símbolo é decorativo (`aria-hidden`); o significado vem sempre do texto "IA".

---

## 7. Layout e navegação

**Shell** (`frontend/src/components/layout/app-shell.tsx`):

| Modo | Quando | Como |
|---|---|---|
| Barra aberta | ≥ `lg` (1024 px), padrão | `<aside>` de `w-sidebar` (15 rem), presa à altura da tela; topo com `<Logotipo />` e o nome da loja logada; itens com ícone + rótulo; rodapé com "Trocar senha", troca de tema e "Sair" |
| Barra recolhida | ≥ `lg`, por escolha | `w-sidebar-recolhida` (3,5 rem): `<Logotipo compacto />` e só ícones; cada item mantém `aria-label` e `title` (dica pelo atributo, sem componente Tooltip); botão "Recolher menu" / "Expandir menu". A escolha fica em `localStorage["equaitor:barra-recolhida"]` |
| Celular | < `lg` | Sem barra lateral. Barra superior (`h-14`) com `<Logotipo />` e o botão "Abrir menu", que abre a mesma navegação num `Sheet` à esquerda; o `Sheet` fecha ao escolher um item |

- **Tema**: botão na barra (rótulo "Tema escuro" / "Tema claro"). O hook `useTema` (`@/lib/tema`) alterna a classe `dark` no `<html>` e grava `localStorage["equaitor:tema"]`; sem escolha salva, segue o sistema. O `SCRIPT_TEMA` (`@/lib/tema-base`, parte pura, usada pelo layout de servidor) roda no `<head>` antes da pintura para não piscar o tema errado. O storage bloqueado não quebra: o tema vale até recarregar.
- **Cabeçalho de página**: `PageHeader` (título `h1` em `text-xl font-semibold`, descrição `text-sm text-muted-foreground`, ações à direita, linha `border-b` embaixo, `mb-6`). Toda página começa por ele.
- **Conteúdo** (`<main>`): `p-4` no celular, `lg:p-6` no computador, `min-w-0` para tabelas e gráficos rolarem dentro do próprio bloco, nunca a página inteira.
- **Títulos da aba**: "<Página> · EquAItor" (template `"%s · EquAItor"` no layout raiz; cada rota define só `metadata.title`).
- **Larguras de referência**:
  - **390 px** (celular): sem rolagem horizontal da página; o login cabe sem rolagem vertical; botões e itens de menu com área de toque confortável.
  - **1280 px** (computador): barra aberta de 240 px e conteúdo de ~1000 px; kanban e inbox usam a largura toda.
- **Login**: única tela sem shell. Mostra `<Logotipo tamanho="lg" />` e a frase "A IA que atende, qualifica e entrega a venda pronta para o seu time.".

---

## 8. Design system

### 8.1 Tokens

Definidos **somente** em `frontend/src/styles/tokens.css` (`:root` = claro, `.dark` = escuro) e ligados ao Tailwind em `frontend/src/app/globals.css` (`@theme inline`). Valores em `oklch`.

| Grupo | Tokens | Classe Tailwind |
|---|---|---|
| Superfície e texto | `--background`, `--foreground`, `--card`, `--popover`, `--muted`, `--muted-foreground`, `--secondary`, `--accent` (+ `-foreground`) | `bg-background`, `text-foreground`, `bg-card`, `text-muted-foreground`... |
| Marca | `--brand`, `--brand-foreground` | `bg-brand`, `text-brand`, `text-brand-foreground` |
| IA | `--ia`, `--ia-foreground`, `--ia-muted` | `text-ia`, `fill-ia`, `bg-ia-muted` |
| Ação principal | `--primary`, `--primary-foreground` (apontam para `--brand`) | `bg-primary`, `text-primary-foreground` |
| Bordas e foco | `--border`, `--input`, `--ring` | `border-border`, `ring-ring` |
| Estados | `--success`, `--warning`, `--danger` (+ `-foreground`); `--destructive` é alias de `--danger` | `bg-success`, `text-warning`, `border-danger`... |
| Etapas do kanban | `--stage-novo-contato`, `--stage-interesse-identificado`, `--stage-interesse-qualificado`, `--stage-com-vendedor`, `--stage-venda-fechada` | `bg-stage-novo-contato`... |
| Sidebar | `--sidebar`, `--sidebar-foreground`, `--sidebar-accent`, `--sidebar-border`, `--sidebar-primary`, `--sidebar-ring` | `bg-sidebar`, `border-sidebar-border`... |
| Gráficos | `--chart-1` a `--chart-5`: ordem categórica fixa azul, laranja, violeta, verde, cinza (valores próprios, não derivados das etapas) | `bg-chart-1`, `fill-chart-2`... |
| Raio | `--radius` (0,5rem); escala `rounded-sm` a `rounded-4xl` derivada | `rounded-md`, `rounded-lg` |
| Espaçamento | `--space-unit` (0,25rem) alimenta `--spacing` do Tailwind | `p-4`, `gap-2`, `mb-6` |
| Tipografia | `--font-size-base` (0,875rem), `--line-height-base`; fontes `--font-heading` (Sora), `--font-sans` (Inter), `--font-mono` (Geist Mono) | `text-base`, `font-heading`, `font-sans`, `font-mono` |
| Layout | `--sidebar-width` (15rem), `--sidebar-width-recolhida` (3,5rem) | `w-sidebar`, `w-sidebar-recolhida` |

**Cores de gráfico.** Séries entram sempre na ordem `chart-1`, `chart-2`, `chart-3`, `chart-4` (a cor segue a entidade, nunca o ranking) e nunca se geram matizes novos: acima de 4 séries, agrupe em "Outros" ou separe em gráficos. Os valores foram validados com o `validate_palette` da skill `dataviz` (OKLab ΔE ≥ 8 sob protanopia/deuteranopia nos pares vizinhos, ≥ 15 em visão normal, contraste ≥ 3:1 contra o card, faixa de luminosidade do tema): claro `oklch(0.62 0.13 235)`, `(0.64 0.15 62)`, `(0.58 0.15 285)`, `(0.56 0.14 150)`; escuro com L entre 0,65 e 0,66. Funil usa os tokens `stage-*` (a etapa é a entidade). Série única = uma cor. Mapa de calor = `chart-1` em degraus de opacidade. Os gráficos não seguem a marca: têm tokens próprios e a paleta da marca não entra neles.

Para criar um token novo: declare em `tokens.css` nos **dois** temas, ligue em `globals.css` e documente aqui (nas §3 e 8.1).

### 8.2 Regras de uso

1. **Nunca valores hardcoded.** Sem `#hex`, `rgb()/hsl()`, classes arbitrárias de cor (`bg-[#...]`) nem paleta crua do Tailwind (`bg-blue-500`, `text-white`). Use as classes semânticas da tabela acima. O teste `src/design-system.test.ts` varre `src/**/*.{ts,tsx}` e quebra o build se isso ocorrer. A única exceção é o favicon (`src/app/icon.svg`, §2), que não é `.ts`/`.tsx` e vive fora da página.
2. **Componentes reutilizáveis em `frontend/src/components/ui`** (base shadcn/ui; adicione com `npx shadcn@latest add <componente>`). Se dois lugares precisam do mesmo elemento visual, ele vai para `ui`, não para a feature.
3. **Features em `frontend/src/features/*`** (ex.: `features/kanban`, `features/inbox`). Features compõem componentes de `ui` e não definem estilos próprios de cor, raio ou fonte.
4. **Layout estrutural** (shell, sidebar) fica em `frontend/src/components/layout`.
5. **Cor comunica estado ou assinatura, nunca decoração**: etapa do kanban usa `stage-*`; sucesso, atenção e erro usam `success`, `warning`, `danger`; marca e IA usam `brand` e `ia` (§3 e §6).
6. **Tema escuro** é a classe `dark` no `<html>`, controlada por `useTema`; nenhum componente ramifica por tema (`dark:` só em casos que os tokens não resolvem, e nunca com cor crua).
7. **Acessibilidade**: foco visível (`ring`), `aria-current="page"` na rota ativa, `aria-label` em landmarks, texto em pt-BR; símbolos decorativos `aria-hidden`.
8. **Texto da interface** em pt-BR, com acentos, na voz da §5; identificadores de código seguem as convenções do `CLAUDE.md`.

### 8.3 Componentes base (`frontend/src/components/ui`)

Vitrine viva em **`/design`** (seção "Marca" no topo, depois todos os componentes e estados; o botão no topo alterna tema claro/escuro usando `useTema`). Features importam só de `@/components/ui/...`.

| Componente | Arquivo | Notas |
|---|---|---|
| SimboloEquador, Logotipo, SeloEquaitor | `marca.tsx` | A marca (§2). `Logotipo` = um único `role="img"` "EquAItor"; `compacto` mostra só o símbolo |
| Button | `button.tsx` | variantes `default` (cor `primary` = marca), `secondary`, `outline`, `ghost`, `destructive`, `link`; tamanhos `xs` a `lg` e `icon*` |
| Input, Textarea | `input.tsx`, `textarea.tsx` | erro via `aria-invalid` (borda `danger`); sempre associar `<label htmlFor>` |
| Select | `select.tsx` | base-ui; `SelectTrigger` precisa de `aria-labelledby` ou `aria-label` |
| Card | `card.tsx` | `Card`, `CardHeader`, `CardTitle` (Sora), `CardDescription`, `CardContent`; `size="sm"` para listas densas |
| Badge | `badge.tsx` | variantes semânticas `success`, `warning`, `danger`, `ia`; `EtapaBadge etapa=...` (5 etapas, tokens `stage-*`); `DonoBadge dono="ia"` (símbolo âmbar + "IA", `bg-ia-muted`) ou `dono="vendedor"` (neutro, sem símbolo) |
| Avatar | `avatar.tsx` | `Avatar`, `AvatarFallback` (iniciais); tamanhos `sm`, `default`, `lg` |
| Dialog | `dialog.tsx` | foco entra no diálogo e volta ao gatilho; Esc fecha; `DialogFooter showCloseButton` |
| Sheet | `sheet.tsx` | painel lateral (`side`), mesmo contrato de acessibilidade do Dialog; é o menu do celular |
| Tabs | `tabs.tsx` | `role` tablist/tab/tabpanel; setas navegam |
| Table | `table.tsx` | tabela somente leitura |
| DataGrid | `data-grid.tsx` | tabela editável (base do onboarding): colunas tipadas, `onChange` por célula, erro por célula, adicionar/remover linha |
| Campo | `campo.tsx` | rótulo + controle + dica + erro; `children` recebe `{ id, aria-labelledby, aria-invalid, aria-describedby }` para espalhar no `Input`, `Textarea` ou `SelectTrigger` |
| SeletorCampo | `seletor-campo.tsx` | `Select` de lista fechada pronto para dentro de um `Campo`: `controle` (do `Campo`), `valor`, `itens` `{ value, label }[]`, `aoMudar(valor)` |
| Progresso | `progresso.tsx` | barra `role="progressbar"` com `atual`, `total`, `rotulo` (nome acessível) e o texto "N de M" |
| GrupoOpcoes | `grupo-opcoes.tsx` | opções em botões grandes; `modo="unica"` (radiogroup, setas movem foco e marcação) ou `"varias"` (checkboxes); `valor`/`onChange`, `desabilitado`, `somenteLeitura`, `erro`, e `campoTexto` na opção ("Outro: qual?") com `textos`/`onTextoChange`. Quebra linha a 390 px |
| CartaoPergunta | `cartao-pergunta.tsx` | cartão da pergunta: `titulo`, `dica`, `erro`, conteúdo; `children` pode ser função que recebe `aria-labelledby/-describedby/-invalid` para espalhar no `GrupoOpcoes` |
| ListaTextos | `lista-textos.tsx` | lista de textos curtos: um `Input` por item (`aria-label` "<rotulo> N"), botão "Remover <rotulo> N" e botão de adicionar (`rotuloAdicionar`); props `valor`/`onChange`, `max` (itens), `tamanhoMax` (caracteres), `placeholder`, `desabilitado`, `somenteLeitura` (esconde os botões). O foco vai para o item recém-adicionado; itens em branco ficam na lista (quem salva decide) |
| BlocoLeitura | `bloco-leitura.tsx` | texto longo só para conferir: `titulo` (h4) e `children` (string, quebras preservadas) em fonte mono sobre `bg-muted`; `role="region"` nomeada pelo título, `tabIndex=0` para rolar por teclado (`max-h-96`) |
| Toast | `toast.tsx` | `<Toaster />` no layout raiz; `useToast()` com `sucesso`, `aviso`, `erro`, `info`, `fechar` (pt-BR) |
| Skeleton | `skeleton.tsx` | `aria-hidden`; pulsa sobre `bg-muted` |
| PageHeader | `page-header.tsx` | cabeçalho padrão de página: `title` (h1), `description`, `children` (ações) |
| MessageBubble | `message-bubble.tsx` | balão de conversa: `lado` (`cliente`/`atendente`, quem escreveu), `origem` (`ia` = símbolo âmbar num chip `bg-card` no cabeçalho do balão; `pessoa` = sem símbolo), `tipo` (`texto`, `imagem`, `audio` com `<audio controls>`), `texto`, `midiaUrl`, `horario` (HH:mm pt-BR), `autor`, `erro`; `perspectiva` define quem está olhando (as mensagens dele ficam à direita e em `primary`; padrão `atendente` para a inbox, o simulador usa `cliente`) |
| EmptyState | `empty-state.tsx` | ícone decorativo, título (h3), descrição e ação |
| Chart | `chart.tsx` | base shadcn sobre recharts: `ChartContainer` (`config` {série: rótulo + token de cor}, `rotulo` vira `aria-label`, `altura`), `ChartTooltipContent`, `ChartLegendContent`; cor só por `var(--color-<série>)` |
| GraficoSerie, GraficoBarras | `graficos.tsx` | linha/área por dia (uma série = área; várias = linhas, legenda, lacuna em `null`, último valor rotulado) e barras horizontais com valor na ponta; teclado via `accessibilityLayer` |
| CartaoGrafico | `cartao-grafico.tsx` | moldura do gráfico: título (h3), descrição curta e `<details>` "Ver dados em tabela" (`tabela` {colunas, linhas}); `role="region"` nomeada |
| StatTile | `stat-tile.tsx` | KPI: `rotulo`, `valor` (`null` vira "—" + `dicaSemValor`), `variacao` {texto, tom `bom`/`ruim`/`neutro`, direcao, descricao para leitor de tela}; `null` = "Sem comparação"; `children` para um `Medidor` |
| Medidor | `medidor.tsx` | barra de proporção (`role="meter"`) sobre trilha neutra |
| MapaCalor | `mapa-calor.tsx` | grade linhas x colunas como `<table>` (valor em texto para leitor de tela, `title` com a descrição), 4 degraus de `chart-1` |

Infraestrutura de tema em `frontend/src/lib/`: `tema-base.ts` (puro: `temaInicial`, `aplicarTema`, `CHAVE_TEMA`, `SCRIPT_TEMA`) e `tema.ts` (`"use client"`: `useTema()` → `{ tema, alternar }`, reexporta a base).

### 8.4 Gráficos

Regras do método `dataviz`, já embutidas nos componentes: marcas finas (linha 2px, barra ≤ 24px com ponta de 4px arredondada, área a ~10%), grade só horizontal em hairline, legenda sempre que houver 2+ séries, valor rotulado só no último ponto/ponta da barra, texto em `foreground`/`muted-foreground` (nunca na cor da série), nunca dois eixos Y (duas grandezas = dois gráficos), cor de bom/ruim só nos indicadores (`success`/`danger`) e sempre com seta e texto. Todo gráfico tem título, descrição e tabela equivalente.

### 8.5 Etapas e donos

`@/lib/etapas` exporta `ETAPAS` (valor, rótulo pt-BR, token) na ordem do funil, espelhando `Etapa` do backend (`novo_contato`, `interesse_identificado`, `interesse_qualificado`, `com_o_vendedor`, `venda_fechada`). O ponto colorido do badge usa `--stage-*`; o texto fica em `foreground` para manter o contraste. Dono: `ia` (`bg-ia-muted`, símbolo âmbar, §6) e `vendedor` (`secondary`).

### 8.6 DataGrid

- `columns`: `{ key, header, type?: "text" | "number" | "select", options?, readOnly?, align?, widthClass? }[]`; `rows`: `Record<string, string | number | null>[]`.
- Controlado: o pai guarda `rows`. `onChange({ rowIndex, columnKey, value, row })` dispara a cada edição; coluna `number` aceita vírgula e entrega `number | null`.
- `errors`: `{ [linha]: { [coluna]: mensagem } }` (linha 0-based). `errosDeCelulas([{ linha, coluna, mensagem }])` monta o mapa a partir de erros da API. A célula recebe `aria-invalid` e `aria-describedby` apontando para a mensagem (cor `danger`).
- `onAddRow` e `onRemoveRow(rowIndex)` ligam os botões "Adicionar linha" e "Remover linha N"; sem os callbacks, os botões não aparecem.
- Cada campo tem rótulo acessível `"<Coluna>, linha <n>"`.
