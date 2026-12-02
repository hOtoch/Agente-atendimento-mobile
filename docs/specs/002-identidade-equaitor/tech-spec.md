# Tech-spec 002 — Identidade visual EquAItor

- **Status:** aprovado em 2026-12-01
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M15 — Identidade visual EquAItor`
- **Branch:** `milestone/m15-identidade-equaitor`

## Resumo da solução
A marca entra pela base do design system: tokens novos (`brand`, `ia`), fontes Sora + Inter e componentes de marca (`SimboloEquador`, `Logotipo`) em `components/ui`. Sobre essa base, o shell ganha logo, barra recolhível, menu para celular e troca de tema. A assinatura da IA passa a valer no `DonoBadge`, nos balões e no resumo do handoff, e o login e o chat público ganham a marca. Também entra um título "<Página> · EquAItor" por rota. O backend só ganha `GET /webchat/{loja_id}` para o chat público saber o nome da loja. Por fim, o `DESIGN.md` é reescrito como guia de marca e a vitrine `/design` ganha a seção de marca.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | — | — |
| application | `RepositorioLojas.obter_nome(loja_id) -> str \| None` (porta) | `backend/app/application/config/portas.py` |
| adapters / infra | implementação SQL de `obter_nome`; rota pública `GET /webchat/{loja_id}` | `backend/app/adapters/outbound/db/config.py`, `backend/app/adapters/inbound/http/webchat.py` |
| frontend | tokens e fontes da marca; `marca.tsx`; favicon; shell (recolher, celular, tema); login; chat público; assinatura da IA; títulos por rota; vitrine | `frontend/src/...` (posse por tarefa abaixo) |
| agente / prompt | nada muda | — |

## Contratos
Criados na onda 1 e usados nas seguintes.

**Tokens (`frontend/src/styles/tokens.css`, nos dois temas) e classes Tailwind (`globals.css`)**
| Token | Uso | Classe |
|---|---|---|
| `--brand`, `--brand-foreground` | azul-petróleo da marca (ponto de partida claro `oklch(0.40 0.09 220)`); `--primary` passa a apontar para `--brand` | `bg-brand`, `text-brand`, `text-brand-foreground` |
| `--ia`, `--ia-foreground`, `--ia-muted` | âmbar da IA (ponto de partida `oklch(0.75 0.16 70)`); `--ia-muted` é um fundo suave para realce discreto | `text-ia`, `fill-ia`, `bg-ia-muted` |
| `--font-heading` | Sora (títulos, marca) | `font-heading` |
| `--font-sans` | Inter (texto) | `font-sans` |
| `--font-mono` | Geist Mono (mantida) | `font-mono` |
| `--sidebar-width-recolhida` | largura da barra só com ícones (3.5rem) | `w-sidebar-recolhida` |

Regras de cor (validadas com o `validate_palette` da skill `dataviz`, nos dois temas):
- `--ia` com ΔE OKLab ≥ 15 em visão normal e ≥ 8 sob protanopia/deuteranopia contra `--warning` e `--stage-com-vendedor`. Se não passar, ajusta-se primeiro o matiz de `--warning`/`--stage-com-vendedor` (e não o âmbar da IA). Os valores finais e o motivo ficam no `DESIGN.md`.
- `--brand` e `--primary-foreground` com contraste ≥ 4,5:1; `--ia` (como símbolo e texto grande) ≥ 3:1 contra `--card` e `--background`.
- `chart-*` não muda, a menos que a validação acima force algo (aí o `DESIGN.md` é atualizado).

**Componentes de marca (`frontend/src/components/ui/marca.tsx`)**
```tsx
// Globo cortado pelo equador. Decorativo por padrão (aria-hidden); com `titulo`, vira role="img" + <title>.
export function SimboloEquador(props: { tamanho?: "xs" | "sm" | "md" | "lg"; tom?: "marca" | "ia" | "atual"; titulo?: string; className?: string }): JSX.Element
// Símbolo + "EquAItor" (o "AI" em destaque). `compacto` = só o símbolo, mantendo o nome acessível "EquAItor".
export function Logotipo(props: { compacto?: boolean; tamanho?: "sm" | "md" | "lg"; className?: string }): JSX.Element
// Selo "feito com EquAItor" (chat público).
export function SeloEquaitor(props: { className?: string }): JSX.Element
```
SVG inline com `currentColor` e classes de token: nada de cor fixa, e o teste `design-system.test.ts` continua valendo.

**Tema (`frontend/src/lib/tema-base.ts`: parte pura, importada pelo layout de servidor; `frontend/src/lib/tema.ts`: "use client", `useTema` e reexporta a base)**
```ts
export type Tema = "claro" | "escuro"
export const CHAVE_TEMA = "equaitor:tema"           // localStorage; ausente = segue o sistema
export function temaInicial(salvo: string | null, sistemaEscuro: boolean): Tema
export function aplicarTema(tema: Tema): void        // classe .dark no <html>
export function useTema(): { tema: Tema; alternar: () => void }  // try/catch em todo acesso ao storage
export const SCRIPT_TEMA: string                     // script inline do <head>, evita piscar o tema errado
```
Barra recolhida: `localStorage["equaitor:barra-recolhida"] = "1"`.

**API (backend → cliente TS)**
- `GET /webchat/{loja_id}` (pública, como as demais rotas do webchat) → `200 { "nome": "Power" }` (`LojaPublicaSchema`), `404` no formato uniforme de erros quando a loja não existe. Devolve só o nome, nada além disso.

**Títulos**: `metadata.title = { template: "%s · EquAItor", default: "EquAItor" }` no layout raiz. Cada rota do painel ganha um `layout.tsx` de servidor só com `metadata.title` ("Kanban", "Conversas"...), porque as páginas são `"use client"`.

## Dados e migrations
Nenhuma. `obter_nome` lê a coluna `lojas.nome`, que já existe.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Logo EquAItor na barra + nome da loja | `frontend/src/components/layout/app-shell.test.tsx` (logo com nome acessível "EquAItor", loja logada) | componente |
| Título "<Página> · EquAItor" e favicon | `frontend/src/app/titulos.test.ts` (template do layout raiz e `metadata.title` de cada rota do menu); existência de `src/app/icon.svg` | unit |
| Login com logo e frase, sem rolagem em 390 px | `frontend/src/features/auth/login-form.test.tsx` (logo e frase); verificação visual em 390 px no Playwright (roteiro do PR) | componente + manual |
| Tema segue o sistema, botão troca e lembra | `frontend/src/lib/tema.test.ts` (`temaInicial` em 4 combinações, storage bloqueado); `app-shell.test.tsx` (botão alterna a classe `dark` e grava a chave) | unit + componente |
| Barra recolhe e lembra | `app-shell.test.tsx` (recolher → itens só com `aria-label`/tooltip; persiste) | componente |
| Menu no celular abre/fecha ao navegar | `app-shell.test.tsx` (botão "Abrir menu" abre o `Sheet`; clicar em item fecha) | componente |
| Assinatura da IA (kanban, inbox, handoff) | `frontend/src/components/ui/badge.test.tsx` (`DonoBadge ia` tem o símbolo `text-ia`; `vendedor` não); `message-bubble.test.tsx` (`origem="ia"` mostra o símbolo); `features/inbox/*.test.tsx` (resumo do handoff marcado) | componente |
| Chat público com nome da loja e selo | `backend/tests/integration/test_webchat_api.py` (200 com nome, 404); `frontend/src/features/simulador/chat-web.test.tsx` (título = nome da loja, selo presente, nome ausente → "Atendimento da loja") | integration + componente |
| Vitrine com seção de marca | `frontend/src/app/design/design-page.test.tsx` (seção "Marca": logo, variações, paletas, tipografia, assinatura da IA) | componente |
| Paleta validada, nada de cor fixa | `frontend/src/styles/tokens.test.ts` (tokens novos nos dois temas, `--primary` = `--brand`); `design-system.test.ts`; saída do `validate_palette` no corpo do commit da T1 | unit |
| DESIGN.md como guia | revisão do revisor contra a lista de seções da T7 | revisão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Tokens, fontes e título base da marca | 1 | — | `frontend/src/styles/tokens.css`, `frontend/src/styles/tokens.test.ts`, `frontend/src/app/globals.css`, `frontend/src/app/layout.tsx`, `frontend/src/app/layout.test.ts` (novo) | #133 |
| T2 | Símbolo, logotipo e favicon EquAItor | 1 | — | `frontend/src/components/ui/marca.tsx`, `frontend/src/components/ui/marca.test.tsx`, `frontend/src/app/icon.svg`, `frontend/src/app/favicon.ico` (remover), `frontend/public/*.svg` (remover os do Next) | #134 |
| T3 | Rota pública com o nome da loja para o chat | 1 | — | `backend/app/application/config/portas.py`, `backend/app/adapters/outbound/db/config.py`, `backend/app/adapters/inbound/http/webchat.py`, testes do backend correspondentes, `frontend/src/lib/api/openapi.json`, `frontend/src/lib/api/schema.d.ts` | #135 |
| T4 | Shell EquAItor: logo, barra recolhível, menu no celular e tema | 2 | T1, T2 | `frontend/src/components/layout/*`, `frontend/src/lib/tema.ts`, `frontend/src/lib/tema.test.ts`, `frontend/src/app/layout.tsx` (só o `SCRIPT_TEMA` no `<head>` e `suppressHydrationWarning`) | #136 |
| T5 | Login, chat público e títulos por rota | 2 | T1, T2, T3 | `frontend/src/features/auth/login-form.tsx` (+ teste), `frontend/src/app/login/page.tsx`, `frontend/src/features/simulador/{chat-web,api}.tsx\|ts` (+ testes), `frontend/src/app/*/layout.tsx` (novos, um por rota do painel), `frontend/src/app/chat/[loja]/page.tsx`, `frontend/src/app/titulos.test.ts` | #137 |
| T6 | Assinatura visual da IA | 2 | T1, T2 | `frontend/src/components/ui/badge.tsx`, `frontend/src/components/ui/message-bubble.tsx` (+ testes), `frontend/src/features/inbox/{conversa,painel-ficha,inbox}.tsx` (+ testes) | #138 |
| T7 | Vitrine da marca e DESIGN.md como guia | 3 | T4, T5, T6 | `DESIGN.md`, `frontend/src/app/design/vitrine.tsx`, `frontend/src/app/design/design-page.test.tsx` | #139 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T3 (onda 1) · `frontend/package.json`: ninguém (fontes vêm do `next/font/google`, sem dependência nova) · `frontend/src/app/layout.tsx`: T1 (onda 1), T4 (onda 2).

**Conteúdo mínimo do `DESIGN.md` (T7)**, em ordem:
1. Marca (conceito do equador, nome e grafia, o que a marca é e não é).
2. Logo: variações (completo, compacto, selo), respiro mínimo (altura do símbolo), tamanho mínimo (16 px), fundos permitidos e cinco "não faça" (esticar, recolorir fora dos tokens, girar, contornar, usar o âmbar no logo inteiro).
3. Cor: paleta da marca (`brand`, `ia`) separada da paleta funcional (estados, etapas, gráficos), valores dos dois temas, resultado da validação e a regra de que cor de marca nunca indica estado.
4. Tipografia: Sora/Inter/Geist Mono, escala e quando usar cada uma.
5. Voz e tom: princípios e uma tabela "em vez de / escreva" com pelo menos 6 exemplos do próprio painel.
6. Assinatura da IA: onde aparece, como (símbolo âmbar + "IA") e onde não aparece (no que é do vendedor, ou como fundo de alerta).
7. Layout e navegação: barra (aberta, recolhida, celular), cabeçalho de página, larguras de referência (390 px, 1280 px).
8. As seções atuais (tokens, regras de uso, componentes, gráficos, etapas, DataGrid), atualizadas com os tokens e componentes novos.

## Riscos e decisões
- Âmbar da IA se confunde com aviso e etapa "com o vendedor" → validação obrigatória na T1 com prioridade de mudar aviso/etapa; o âmbar só aparece como símbolo ou realce pequeno, nunca como fundo de alerta.
- Tema piscando (abre claro e muda para escuro) → script inline no `<head>` antes da pintura (`SCRIPT_TEMA`); `suppressHydrationWarning` no `<html>`.
- `next/font/google` precisa de rede no build → o CI e a VPS já baixam a Geist do mesmo jeito; nada muda no deploy.
- Telas que dependem do azul atual (gráficos, foco) mudam de tom → `ring` segue a `brand`; gráficos têm tokens próprios e não mudam.
- Decisão: favicon pelo arquivo `src/app/icon.svg` (convenção do App Router), sem tocar `metadata.icons`. Motivo: um arquivo só e nada de rota.
- Decisão: rota pública `GET /webchat/{loja_id}` em vez de incluir o nome na criação da sessão. Motivo: o cabeçalho aparece antes da primeira mensagem, e a rota é cacheável.
- Next 16 tem mudanças incompatíveis (`frontend/AGENTS.md`): os operários consultam `node_modules/next/dist/docs/` para `metadata`, `icon.svg` e `next/font`.

## Fora do escopo técnico
- Personalização de marca por loja (tabela/config de tema por loja).
- Renomear pacotes, repositório, `metadata` do backend, título do OpenAPI.
- Mudanças de UX internas do kanban, inbox, onboarding, desempenho e configurações além de herdar tokens, fontes e assinatura da IA.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-01 | Rascunho inicial |
| 2026-12-01 | #133: valores finais após a validação. `--ia` claro `oklch(0.65 0.14 65)` (o ponto de partida dava 2,3:1 contra o card), escuro `oklch(0.76 0.16 62)`; `--warning` vira amarelo (`0.84 0.15 92` / `0.9 0.14 100`) e `--stage-com-vendedor` vira rosa (`0.6 0.18 340` / `0.74 0.15 350`) para se separar do âmbar da IA. T6 ganha `inbox.tsx` (aviso "Tempo real indisponível" em `text-warning` perde contraste com o amarelo). |
| 2026-12-01 | Integração da onda 2: `lib/tema.ts` dividido em `tema-base.ts` (puro, para o layout de servidor) e `tema.ts` ("use client", `useTema`); o build quebrava porque o layout importava um módulo com hooks. |
| 2026-12-01 | Implementada (M15, #133–#139). #139 estendida: Sora também no h1 do `PageHeader` e nos h3 de `EmptyState`/`CartaoGrafico` (o PRD pede Sora nos títulos). |
| 2026-12-01 | Revisão do PR #140 (rodada 1): teste do favicon em `titulos.test.ts`; título da vitrine "Design system"; Sora também no h1 "Entrar" do login e nos h3 da vitrine; o kanban (`features/kanban/kanban-board.tsx`, fora da posse original da T6) passa a usar o ícone `text-warning` no aviso de tempo real, como a inbox. Dívida aberta: #141 (`--chart-2` quase igual a `--ia`). |
