# Tech-spec 040 — Identidade visual revisada pelo designer

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-276)
- **Branch:** `task/040-identidade-revisada`

## Resumo da solução
Só frontend e docs. Quatro partes independentes na base: a paleta nova em `tokens.css` (revalidada com o mesmo teste da spec 018), a Axiforma local via `next/font/local` no lugar de Sora e Inter, e o símbolo/logotipo novos em `marca.tsx` e `icon.svg` (a partir da reconstrução em `vetores/`; os SVGs do designer entram depois). Depois, uma subtarefa troca a frase da marca e o ® nas telas, atualiza a vitrine `/design` e reescreve o `DESIGN.md`. A estrutura dos componentes da marca, o escopo escuro local, as regras do gradiente e a assinatura da IA da spec 018 não mudam.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada | — |
| frontend: tokens | paleta nova nos dois temas; superfícies neutras (sem matiz azul); etapas e gráficos revalidados | `frontend/src/styles/tokens.css`, `frontend/src/styles/tokens.test.ts` |
| frontend: fonte | Axiforma local (4 pesos) em `--font-sans` e `--font-heading`; Geist Mono mantida | `frontend/src/app/fonts/*.woff2`, `frontend/src/app/layout.tsx`, `frontend/src/app/globals.css` |
| frontend: marca | símbolo e logotipo novos, prop `registro` (®), favicon | `frontend/src/components/ui/marca.tsx`, `frontend/src/app/icon.svg` |
| frontend: telas | frase nova, ® no login e no topo da landing, vitrine | `login-form.tsx`, `landing.tsx`, `app/design/vitrine.tsx` |
| docs | `DESIGN.md` §1–4 e §9 | `DESIGN.md` |

## Contratos

### Paleta (alvos; T1 converte para `oklch` e ajusta só o necessário para passar na validação)
| Token | Claro (`:root`) | Escuro (`.dark`) |
|---|---|---|
| `--eixo-de` | Purple `#7C3AED` (igual) | igual |
| `--eixo-ate` | Axis Cyan **`#00DAFF`** | igual |
| `--brand` | Purple `#7C3AED` | Axis Cyan `#00DAFF` |
| `--brand-foreground` | branco | Preto `#0C0C0C` |
| `--background` | Claro **`#EBEEF2`** | Preto **`#0C0C0C`** |
| `--foreground` | Preto `#0C0C0C` | Claro `#EBEEF2` |
| `--card`, `--popover` | branco | um degrau acima do preto (referência `#161616`) |
| `--muted`, `--secondary`, `--accent` | neutros derivados do `#EBEEF2` (sem matiz azul forte) | cinzas neutros (referência `#1E1E1E`) |
| `--border`, `--input` | derivado do `#EBEEF2` (referência `#D9DDE3`) | referência `#2C2C2C` |
| `--muted-foreground` | cinza neutro ≥ 4,5:1 sobre `card` e `muted` (referência `#5B6068`) | cinza neutro ≥ 4,5:1 sobre `card` e `muted` (referência `#9CA0A8`) |
| `--sidebar*` | iguais ao escuro (a barra vive sempre em escopo escuro) | Preto `#0C0C0C`, borda e accent neutros |
| `--ia`, `--ia-muted`, `--ia-foreground` | mantidos; reajustar só se o contraste sobre os fundos novos reprovar | idem |
| `--stage-*`, `--chart-*`, `--success`, `--warning`, `--danger` | mantidos; reajustar só se a validação reprovar | idem |

Critérios de validação: os mesmos da spec 018 (DESIGN.md §3, "Validação"), já codificados em `tokens.test.ts`. A tabela par a par vai para `docs/specs/040-identidade-revisada/validacao-paleta.md`.

### Fonte
- Arquivos: `docs/specs/040-identidade-revisada/fontes/axiforma-{regular,medium,semibold,bold}.woff2` (convertidos dos .otf do Drive), copiados para `frontend/src/app/fonts/`.
- `layout.tsx`: `const axiforma = localFont({ src: [...4 pesos 400/500/600/700], variable: "--font-axiforma", display: "swap" })`; sai `Inter` e `Sora` de `next/font/google`; `Geist_Mono` fica.
- `globals.css`: `--font-sans: var(--font-axiforma)` e `--font-heading: var(--font-axiforma)`. A classe `font-heading` continua nos títulos (o nome do token não muda; só a família).

