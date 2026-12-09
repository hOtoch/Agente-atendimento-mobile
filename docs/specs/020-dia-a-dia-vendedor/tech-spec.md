# Tech-spec 020 — Dia a dia do vendedor: tela Hoje, menu de quatro itens e Conversas em Quadro/Lista

- **Status:** aprovado em 2026-12-08
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M32 — Dia a dia do vendedor`
- **Branch:** `milestone/m32-dia-a-dia-vendedor`

## Resumo da solução
Só o `frontend/` muda. A tela **Hoje** reaproveita o `useKanban` (lista de clientes + eventos em tempo real) e calcula os números com funções puras novas (`features/hoje/regras.ts`). O menu passa a ter quatro itens (mais "Minha loja" enquanto o onboarding não foi enviado), `/configuracoes` vira **Ajustes** com dois atalhos no topo, e `/conversas` ganha a escolha **Quadro | Lista** (`?visao=`), compondo o `KanbanBoard` e o `InboxDaPagina` que já existem; `/kanban` redireciona para o Quadro. Os cartões do Kanban ganham canal, etiqueta do aparelho, urgência, soma por coluna e a linha do eixo entre IA e equipe, com regras puras em `features/kanban/visual.ts`. O resumo do passe passa a mostrar Quer/Troca/Paga e o Próximo passo, usando o `montarResumoHandoff` que já existe.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada | — |
| frontend: regras puras | números do dia, "Precisa de você", quem atende, funil; urgência, soma por coluna, lado IA/equipe | `features/hoje/regras.ts`, `features/kanban/visual.ts` |
| frontend: telas | Hoje, Conversas (Quadro/Lista), Ajustes, cartões do Kanban, resumo do passe | `app/hoje/*`, `app/conversas/page.tsx`, `app/kanban/page.tsx`, `app/configuracoes/page.tsx`, `features/hoje/*`, `features/conversas/*`, `features/kanban/*`, `features/inbox/painel-ficha.tsx` |
| frontend: navegação | menu de quatro itens, destino depois do login e da escolha de loja | `components/layout/nav-items.ts`, `app/page.tsx`, `lib/sessao/volta.ts`, `features/auth/trocar-senha-form.tsx`, `features/lojas/pagina.tsx` |

## Contratos

### Regras do dia (`features/hoje/regras.ts`, puro)
```ts
import type { ColunaKanban, CardLead } from "@/features/kanban/..."  // os tipos que o useKanban já usa
export type NumerosDoDia = {
  abertas: number          // fora de venda_fechada
  comIa: number            // dono "ia", fora de venda_fechada
  aguardando: number       // dono "vendedor" (aguardando vendedor, ver interpretarDono)
  fechadasHoje: number     // venda_fechada com etapa_desde no dia de hoje em America/Sao_Paulo
  somaFechadasHoje: string | null  // decimal "5180.00"; null se nenhuma tem valor
}
export function numerosDoDia(colunas: ColunaKanban[], agora: Date): NumerosDoDia
export function precisaDeVoce(colunas: ColunaKanban[]): CardLead[]   // aguardando vendedor, etapa_desde mais antiga primeiro
export function quemAtende(colunas: ColunaKanban[]): { ia: number; equipe: number }  // fora de venda_fechada; equipe = vendedor:<id> + aguardando
export function funil(colunas: ColunaKanban[]): { etapa: Etapa; rotulo: string; total: number }[]  // ordem de ETAPAS
```
Soma em centavos inteiros (sem `float`): converte "5180.00" para centavos, soma e volta para string com 2 casas.

### Visual do Kanban (`features/kanban/visual.ts`, puro)
```ts
export type Urgencia = "alta" | "normal" | "ok"
export const MINUTOS_URGENCIA = 5
export function urgencia(lead: CardLead, agora: Date): Urgencia
//   alta: dono "vendedor" (aguardando) há >= 5 min (etapa_desde); ok: venda_fechada; normal: o resto
export function somaDaColuna(leads: CardLead[]): string | null   // decimal com 2 casas; null se nenhum tem valor
export const ETAPAS_DA_IA: Etapa[]      // novo_contato, interesse_identificado, interesse_qualificado
export const ETAPAS_DA_EQUIPE: Etapa[]  // com_o_vendedor, venda_fechada
export function canalDoLead(canal: string): { id: "whatsapp" | "web" | "instagram" | "outro"; rotulo: string }
```

### Navegação (`components/layout/nav-items.ts`)
```ts
// lojista: Hoje (/hoje), Conversas (/conversas), Desempenho (/desempenho), Ajustes (/configuracoes)
// + "Minha loja" (/onboarding) no topo quando situacaoAgente === "aguardando_onboarding"
// admin: Lojas, Qualidade da IA e, com loja escolhida, Hoje, Conversas, Desempenho, Ajustes (sem Minha loja)
export function itensDoMenu(o: { admin: boolean; temLoja: boolean; aguardandoOnboarding: boolean }): readonly NavItem[]
```
`aguardandoOnboarding` vem da sessão (`situacaoAgente`), que o `app-shell` já lê. O item ativo continua por prefixo (`/conversas` ativo também em `?visao=`).

### Rotas
- `/hoje` (nova): `PageHeader` "Hoje" com a data; conteúdo `features/hoje/hoje.tsx`. Título da aba "Hoje · EquAItor".
- `/conversas?visao=quadro|lista`: padrão `quadro`; `?lead=<id>` implica `lista` (os links do Kanban continuam `/conversas?lead=`).
- `/kanban`: redireciona (client) para `/conversas?visao=quadro`.
- Destino padrão do lojista (raiz, depois de trocar senha, `PADRAO` de `volta.ts`): `/hoje` (ou `/onboarding` se aguardando onboarding); admin que escolhe loja em Lojas: `/hoje`. `/hoje` entra em `PREFIXOS_DE_LOJA`.

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Loja liberada abre em Hoje; aguardando onboarding abre no onboarding | `app/page.test.tsx`, `features/auth/trocar-senha-form.test.tsx`, `lib/sessao/volta.test.ts` | componente + unit |
| Exemplo dos 6 clientes → 4 / 2 / 1 / 1 e R$ 5.180,00 | `features/hoje/regras.test.ts` (`numerosDoDia`, inclusive virada do dia em Brasília) + `features/hoje/hoje.test.tsx` | unit + componente |
| "Precisa de você" ordenado, urgência alta, Assumir abre a conversa | `regras.test.ts` (`precisaDeVoce`), `kanban/visual.test.ts` (`urgencia`), `hoje.test.tsx` (link `/conversas?lead=`) | unit + componente |
| Evento em tempo real atualiza Hoje | `hoje.test.tsx` (SSE falso, como em `kanban-board.test.tsx`) | componente |
| Menu de 4 itens; Minha loja enquanto aguarda onboarding; admin com Lojas e Qualidade | `components/layout/nav-items.test.ts` (novo) + `app-shell.test.tsx` | unit + componente |
| Ajustes com os atalhos Minha loja e Testar a IA | `features/configuracoes/configuracoes.test.tsx` | componente |
| Conversas Quadro/Lista no endereço; `/kanban` leva ao Quadro | `features/conversas/conversas.test.tsx` (novo), `app/kanban` (teste do redirecionamento) | componente |
| Clicar no cartão abre a conversa na Lista | `kanban-board.test.tsx` (link) + `conversas.test.tsx` (`?lead=` abre a Lista) | componente |
| Coluna com quantidade e soma; cartão com canal, aparelho, valor, tempo e urgência; linha do eixo | `kanban/visual.test.ts` + `kanban-board.test.tsx` | unit + componente |
| Resumo do passe Quer/Troca/Paga + Próximo passo; resto em Ver detalhes | `features/inbox/painel-ficha.test.tsx` | componente |
| Uma frase de apoio por cartão em Hoje, Conversas e no passe | `hoje.test.tsx`, `conversas.test.tsx`, `painel-ficha.test.tsx` (usando o contador de frases de `features/onboarding/textos.test.tsx`, extraído para `src/test/frases.ts`) | componente |
| 390 px sem rolagem lateral | classes de quebra nos testes de componente + conferência no navegador na integração | componente + manual |
| Fluxos de hoje seguem funcionando | suítes existentes de `kanban-board`, `inbox`, `painel-ficha` verdes | regressão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Regras puras do dia e do visual do Kanban | 1 | — | `frontend/src/features/hoje/regras.ts` (+ `regras.test.ts`, novos), `frontend/src/features/kanban/visual.ts` (+ `visual.test.ts`, novos), `frontend/src/test/frases.ts` (novo; o contador de frases sai de `textos.test.tsx`, que passa a importá-lo), `frontend/src/features/onboarding/textos.test.tsx` | #359 |
| T2 | Menu de quatro itens e Ajustes | 1 | — | `frontend/src/components/layout/nav-items.ts` (+ `nav-items.test.ts`, novo), `frontend/src/components/layout/app-shell.tsx`, `app-shell.test.tsx`, `frontend/src/app/configuracoes/page.tsx`, `frontend/src/app/configuracoes/layout.tsx` (título "Ajustes"), `frontend/src/features/configuracoes/configuracoes.tsx` (+ teste), `frontend/src/app/titulos.test.ts` | #360 |
| T3 | Resumo do passe em três linhas | 1 | — | `frontend/src/features/inbox/painel-ficha.tsx`, `painel-ficha.test.tsx`, `frontend/src/features/inbox/inbox.test.tsx` (só asserções do resumo) | #361 |
| T4 | Conversas com Quadro e Lista | 1 | — | `frontend/src/features/conversas/conversas.tsx` (+ `conversas.test.tsx`, novos), `frontend/src/app/conversas/page.tsx`, `frontend/src/app/kanban/page.tsx` | #362 |
| T5 | Tela Hoje e entrada no Hoje | 2 | T1, T2 | `frontend/src/features/hoje/hoje.tsx` (+ `hoje.test.tsx`, novos), `frontend/src/app/hoje/page.tsx`, `frontend/src/app/hoje/layout.tsx` (novos), `frontend/src/app/page.tsx` (+ teste), `frontend/src/lib/sessao/volta.ts` (+ teste), `frontend/src/features/auth/trocar-senha-form.tsx` (+ teste), `frontend/src/features/lojas/pagina.tsx` (+ testes de `features/lojas/__tests__` que citam `/kanban`) | #363 |
| T6 | Cartões e colunas do Quadro mais visuais | 2 | T1 | `frontend/src/features/kanban/card-lead.tsx`, `coluna-kanban.tsx`, `kanban-board.tsx`, `kanban-board.test.tsx` | #359 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém · `frontend/package.json`: ninguém (ícones do `lucide-react`, que já está no projeto) · `app/titulos.test.ts`: T2 (onda 1); a T5 acrescenta a linha de `/hoje` (onda 2).

## Riscos e decisões
- Hoje calcula no navegador em vez de uma rota nova → decisão: os números são contagens sobre a lista que o painel já recebe e atualiza em tempo real; nenhuma regra de negócio nova, só apresentação, com funções puras testadas. Se a lista crescer muito, uma rota de resumo fica para depois.
- "Vendas fechadas hoje" depende de `etapa_desde` → Venda fechada é final (não sai da etapa), então `etapa_desde` é a data do fechamento.
- Dois componentes que assinam o mesmo SSE (Hoje usa o `useKanban`) → cada tela monta o seu; não há Hoje e Quadro na mesma página.
- Menu muda de nome e de ordem → testes do shell e links antigos (`/kanban`) mantidos por redirecionamento.
- Linha do eixo no Quadro usa o gradiente → é marca (separa IA e equipe), dentro da regra da spec 018.

## Fora do escopo técnico
- Backend, rotas e eventos novos.
- Desempenho, Lojas, Qualidade da IA por dentro.
- Barra inferior no celular.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
| 2026-12-08 | Integração da onda 1: `canalDoLead` aceita `webchat` (valor real do servidor) e `web`; `visual.ts` exporta `emCentavos`, `deCentavos` e `somarValores`, usados também por `hoje/regras.ts`; o resumo do passe mostra "Sem troca" pelo `troca_status` do resumo da API e mantém o rótulo acessível "Resumo do handoff"; o `nav-items.test.ts` já existia e foi reescrito. |
| 2026-12-08 | Implementada (M32). Onda 2: o `PageHeader` de Hoje fica dentro de `features/hoje/hoje.tsx` (data no cliente); `login-form.test.tsx` ajustado para o novo destino `/hoje`; conferência no navegador achou colunas sobrepostas no Quadro (grupo encolhendo), corrigido com `min-w-max` nos grupos. |
| 2026-12-08 | Revisão rodada 1: fechar a conversa na Lista volta para `?visao=lista` (antes caía no Quadro); rótulo "Com a IA agora" como no PRD; "Aguardando você" só ganha o destaque quando é maior que zero. |
