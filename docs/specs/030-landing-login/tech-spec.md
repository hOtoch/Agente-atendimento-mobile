# Tech-spec 030 — Landing page da EquAItor e novo login em duas colunas

- **Status:** aprovado em 2026-12-12
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M40 — Landing page e novo login` (épico [SCRUM-161](https://otochpower.atlassian.net/browse/SCRUM-161))
- **Branch:** `milestone/m40-landing-login`

## Resumo da solução
Só o painel (`frontend/`) muda; o servidor fica como está. A raiz `/` vira uma rota pública que mostra a landing, um Server Component estático. Quem chega em `/` com o cookie da sessão é desviado antes de a página ser montada, por um `proxy.ts` do Next 16, para `/inicio`, uma rota nova que guarda o redirecionamento que hoje mora em `/` (admin → Lojas, onboarding pendente → Minha loja, demais → Hoje). O login ganha duas colunas: à esquerda a `ArteEixo`, um desenho novo do design system (símbolo grande, órbitas e a linha do eixo), e à direita o formulário atual, sem mudança de comportamento. Landing e login vivem em escopo escuro local (`dark` no próprio contêiner).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | nada | — |
| application | nada | — |
| adapters / infra | nada (o cookie `sessao` já é `path=/`, mesmo domínio do painel) | — |
| frontend — design system | `ArteEixo` em `marca.tsx`, amostra na vitrine, regras novas no `DESIGN.md` (landing, login em duas colunas, escopo escuro, gradiente) | `frontend/src/components/ui/marca.tsx`, `frontend/src/app/design/vitrine.tsx`, `DESIGN.md` |
| frontend — rotas | `/` pública; `proxy.ts` desvia quem tem cookie para `/inicio`; `/inicio` com o redirecionamento atual | `frontend/src/proxy.ts`, `frontend/src/lib/sessao/{cookie.ts,volta.ts}`, `frontend/src/app/page.tsx`, `frontend/src/app/inicio/page.tsx` |
| frontend — landing | `Landing` e as seções (topo, abertura com a conversa de exemplo, como funciona, o painel, fecho, rodapé) | `frontend/src/features/landing/*` |
| frontend — login | `LoginForm` em duas colunas com a `ArteEixo` | `frontend/src/features/auth/login-form.tsx`, `frontend/src/app/login/page.tsx` |
| agente / prompt | nada | — |

Detalhes de desenho:
- **Tokens e componentes.** Nenhuma cor fixa: fundo `bg-background` dentro de `dark`, cartões `bg-card` + `border-border`, texto de apoio `text-muted-foreground`, marca da IA `text-ia`, balão da IA `bg-ia-muted`, botão principal `Button` (no escuro é o Axis Cyan). Links com cara de botão seguem o padrão que o painel já usa (`buttonVariants` ou `render` do `Button` com `Link`). Títulos em `font-heading`.
- **Landing.** Server Component sem estado e sem chamada à API. `<main className="dark …">` com `id` nas seções (`como-funciona`, `painel`) para as âncoras. Um `<h1>` só. Contêiner central de largura máxima; linhas com `flex-wrap` para empilhar no celular. A linha do eixo dos passos é o `LinhaEixo`; o arco do fecho é o `Horizonte`, como no login de hoje; o símbolo do fecho é o `SimboloEquador`. Ícones dos cartões: `lucide-react`, que o painel já usa.
- **Conversa de exemplo.** Os textos ficam numa lista com `// texto-longo-ok: conversa de exemplo da landing` na linha anterior. Reaproveitar o `MessageBubble` se ele servir sem horário nem mídia; senão, balões simples na própria feature, só com tokens.
- **Login.** `<main className="dark …">` em duas colunas a partir de `lg`. A coluna da marca (`hidden lg:flex`) tem o `Logotipo` com link para `/`, a `ArteEixo` e as duas frases. A coluna do formulário (`bg-card`, borda à esquerda a partir de `lg`) mantém todo o formulário atual, com o Turnstile. Abaixo de `lg` aparece o `Logotipo` com link para `/` acima do formulário. O `Horizonte` sai do login.
- **`ArteEixo`.** SVG decorativo (`aria-hidden`, `data-slot="arte-eixo"`), `viewBox="0 0 720 460"`: três órbitas (`stroke: var(--border)`), três pontos (`fill: var(--muted-foreground)`), a linha do eixo em dois trechos que somem nas pontas (transparente → `--eixo-de` à esquerda, `--eixo-ate` → transparente à direita) e o `CAMINHO_SIMBOLO` ampliado com o gradiente do eixo. Ids de gradiente por `useIdGradiente`, como os outros desenhos.

## Contratos
```ts
// frontend/src/lib/sessao/cookie.ts — arquivo puro (sem "use client"), importável pelo proxy
/** Nome do cookie de sessão que a API grava (`COOKIE_SESSAO` em backend/app/infra/dependencias.py). */
export const COOKIE_SESSAO = "sessao"

