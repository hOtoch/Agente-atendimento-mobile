# Tech-spec 041 — Ajustes mais visual e didático

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-281)
- **Branch:** `task/041-ajustes-visual`, a partir de `task/040-identidade-revisada` (exceção autorizada pelo dono em 2026-12-15; rebase na `main` depois do merge da 040)

## Resumo da solução
Só frontend. Dois componentes novos no design system: `BlocoAjuste` (o bloco da grade: ícone, nome, estado) e `PainelAjuste` (o painel lateral, em tela cheia no celular, sobre o `Sheet`). Cada ajuste deixa de ser um cartão e passa a exportar um **resumo** (o estado do bloco) e um **painel** (o conteúdo de hoje sem o cartão em volta). O ERP ganha o passo a passo de 4 passos. A página de Ajustes vira a grade em 3 grupos, com o botão Testar a IA no topo e o painel aberto por `?ajuste=<id>`. Nenhuma rota, regra ou validação muda.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada | — |
| frontend: design system | `BlocoAjuste`, `PainelAjuste` + seção na vitrine | `frontend/src/components/ui/bloco-ajuste.tsx`, `painel-ajuste.tsx`, `app/design/vitrine.tsx` |
| frontend: ajustes | resumo + painel por ajuste; textos de estado em função pura | `frontend/src/features/configuracoes/*` |
| frontend: ERP | passo a passo (sem conexão) e visão de conexão pronta | `frontend/src/features/configuracoes/erp-*.tsx` |
| frontend: página | grade em 3 grupos, Testar a IA, `?ajuste=` | `features/configuracoes/configuracoes.tsx`, `app/configuracoes/page.tsx` |
| docs | `DESIGN.md` (componentes novos) | `DESIGN.md` |

## Contratos
```ts
// components/ui/bloco-ajuste.tsx — um botão; o estado tem bolinha + palavra quando há tom
type TomEstado = "neutro" | "ok" | "atencao" | "erro"
export function BlocoAjuste(props: {
  icone: LucideIcon
  nome: string
  estado: string | null        // null = carregando (Skeleton)
  tom?: TomEstado              // padrão "neutro"
  onAbrir: () => void
}): JSX.Element

// components/ui/painel-ajuste.tsx — Sheet à direita (md+) e tela cheia abaixo de md, com "Voltar"
export function PainelAjuste(props: {
  aberto: boolean
  aoFechar: () => void
  titulo: string
  ajuda?: React.ReactNode       // vira o "?" ao lado do título
  children: React.ReactNode
}): JSX.Element

// features/configuracoes/resumos.ts — funções puras (o texto do estado de cada bloco)
export type Resumo = { estado: string; tom: TomEstado }
export function resumoHorario(modo: "24h" | "proprio"): Resumo          // "24h" | "Horário próprio"
export function resumoFollowup(ativo: boolean): Resumo                 // "Ligado" | "Desligado"
export function resumoRetorno(minutos: number, nuncaVolta: boolean): Resumo  // "Volta em 5 min" | "Não volta sozinha"
export function resumoIndicacao(texto: string | null): Resumo          // "Ligado" | "Desligado"
export function resumoRegras(qtd: number): Resumo                      // "Nenhuma" | "1 regra" | "3 regras"
export function resumoComandos(ligados: boolean): Resumo               // "Ligados" | "Desligados"
export function resumoErp(estado: EstadoErp): Resumo                   // reaproveita estadoDoErp (selo de hoje)

// Cada ajuste exporta o painel (sem Card) e recebe onSalvo para a grade recarregar o resumo:
//   HorarioIaPainel, FollowupPainel, RetornoPainel, IndicacaoPainel, RegrasPainel, ComandosPainel, ErpPainel
//   props: { cliente: Cliente; lojaId: string; onSalvo?: () => void }
// e um hook de resumo: useResumo<Ajuste>(cliente, lojaId) → { resumo: Resumo | null; falhou: boolean; recarregar(): void }
```
- Ids do `?ajuste=`: `voz`, `horario`, `regras`, `followup`, `retorno`, `indicacao`, `erp`, `loja`, `comandos`. `voz` e `loja` são links (não abrem painel). Id desconhecido: só a grade.

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| 3 grupos, 9 blocos com ícone, nome e estado, sem linha de apoio | `configuracoes.test.tsx` (grupos, 9 botões, sem `CardDescription`) | componente |
| Follow-up ligado → "Ligado" (e os demais estados) | `resumos.test.ts` (cada função, com os exemplos do PRD) + `configuracoes.test.tsx` | unit + componente |
| Clicar no bloco abre o painel; celular em tela cheia com Voltar | `painel-ajuste.test.tsx`, `configuracoes.test.tsx` | componente |
| Salvar o horário atualiza o bloco | `configuracoes.test.tsx` (salva no painel → bloco "Horário próprio") | componente |
| ERP sem conexão: passo 1 de 4 e só avança depois de salvar a chave | `erp-config.test.tsx` | componente |
| Teste lista as lojas → passo 3 → salvar → passo 4 | `erp-config.test.tsx` | componente |
| ERP conectado: sem passo a passo; Trocar chave volta ao passo 1 | `erp-config.test.tsx` | componente |
| Testar a IA no topo abre o Simulador | `configuracoes.test.tsx` (link `/simulador`) | componente |
| `?ajuste=erp` abre o painel do ERP | `configuracoes.test.tsx` | componente |
| Testes existentes de cada ajuste seguem verdes | `followup-config.test.tsx`, `horario-ia.test.tsx`, `regras-equipe.test.tsx`, `erp-config.test.tsx` (ajustados só no que muda de lugar: sem título de cartão) | regressão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | `BlocoAjuste` e `PainelAjuste` no design system | 1 | — | `frontend/src/components/ui/bloco-ajuste.tsx` (+ teste), `painel-ajuste.tsx` (+ teste), `frontend/src/app/design/vitrine.tsx`, `frontend/src/app/design/design-page.test.tsx`, `DESIGN.md` | EQ-289 |
| T2 | Ajustes em painel com resumo (horário, follow-up, retorno, indicação, regras, comandos) | 1 | — | `frontend/src/features/configuracoes/resumos.ts` (+ teste), `horario-ia-cartao.tsx`, `horario-ia.test.tsx`, `followup-config.tsx`, `followup-cartao.tsx`, `followup-retorno.tsx`, `followup-indicacao.tsx`, `followup-config.test.tsx`, `regras-equipe.tsx`, `regras-equipe.test.tsx`, `comandos-cliente.tsx` (novo, sai de `configuracoes.tsx`) + teste | EQ-290 |
| T3 | ERP em passo a passo e visão de conexão pronta | 1 | — | `frontend/src/features/configuracoes/erp-config.tsx`, `erp-passos.tsx` (novo), `erp-config.test.tsx`, `erp.ts`, `erp.test.ts` | EQ-291 |
| T4 | Grade de Ajustes em 3 grupos, Testar a IA no topo e `?ajuste=` | 2 | T1, T2, T3 | `frontend/src/features/configuracoes/configuracoes.tsx`, `configuracoes.test.tsx`, `frontend/src/app/configuracoes/page.tsx`, `frontend/src/features/onboarding/passo-grade.tsx` (link para `?ajuste=erp`) | EQ-292 |