### Marca (`marca.tsx`)
- **Fonte dos desenhos**: `docs/specs/040-identidade-revisada/vetores/` (`simbolo.svg`, `logotipo.svg`, `logotipo-registro.svg`), reconstruídos dos PNGs por `gerar.py` (ver o README da pasta). São provisórios: quando o designer mandar os SVGs, só os caminhos mudam.
- Mesma API pública (`Logotipo`, `SimboloEquador`, `LinhaEixo`, `Horizonte`, `ArteEixo`, `SeloEquaitor`), mesmos tons; os caminhos vêm de `vetores/` (no logotipo, as letras em `currentColor` e o "AI" em gradiente, como nos arquivos). Gradiente continua lendo `--eixo-de`/`--eixo-ate` com `useId()`.
- Tamanhos do `Logotipo` (desvio na revisão do PR #478): o símbolo novo é ~2,1× mais largo que alto e, nas alturas antigas, o `md` media ~241 px e era cortado na barra aberta (208 px úteis). O símbolo passa a ser mais baixo que as letras: letras 24/28/40 px e símbolo 16/20/28 px (`sm`/`md`/`lg`); `larguraLogotipoPx` confere a largura no teste.
- Prop nova: `<Logotipo registro />` (padrão `false`) desenha o ® depois do nome; ignorada no `compacto` e no `tamanho="sm"`. O ® fica fora do nome acessível (continua "EquAItor").
- `icon.svg`: símbolo novo, gradiente `#7C3AED` → `#00DAFF`, fundo `#0C0C0C` (único lugar com hex literal, como na spec 018).

### Textos
- Frase da marca: "Inteligência de negócio através de IA." (login, fecho da landing, vitrine). A frase antiga sai de todo lugar.
- Nomes da paleta na vitrine e no `DESIGN.md`: Purple, Axis Cyan, Preto, Claro. "Deep Space", "Graphite" e "Ice" deixam de ser vigentes (podem aparecer só no histórico).

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Escuro com fundo `#0C0C0C` e superfícies neutras | `tokens.test.ts`: `--background` escuro ≈ `#0C0C0C` (ΔE < 1); croma OKLab de `background`, `card`, `muted`, `border` do escuro < 0,01 | unit |
| Claro com fundo `#EBEEF2` | `tokens.test.ts`: `--background` claro ≈ `#EBEEF2` | unit |
| Botão principal ≥ 4,5:1 e ciano `#00DAFF` | `tokens.test.ts` (pares de contraste existentes; `--eixo-ate` e `--brand` escuro ≈ `#00DAFF`) | unit |
| Contrastes e separações da spec 018 passam | `tokens.test.ts` (suíte existente, sem relaxar limites) + `validacao-paleta.md` | unit + validação registrada |
| Axiforma em títulos e texto; mono nos números | `layout.test.ts` (mock de `next/font/local`: variável `--font-axiforma` no `<html>`, Geist Mono mantida, sem Sora/Inter); teste de `globals.css` (`--font-sans` e `--font-heading` = `var(--font-axiforma)`); `titulos-sora.test.tsx` renomeado para `titulos-fonte.test.tsx` | unit + componente |
| Login e landing com logo com ® e a frase nova | `login-form.test.tsx`, `landing.test.tsx` (frase nova presente, antiga ausente, `registro` no logo); `marca.test.tsx` (® com `registro`, sem ® no `sm`, no `compacto` e por padrão; nome acessível sem ®) | componente |
| Barra lateral sem ®, com "Atendimento" | `app-shell.test.tsx` (sem ® no aside) | componente |
| Selo e balão da IA com o símbolo novo | `marca.test.tsx` (caminhos do símbolo novo); `badge.test.tsx` e `message-bubble.test.tsx` seguem verdes | componente + regressão |
| Ícone da aba novo sobre `#0C0C0C` | `marca.test.tsx` (`icon.svg` com `fill="#0C0C0C"` e `#00DAFF` no gradiente) | unit |
| Vitrine com paleta, fonte, logo e frase novos | `design-page.test.tsx` | componente |
| `DESIGN.md` descreve a identidade revisada | `design-md.test.ts` (cita Axiforma, `#0C0C0C`, `#EBEEF2`, `#00DAFF`, a frase nova e lê `docs/specs/040-…/validacao-paleta.md`; não cita Sora, Inter, nem a frase antiga) | unit |
| Fluxos e textos não mudam | suíte do frontend verde, alterando só asserções de marca, fonte e frase | regressão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Paleta revisada nos dois temas e revalidação | 1 | — | `frontend/src/styles/tokens.css`, `frontend/src/styles/tokens.test.ts`, `docs/specs/040-identidade-revisada/validacao-paleta.md` (novo) | EQ-277 |
| T2 | Axiforma local em títulos e texto | 1 | — | `frontend/src/app/fonts/*` (novo), `frontend/src/app/layout.tsx`, `frontend/src/app/layout.test.ts`, `frontend/src/app/globals.css`, `frontend/src/components/ui/titulos-sora.test.tsx` → `titulos-fonte.test.tsx` | EQ-278 |
| T3 | Símbolo e logotipo novos, ® e favicon (a partir de `vetores/`) | 1 | — | `frontend/src/components/ui/marca.tsx`, `frontend/src/components/ui/marca.test.tsx`, `frontend/src/app/icon.svg` | EQ-279 |
| T4 | Frase da marca e ® nas telas, vitrine e `DESIGN.md` | 2 | T1, T2, T3 | `frontend/src/features/auth/login-form.tsx`, `login-form.test.tsx`, `frontend/src/app/login/page.tsx` (comentário), `frontend/src/features/landing/landing.tsx`, `frontend/src/features/landing/__tests__/landing.test.tsx`, `frontend/src/components/layout/app-shell.tsx` e `app-shell.test.tsx` (comentários e asserção do ®), `frontend/src/app/design/vitrine.tsx`, `frontend/src/app/design/design-page.test.tsx`, `frontend/src/design-md.test.ts`, `DESIGN.md` | EQ-280 |

**Arquivos compartilhados e dono por onda:** `package.json`/lock: ninguém (`next/font/local` já vem com o Next). Sem migrations nem OpenAPI.

## Riscos e decisões
- **Licença Web da Axiforma** → o dono autorizou usar os arquivos do Drive e providencia a licença depois (2026-12-15). Os .woff2 ficam no repositório privado; quando a licença chegar, nada muda no código.
- **SVGs do designer** → decisão do dono (2026-12-15): não esperar. T3 usa a reconstrução de `vetores/` (diferenças de 1 px nas bordas, nas pontas do "E" e do "u" e na direção do gradiente). A troca pelos originais é a EQ-285, quando chegarem.
- **Preto neutro tira o matiz frio das superfícies** → os pares com pouca folga na spec 018 (`ia` × `stage-com-vendedor` no escuro, `ia` × `stage-interesse-qualificado` no claro) podem reprovar. Decisão: ajustar primeiro a luminosidade da etapa/série, sem mudar o matiz; registrar em `validacao-paleta.md`.
- **Axiforma no texto denso** (14 px) → é geométrica e mais larga que a Inter; linhas de tabela e cards podem quebrar. Mitigação: na integração, conferir no navegador inbox, kanban e DataGrid em 1280 e 390 px; ajuste de entrelinha/tamanho só por token (`--font-size-base`, `--line-height-base`), nunca por tela.
- Pesos: só 400, 500, 600 e 700 (os que o painel usa); itálico não entra.

## Fora do escopo técnico
- Padrão (pattern) de logo.
- Subset de caracteres da fonte (otimização de tamanho) — os 4 arquivos somam ~210 KB.
- Renomear tokens (`--font-heading`, `--eixo-*`, `--brand`).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | T3 sem pré-requisito: usa o logo reconstruído em `vetores/` |
| 2026-12-15 | Implementada (EQ-277 a EQ-280) |
| 2026-12-15 | Revisão do PR #478: tamanhos do `Logotipo` (símbolo mais baixo que as letras) para caber na barra aberta |
