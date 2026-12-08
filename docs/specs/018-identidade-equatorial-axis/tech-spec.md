# Tech-spec 018 — Identidade visual oficial "Equatorial Axis" no painel

- **Status:** aprovado em 2026-12-08
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M30 — Identidade Equatorial Axis`
- **Branch:** `milestone/m30-identidade-equatorial-axis`

## Resumo da solução
Só o `frontend/` e o `DESIGN.md` mudam. O painel já é todo ligado a tokens, então a troca acontece em quatro lugares: os valores em `tokens.css` (paleta nova, etapas e gráficos revalidados), o componente da marca (`marca.tsx`: símbolo, logotipo, linha do eixo e horizonte, a partir dos vetores oficiais em [`vetores/`](vetores/)), o tema padrão (`tema-base.ts`: escuro quando não há escolha salva) e as três superfícies que mostram a marca (shell, login e assinatura da IA). A barra lateral e o login ficam sempre em Deep Space por um **escopo escuro local** (a classe `dark` no próprio contêiner), sem tokens duplicados. No fim, a vitrine `/design` e o `DESIGN.md` são reescritos.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada | — |
| frontend: tokens e tema | paleta nova nos dois temas, tokens do gradiente (`--eixo-de`, `--eixo-ate`), etapas e gráficos revalidados, tema padrão escuro | `frontend/src/styles/tokens.css`, `frontend/src/app/globals.css`, `frontend/src/lib/tema-base.ts` |
| frontend: design system | símbolo e logotipo novos, `LinhaEixo`, `Horizonte`, favicon; selo e balão da IA | `frontend/src/components/ui/{marca,badge,message-bubble}.tsx`, `frontend/src/app/icon.svg` |
| frontend: layout e telas | shell e login em escopo escuro, descritor "Atendimento", frase do login | `frontend/src/components/layout/app-shell.tsx`, `frontend/src/features/auth/login-form.tsx`, `frontend/src/app/login/page.tsx` |
| docs | guia da marca reescrito | `DESIGN.md` |

## Contratos
Definidos aqui e criados na onda 1; as ondas 2 e 3 só consomem.

### Tokens (`tokens.css`, ligados em `globals.css`)
Valores em `oklch`, com o hex do manual em comentário. Nomes existentes não mudam (nenhuma classe some).

| Token | Claro (`:root`) | Escuro (`.dark`) | Papel |
|---|---|---|---|
| `--eixo-de`, `--eixo-ate` (novos) | Purple `#7C3AED`, Axis Cyan `#00D4FF` | iguais | Pontas do gradiente da marca. Classes `from-eixo-de to-eixo-ate` (com `bg-linear-to-r`) e `var(--eixo-de)` nos `<stop>` do SVG |
| `--brand` (= `--primary`, `--sidebar-primary`) | Purple `#7C3AED` | Axis Cyan `#00D4FF` | Ação principal |
| `--brand-foreground` | branco | Deep Space `#080D17` | Texto sobre a ação |
| `--ring` | roxo | ciano | Foco (≥ 3:1 contra o fundo do tema) |
| `--background` | Ice `#F6FAFC` | Deep Space `#080D17` | Fundo |
| `--card`, `--popover` | branco | um degrau acima do Deep Space (referência do protótipo: `#0F1624`) | Superfície |
| `--muted`, `--secondary`, `--accent`, `--border`, `--input` | neutros frios derivados do Ice | derivados do Deep Space (referência: `#162033`, borda `#232E45`) | Neutros |
| `--foreground` | Deep Space | Ice | Texto |
| `--muted-foreground` | Graphite escurecido até ≥ 4,5:1 sobre `card` e `muted` (referência: `#556072`) | Graphite `#8A94A6` clareado só se preciso para ≥ 4,5:1 sobre `card` | Texto de apoio |
| `--ia` | roxo escurecido (referência `#6D28D9`) | roxo clareado (referência `#A78BFA`) | Texto e borda do rótulo "IA" (≥ 4,5:1 sobre `card` e `ia-muted`) |
| `--ia-muted`, `--ia-foreground` | tinta roxa suave / texto | idem, escuro | Fundo do selo da IA |
| `--sidebar*` | — | Deep Space, texto Ice, `--sidebar-accent` um degrau acima | A barra vive sempre em escopo escuro; os valores de `:root` ficam iguais aos de `.dark` |
| `--stage-*`, `--chart-*` | revalidados (abaixo) | revalidados | Etapas e séries |
| `--success`, `--warning`, `--danger` | mantidos, salvo se a validação reprovar | idem | Estados |