Para as três da onda 1 não dependerem umas das outras: a T1 declara a união `"neutro" | "ok" | "atencao" | "erro"` no próprio `BlocoAjuste`; a T2 declara `TomEstado` e `Resumo` em `resumos.ts` com a mesma união (o TypeScript compara pela forma, então são compatíveis); a T3 continua devolvendo `EstadoErp` (já existe) e a T2 escreve `resumoErp(estado)`.

**Arquivos compartilhados e dono por onda:** `package.json`/lock: ninguém (lucide já está no projeto). Sem migrations nem OpenAPI. `DESIGN.md`: T1.

## Riscos e decisões
- Desvios na execução (aceitos pelo orquestrador): o `PageHeader` com o botão Testar a IA mora dentro de `Configuracoes` (a página só envolve em `Suspense`, por causa do `useSearchParams`); Voz da IA e Minha loja usam um `BlocoLink` local com o visual do `BlocoAjuste` (o bloco do design system é botão); Minha loja mostra "Completa" ou "N de M passos"; o link do aviso de taxas vira "Abrir a conexão com o ERP" abaixo do aviso no Onboarding; o painel do ERP pronto ganhou **Testar conexão** (para trocar a unidade); com a chave salva e sem conexão, o passo a passo abre no passo 2; os componentes antigos de cartão (`HorarioIa`, `FollowupConfig`, `RegrasEquipe`, `ErpConfig`, `RetornoIa`) ficaram sem uso na página e saem numa limpeza posterior.
- **Testes existentes procuram títulos de cartão** (`getByRole("heading", { name: "Follow-up automático" })` etc.) → no painel o título vira o título do `PainelAjuste`; T2 ajusta só esses seletores, sem mudar asserções de comportamento.
- **Resumo e painel lendo o mesmo endpoint** → o resumo faz um GET leve na abertura da página e o painel o seu ao abrir; `onSalvo` chama `recarregar` do resumo. Duas leituras a mais por ajuste aberto; aceitável (sem cache novo).
- **Admin geral** → o horário da IA continua só leitura como hoje (a regra fica no painel, sem mudança).
- **Sheet em tela cheia no celular** → `PainelAjuste` usa as classes do `Sheet` com largura total abaixo de `md` e o botão "Voltar" no topo; foco preso e `Esc` fecham, como no menu do celular.
- **Passo a passo do ERP** usa os mesmos endpoints e mensagens de hoje (salvar chave, testar, salvar conexão, sincronizar); só a ordem e a forma de mostrar mudam.

## Fora do escopo técnico
- Cache compartilhado entre resumo e painel.
- Aviso de alterações não salvas ao fechar o painel.
- Onboarding e questionário da voz (tarefa seguinte).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Desvios da execução registrados em Riscos e decisões |
| 2026-12-15 | Implementada (EQ-289 a EQ-292) |
