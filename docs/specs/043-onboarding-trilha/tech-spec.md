# Tech-spec 043 — Onboarding em trilha, com as etapas visíveis e progressivas

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-306)
- **Branch:** `task/043-onboarding-trilha`

## Resumo da solução
Só frontend. Um componente novo no design system, `TrilhaEtapas`: a trilha vertical agrupada, com o estado de cada etapa em ícone e palavra e o progresso no topo. No celular, ela vira uma barra "Etapa N de M" que abre a lista. A lógica de navegação fica em funções puras em `capitulos.ts`: os itens da trilha, a próxima etapa que falta e a posição na trilha. O `Onboarding` troca os cartões de capítulo, a barra e os botões de etapa pela trilha à esquerda. Cada etapa fica com um título só e o "?". Continuar passa a ir para a próxima que falta. Nenhuma rota, API ou regra de "pronta" muda.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada | — |
| frontend: design system | `TrilhaEtapas` + seção na vitrine e no `DESIGN.md` | `frontend/src/components/ui/trilha-etapas.tsx`, `app/design/vitrine.tsx`, `DESIGN.md` |
| frontend: navegação (pura) | `itensDaTrilha`, `proximaQueFalta`, `posicaoNaTrilha` | `frontend/src/features/onboarding/capitulos.ts` |
| frontend: tela | trilha à esquerda, cabeçalho de etapa com "?", Continuar para a próxima que falta | `features/onboarding/onboarding.tsx`, `app/onboarding/page.tsx` |

## Contratos
```ts
// components/ui/trilha-etapas.tsx
export type EstadoEtapa = "feita" | "agora" | "adiada" | "falta"
export type ItemTrilha = { id: string; rotulo: string; estado: EstadoEtapa; opcional?: boolean }
export type GrupoTrilha = { titulo: string; itens: ItemTrilha[] }
export function TrilhaEtapas(props: {
  grupos: GrupoTrilha[]
  progresso: { atual: number; total: number }   // "N de M prontas"
  aoEscolher: (id: string) => void
  rotulo: string                                  // nome acessível da navegação
}): JSX.Element
// Palavras do estado: feita → "Feita", agora → "Agora", adiada → "Na reunião", falta → "Falta"; opcional → selo "opcional".
// lg+: lista vertical. Abaixo de lg: botão "Etapa N de M · <rótulo da atual>" que abre/fecha a lista (aria-expanded).

// features/onboarding/capitulos.ts
export function itensDaTrilha(estado: EstadoOnboarding, atual: IdPasso): GrupoTrilha[]
//   agora = atual; adiada = adiada (o servidor marca a adiada também como completa, então ela é checada antes); feita = completa; senão falta. Grupos = CAPITULOS, na ordem deles.
export function proximaQueFalta(estado: EstadoOnboarding, atual: IdPasso): IdPasso
//   Na ordem da trilha: a 1ª etapa obrigatória (não opcional, não "revisao") não resolvida DEPOIS de `atual`;
//   se não houver, a 1ª não resolvida ANTES de `atual`; se não houver nenhuma, "revisao". `atual` nunca é a resposta
//   (o estado pode ainda não refletir o que acabou de ser salvo).
export function posicaoNaTrilha(atual: IdPasso): { n: number; total: number }   // total = 11
```

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Trilha com 11 etapas em 3 capítulos, estado em ícone e palavra, "N de 10 prontas" | `trilha-etapas.test.tsx` (grupos, palavras, progresso); `onboarding.test.tsx` (trilha na tela) | componente |
| Negócio e Loja feitas, em Vendedores → feita/feita/agora | `capitulos.test.ts` (`itensDaTrilha`) | unit |
| Taxas adiada → "na reunião" | `capitulos.test.ts` + `trilha-etapas.test.tsx` | unit + componente |
| Preço, Pagamento feito, Taxas falta → salvar e continuar abre Taxas | `capitulos.test.ts` (`proximaQueFalta`) + `onboarding.test.tsx` | unit + componente |
| Tudo feito/adiado → Continuar abre a Revisão | `capitulos.test.ts` | unit |
| Clicar numa etapa da trilha abre a etapa | `onboarding.test.tsx` | componente |
| Um título só com "?"; sem cartões de capítulo nem botões de etapa | `onboarding.test.tsx` | componente |
| Celular: "Etapa N de 11" e a lista ao tocar | `trilha-etapas.test.tsx` (botão com `aria-expanded`, `posicaoNaTrilha`) | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | `TrilhaEtapas` no design system | 1 | — | `frontend/src/components/ui/trilha-etapas.tsx` (+ teste), `frontend/src/app/design/vitrine.tsx`, `frontend/src/app/design/design-page.test.tsx`, `DESIGN.md` | EQ-307 |
| T2 | Navegação da trilha (funções puras) | 1 | — | `frontend/src/features/onboarding/capitulos.ts`, `frontend/src/features/onboarding/capitulos.test.ts` | EQ-308 |
| T3 | Onboarding com a trilha, cabeçalho com "?" e Continuar para a próxima que falta | 2 | T1, T2 | `frontend/src/features/onboarding/onboarding.tsx`, `onboarding.test.tsx`, `frontend/src/app/onboarding/page.tsx` | EQ-309 |

T2 importa os tipos `GrupoTrilha`/`EstadoEtapa`. Para não depender de T1 na mesma onda, T2 declara em `capitulos.ts` os tipos com a mesma forma do contrato (o TypeScript compara pela forma). A T3 importa os do design system.

**Arquivos compartilhados e dono por onda:** nenhum (sem dependência nova, migration ou OpenAPI).

## Riscos e decisões
- **Testes atuais do onboarding procuram os cartões de capítulo e os botões de etapa** → a T3 troca esses seletores pela trilha, sem mudar as asserções de comportamento (salvar, adiar, pendências, envio).
- **Estado atrasado depois de salvar** → `proximaQueFalta` nunca devolve a etapa atual; a próxima é calculada com o estado anterior ao salvamento, que no máximo deixa de pular uma etapa recém-concluída por outra via (raro).
- **Largura**: a trilha ocupa ~14rem à esquerda a partir de `lg`; as grades largas (taxas, estoque) ficam com menos espaço. Se apertar, a grade já tem rolagem horizontal própria.
- **O componente `Capitulos` do design system** deixa de ser usado no Onboarding (só a vitrine o mostra). Fica onde está; remoção é limpeza futura.

## Fora do escopo técnico
- Conteúdo das etapas, revisão e grades.
- Travar a ordem das etapas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Implementada (EQ-307 a EQ-309) |