**Validação da paleta** (mesmo método da spec 002, `validate_palette` da skill `dataviz`), nos dois temas:
- contraste ≥ 4,5:1: `brand` × `brand-foreground`, `foreground` × `background`/`card`, `muted-foreground` × `card`/`muted`, `ia` × `card`/`ia-muted`;
- ≥ 3:1: `ring` × `background`, cada `stage-*` e `chart-*` × `card`;
- ΔE OKLab ≥ 15 (visão normal) e ≥ 8 (protanopia/deuteranopia) entre cada um de `eixo-de`, `eixo-ate`, `ia` e cada `stage-*` e `chart-1..4`; e entre pares vizinhos de `stage-*` e de `chart-*`;
- `warning` × `ia` e `warning` × `stage-*` continuam separados (ΔE ≥ 15).
Hoje `stage-interesse-identificado`/`chart-1` (azul 235) colidem com o ciano e `stage-interesse-qualificado`/`chart-3` (violeta 285) com o roxo. O laranja/âmbar ficou livre (a IA não o usa mais) e é o primeiro candidato. O resultado (tabela de pares, claro e escuro) vai para `docs/specs/018-identidade-equatorial-axis/validacao-paleta.md`; a T6 copia para o `DESIGN.md`.

### Tema (`tema-base.ts`)
```ts
/** Escolha salva vale; sem escolha (ou valor inválido), escuro. */
export function temaInicial(salvo: string | null): Tema
```
`SCRIPT_TEMA` segue a mesma regra (sem `matchMedia`). `CONSULTA_ESCURO` sai se ninguém mais usar. `CHAVE_TEMA` não muda (quem já escolheu "claro" continua no claro).

### Escopo escuro local
Contêiner com a classe `dark` resolve todos os tokens para o tema escuro, qualquer que seja o tema da página (`.dark { ... }` em `tokens.css` e `@custom-variant dark (&:is(.dark *))`). Usado no `<aside>`, na barra superior do celular, no `SheetContent` do menu (é portal: a classe vai nele) e no `<main>` do login. Regra para o `DESIGN.md`: só shell e login usam; conteúdo de página nunca.