// frontend/src/lib/sessao/volta.ts
/** Para onde vai quem abre a raiz com a sessão aberta. */
export const ROTA_ENTRADA = "/inicio"
/** Rotas que não exigem sessão: a landing ("/") e o login. */
export function ehRotaPublica(pathname: string): boolean

// frontend/src/proxy.ts — convenção do Next 16 (node_modules/next/dist/docs/01-app/03-api-reference/03-file-conventions/proxy.md)
export function proxy(request: NextRequest): NextResponse // "/" com o cookie → redirect para ROTA_ENTRADA; senão NextResponse.next()
export const config = { matcher: "/" }

// frontend/src/app/inicio/page.tsx — o componente cliente que hoje é app/page.tsx (mesma regra, mesmo teste)

// frontend/src/features/landing/landing.tsx
/** A landing inteira, em escopo escuro. Server Component. */
export function Landing(): React.JSX.Element

// frontend/src/components/ui/marca.tsx
/** Símbolo grande com órbitas e a linha do eixo saindo pelas duas pontas (decorativo). */
export function ArteEixo({ className }: { className?: string }): React.JSX.Element
```
- Endpoints: nenhum novo.
- Eventos / estado: nenhum. `?volta=` continua igual; `sair` continua indo para `/login`.

## Dados e migrations
Nenhuma.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Visitante sem sessão vê a landing | `src/proxy.test.ts` (sem cookie → segue); `src/app/page.test.tsx` (renderiza a `Landing`); `src/lib/sessao/volta.test.ts` (`ehRotaPublica("/")`) | unit / componente |
| Com sessão, vai ao painel sem ver a landing | `src/proxy.test.ts` (com cookie → redirect `/inicio`); `src/app/inicio/page.test.tsx` (admin → `/lojas`, onboarding → `/onboarding`, demais → `/hoje`) | unit / componente |
| "Entrar" e "Entrar no painel" abrem o login | `features/landing/__tests__/landing.test.tsx` (três links com `href="/login"`) | componente |
| Âncoras rolam até a seção | `landing.test.tsx` (links `#como-funciona` e `#painel`; seções com esses `id`) | componente |
| Três passos e seis cartões com os textos do PRD | `landing.test.tsx` | componente |
| Conversa de exemplo sem o valor do usado | `features/landing/__tests__/conversa-exemplo.test.tsx` (tem "fica R$ 2.899,00 no Pix"; não tem "entra por") | componente |
| Login com o formulário à direita e a arte à esquerda | `features/auth/login-form.test.tsx` (`[data-slot="arte-eixo"]`, "Inteligência no seu eixo.", coluna da marca `hidden lg:flex`) | componente |
| Login se comporta como hoje | `login-form.test.tsx` (os testes atuais continuam passando: sucesso, `?volta=`, 401, 429, Turnstile) | componente |
| Logo do login volta para a landing | `login-form.test.tsx` (link "EquAItor" com `href="/"`) | componente |
| Celular: sem rolagem lateral; login só com logo e formulário | `login-form.test.tsx` (classes da coluna); conferência no navegador em 390 px pelo orquestrador | componente / manual |
| Landing e login escuros no tema claro | `landing.test.tsx` e `login-form.test.tsx` (`main` com a classe `dark`) | componente |
| Textos de apoio em até 60 caracteres | `src/test/painel-sem-texto-longo.test.ts` (já varre `features/landing`) | unit |
| `DESIGN.md` e vitrine descrevem a novidade | `components/ui/marca.test.tsx` (`ArteEixo` decorativa, gradiente por tokens); vitrine com a amostra; revisão do `DESIGN.md` | componente / revisão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Arte do eixo no design system e guia visual | 1 | — | `frontend/src/components/ui/marca.tsx`, `marca.test.tsx`, `frontend/src/app/design/vitrine.tsx`, `DESIGN.md` | [SCRUM-162](https://otochpower.atlassian.net/browse/SCRUM-162) |
| T2 | Raiz pública com desvio para quem já entrou | 1 | — | `frontend/src/proxy.ts`, `proxy.test.ts`, `frontend/src/lib/sessao/cookie.ts`, `volta.ts`, `volta.test.ts`, `sessao.test.tsx` (se algum caso usar `/`), `frontend/src/app/page.tsx`, `page.test.tsx`, `frontend/src/app/inicio/page.tsx`, `inicio/page.test.tsx`, `frontend/src/features/landing/landing.tsx` (só o esqueleto: `main` escuro, `h1` e o link Entrar) | [SCRUM-163](https://otochpower.atlassian.net/browse/SCRUM-163) |
| T3 | Landing completa | 2 | T1, T2 | `frontend/src/features/landing/*` (inclui `landing.tsx` e os testes) | [SCRUM-164](https://otochpower.atlassian.net/browse/SCRUM-164) |
| T4 | Login em duas colunas | 2 | T1, T2 | `frontend/src/features/auth/login-form.tsx`, `login-form.test.tsx`, `frontend/src/app/login/page.tsx` | [SCRUM-165](https://otochpower.atlassian.net/browse/SCRUM-165) |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém · `DESIGN.md`: T1 · `app/page.tsx`: T2.

## Riscos e decisões
- Desvio por cookie no `proxy.ts`, sem validar a sessão — motivo: a landing continua estática (aparece sem JavaScript e para buscadores) e quem já entrou recebe um redirecionamento antes de qualquer pintura. Cookie vencido cai em `/inicio`, a guarda recebe 401 e manda para `/login?volta=/inicio`, o comportamento de hoje em qualquer tela.
- O nome do cookie fica repetido no painel e no servidor → constante única em `lib/sessao/cookie.ts`, com o comentário que aponta a origem. Se o servidor mudar o nome, o desvio para de valer e quem já entrou vê a landing (com "Entrar" funcionando): degrada sem quebrar.
- Em desenvolvimento o cookie é gravado pela API em `localhost:8000` e chega ao painel em `localhost:3000` porque cookie não distingue porta. Abrir o painel por `127.0.0.1` mostra a landing mesmo logado: só no dev.
- `DESIGN.md` diz hoje que só o shell e o login usam o escopo escuro e que o gradiente não sai da marca e da IA → a T1 acrescenta a landing ao escopo escuro e a `ArteEixo` (com o esmaecimento nas pontas) à lista de usos do gradiente.
- O varredor de textos mede `<p>` e `descricao` em `features/landing` → frases dentro do limite (o PRD já encurtou a da abertura); a conversa de exemplo leva `texto-longo-ok`.
- O CD confere `https://<domínio>/login` depois de publicar → a rota continua existindo e respondendo 200.
- Conferência visual (1440 px e 390 px, tema claro e escuro) pelo orquestrador depois da onda 2, antes do PR, comparando com a prévia.
- `/inicio` não ganha `layout.tsx` com título: é só passagem, e o título padrão "EquAItor" basta.

## Fora do escopo técnico
- Backend, OpenAPI e cliente TS.
- Mapa do site, `robots`, imagem de compartilhamento e medição de visitas.
- Animações (inclusive rolagem suave) e tema claro na landing e no login.
- Redirecionar para o painel quem abre `/login` já com a sessão aberta.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial |
| 2026-12-12 | Aprovada pelo dono |
| 2026-12-12 | Publicada no Jira: épico SCRUM-161, tarefas SCRUM-162 a SCRUM-165 |
| 2026-12-12 | Implementada na M40. Decisões da implementação: o `Horizonte` ganhou a prop `traco` (padrão 5) e o fecho da landing usa `traco={2}`, porque com 160% de largura o traço padrão saía com ~14 px; a frase "A IA atende. Seu vendedor fecha." do login leva `texto-longo-ok` (frase da marca em duas orações); a conversa de exemplo usa balões próprios, sem o `MessageBubble` (ele não tem o fundo `ia-muted` nem lado fixo); o esmaecimento da `ArteEixo` usa `stop-opacity`, não `transparent`; logo `md` (32 px) no topo da landing e no login, título "Entrar" em `text-3xl` e assinatura em `text-4xl`, os tamanhos da escala mais próximos da prévia |
| 2026-12-12 | Login revertido a pedido do dono (SCRUM-176): `login-form.tsx` e o teste voltam ao que eram antes da M40 (T4 desfeita). A `ArteEixo` fica no design system e na vitrine, sem uso em tela; `DESIGN.md` §2 e §7 voltam a descrever o login de uma coluna, com o `Horizonte` no login e no fecho da landing |