### Marca (`components/ui/marca.tsx`)
```tsx
type TomSimbolo = "marca" | "atual"   // "marca" = gradiente do eixo; "atual" = currentColor (uma cor só)
<SimboloEquador tamanho="xs|sm|md|lg" tom titulo className />   // anel cortado pela lente
<Logotipo compacto tamanho="sm|md|lg" descritor="Atendimento" className />
<LinhaEixo className />      // fio em gradiente, decorativo (aria-hidden)
<Horizonte className />      // arco em gradiente, decorativo (aria-hidden)
<SeloEquaitor />             // mantido
```
- O tom `"ia"` deixa de existir: a IA usa o símbolo no tom `"marca"` mais o texto "IA". T5 troca os três usos.
- Desenho: os caminhos de [`vetores/logo_horizontal_light.svg`](vetores/logo_horizontal_light.svg) (símbolo e letras em curvas). Letras "Equ" e "tor" em `currentColor` (`text-foreground`), "AI" e símbolo com `fill="url(#<id>)"`. O `id` do gradiente vem de `useId()` (vários símbolos na mesma tela não podem dividir um `id`). Os `<stop>` usam `style={{ stopColor: "var(--eixo-de)" }}` e `var(--eixo-ate)`: nenhum hex em `.tsx` (o `design-system.test.ts` continua valendo).
- `xs` (16 px): mesma geometria; se a lente sumir, engrossar o anel só nesse tamanho.
- `descritor`: texto pequeno em caixa alta sob o nome (`text-muted-foreground`), fora do `aria-label` do logo; some no `compacto`.
- Acessibilidade igual à de hoje: um único `role="img"` "EquAItor"; símbolo solto `aria-hidden` salvo com `titulo`.
- Favicon `app/icon.svg`: o conteúdo de [`vetores/app_icon.svg`](vetores/app_icon.svg) (quadrado Deep Space arredondado + símbolo em gradiente), com hex literais (única exceção, como hoje) e sem `prefers-color-scheme`.

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Sem tema salvo, abre escuro | `frontend/src/lib/tema.test.ts` (`temaInicial(null)` = escuro, valor inválido = escuro; `SCRIPT_TEMA` executado num documento sem storage liga `dark`) | unit |
| Quem escolheu claro continua claro | `tema.test.ts` (`temaInicial("claro")`; `SCRIPT_TEMA` com a chave "claro") | unit |
| Barra lateral e login em Deep Space, com o logo novo | `app-shell.test.tsx` (aside, barra do celular e sheet com a classe `dark`); `login-form.test.tsx` / teste da página (contêiner `dark`); `marca.test.tsx` (símbolo com dois caminhos do anel e a lente, gradiente com `id` único por instância, "AI" com o gradiente) | componente |
| Topo da barra: "EquAItor", "Atendimento" e o nome da loja | `app-shell.test.tsx` | componente |
| Login com "Inteligência no seu eixo." e horizonte, cabendo em 390 px | `login-form.test.tsx` (frase nova, frase antiga ausente, `Horizonte` decorativo presente); 390 px conferido na integração, no navegador | componente + manual |
| Botão principal ciano/roxo com contraste ≥ 4,5:1 | `tokens.test.ts`: converte `oklch` → sRGB e calcula o contraste WCAG de `brand` × `brand-foreground`, `foreground` × `background`, `muted-foreground` × `card`, `ia` × `card` nos dois temas; `primary` aponta para `brand` | unit |
| IA com símbolo em gradiente e "IA", sem âmbar | `badge.test.tsx`, `message-bubble.test.tsx` (símbolo no tom `marca`, texto "IA"); `tokens.test.ts` (matiz de `--ia` na faixa do roxo, não do âmbar); `painel-ficha.test.tsx` | componente + unit |
| Etapas e gráficos não se confundem com a marca | `tokens.test.ts`: ΔE OKLab ≥ 15 entre `eixo-de`/`eixo-ate`/`ia` e cada `stage-*` e `chart-1..4`, nos dois temas (a parte de daltonismo fica na tabela de `validacao-paleta.md`) | unit + validação registrada |
| Ícone da aba é o símbolo novo | `frontend/src/app/titulos.test.ts` ou `marca.test.tsx`: `icon.svg` contém o caminho do símbolo e o fundo Deep Space | unit |
| Vitrine `/design` mostra a marca nova | `design-page.test.tsx` (seção Marca com logo, símbolo, cores novas, linha do eixo e horizonte) | componente |
| `DESIGN.md` descreve a identidade nova | teste novo `frontend/src/design-md.test.ts`: o arquivo cita Deep Space, Axis Cyan e "escopo escuro" e não contém "âmbar" nem "azul-petróleo" | unit |
| Fluxos e textos não mudam | a suíte existente do frontend continua verde sem editar asserções de comportamento (só as que citam âmbar, `tom="ia"` ou a frase antiga do login) | regressão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Tokens da paleta oficial, etapas e gráficos revalidados e tema padrão escuro | 1 | — | `frontend/src/styles/tokens.css`, `frontend/src/styles/tokens.test.ts`, `frontend/src/app/globals.css`, `frontend/src/lib/tema-base.ts`, `frontend/src/lib/tema.ts`, `frontend/src/lib/tema.test.ts`, `docs/specs/018-identidade-equatorial-axis/validacao-paleta.md` | #336 |
| T2 | Símbolo, logotipo, linha do eixo, horizonte e favicon | 1 | — | `frontend/src/components/ui/marca.tsx`, `frontend/src/components/ui/marca.test.tsx`, `frontend/src/app/icon.svg`, `frontend/src/app/titulos.test.ts` (asserção do favicon) | #337 |
| T3 | Shell em Deep Space com o descritor "Atendimento" | 2 | T1, T2 | `frontend/src/components/layout/app-shell.tsx`, `frontend/src/components/layout/app-shell.test.tsx` | #338 |
| T4 | Login em Deep Space com horizonte e a assinatura da marca | 2 | T1, T2 | `frontend/src/features/auth/login-form.tsx`, `frontend/src/features/auth/login-form.test.tsx`, `frontend/src/app/login/page.tsx` | #339 |
| T5 | Assinatura da IA em gradiente | 2 | T1, T2 | `frontend/src/components/ui/badge.tsx`, `badge.test.tsx`, `message-bubble.tsx`, `message-bubble.test.tsx`, `frontend/src/features/inbox/painel-ficha.tsx`, `painel-ficha.test.tsx`, `frontend/src/features/inbox/inbox.test.tsx`, `frontend/src/features/qualidade/detalhe-violacao.tsx` | #340 |
| T6 | Vitrine da marca e `DESIGN.md` reescrito | 3 | T3, T4, T5 | `DESIGN.md`, `frontend/src/app/design/vitrine.tsx`, `frontend/src/app/design/design-page.test.tsx`, `frontend/src/design-md.test.ts` (novo) | #341 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém · `frontend/package.json`: ninguém (sem dependência nova).

Entre T1 e T2 (onda 1) o contrato é só o nome das variáveis `--eixo-de`/`--eixo-ate`, fixado acima: T2 não precisa do arquivo de T1 para os testes (jsdom não resolve CSS). T2 mantém o tom `"ia"` aceito como sinônimo de `"marca"` até a T5 remover os usos; a T5 apaga o sinônimo.

## Riscos e decisões
- A validação pode não fechar com cinco etapas distintas ao lado de roxo e ciano → T1 pode mexer em qualquer `stage-*`/`chart-*` e, se ainda assim faltar, relaxa só o par menos vizinho no funil e registra em `validacao-paleta.md`; o orquestrador leva ao dono antes do merge.
- No tema escuro, barra lateral e conteúdo têm o mesmo fundo (Deep Space) → a separação é a borda `sidebar-border`; conferir no navegador na integração.
- Componentes dentro do escopo escuro que usam portal (tooltip, select) abrem fora dele → no shell só o `Sheet` é portal e recebe a classe; o login não tem portal.
- O wordmark oficial é desenho em curvas, não fonte → o logotipo passa a ser SVG; tamanhos `sm`/`md`/`lg` viram alturas. Motivo: fidelidade à marca; Sora segue nos títulos.
- Os vetores são uma reconstrução da referência (aviso do manual) → se a marca for redesenhada, só `marca.tsx` e `icon.svg` mudam.
- Gradiente e fundo escuro eram proibidos no `DESIGN.md` da spec 002 → decisão do dono (2026-12-08) substitui; a regra nova é "gradiente só em marca e IA".
- `docs/painel.md` e `docs/apps/frontend.md` citam o âmbar → ficam com o agente `doc-sync-onboarding` na `/executar`.

## Fora do escopo técnico
- Qualquer mudança de rota, componente de feature ou texto fora dos listados.
- Animação do símbolo (carregamento), pattern do símbolo em fundos e barra inferior no celular.
- Backend, CI e deploy (nada implantável além do frontend).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
| 2026-12-08 | Integração da onda 1: `titulos.test.ts` entra na posse da T2 (conferia o desenho antigo do favicon). `--sidebar-primary` e os demais `var(--x)` de `:root` são redeclarados em `.dark` com valor próprio, porque um `var()` herdado já chega resolvido dentro do escopo escuro local. Etapas e gráficos do escuro com L ≤ 0,67 (faixa do `validate_palette`). Três testes de tema (shell e vitrine) passaram a partir do padrão escuro. |
| 2026-12-08 | Integração da onda 2: o escopo escuro do login fica no `<main>` dentro do `LoginForm` (o `page.tsx` só tem o `Suspense`); o arco do horizonte é mais largo que a tela e deslocado para baixo, para não cruzar o formulário em telas largas; a T5 também trocou a amostra `tom="ia"` da vitrine; o sinônimo `"ia"` saiu de `marca.tsx`. |
| 2026-12-08 | Implementada (M30). Onda 3: as tabelas completas da validação ficaram numa parte 9 do `DESIGN.md` (a §3 guarda critérios e decisões); `design-md.test.ts` compara linha a linha com `validacao-paleta.md`. Shell, login, Kanban nos dois temas, barra recolhida e vitrine conferidos no navegador. |
