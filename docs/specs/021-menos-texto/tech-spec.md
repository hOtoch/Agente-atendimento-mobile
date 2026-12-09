# Tech-spec 021 — Menos texto: Ajustes, Desempenho, telas do admin e um limite de 60 caracteres no painel todo

- **Status:** aprovado em 2026-12-09
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M33 — Menos texto`
- **Branch:** `milestone/m33-menos-texto`

## Resumo da solução
Só o `frontend/` muda (e o `DESIGN.md`). O design system ganha quatro peças: **Interruptor** (liga/desliga), **Selo** (bolinha + uma ou duas palavras), **SequenciaPassos** (passos numerados ligados por uma linha) e **Expansivel** (bloco fechado que abre sozinho quando há erro dentro). O `CartaoGrafico` ganha `ajuda` ("?") e `destaque` (número do período), com `descricao` opcional. Um **varredor de textos** lê o código das telas (árvore do TypeScript) e aponta todo texto de apoio com mais de 60 caracteres, mais de uma frase, ponto e vírgula ou "lead". Cada tela da onda 2 é reescrita com essas peças e ganha um teste que roda o varredor na sua pasta. A onda 3 liga o varredor no painel todo e limpa o que sobrou (Conversas, Simulador, onboarding, login).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada | — |
| frontend: design system | Interruptor, Selo, SequenciaPassos, Expansivel; `CartaoGrafico` com `ajuda` e `destaque` | `components/ui/*` |
| frontend: guarda | varredor de textos (função pura sobre a árvore do TypeScript) + teste do painel todo | `src/test/textos-curtos.ts`, `src/test/textos-curtos.test.ts`, `src/test/painel-sem-texto-longo.test.ts` |
| frontend: regras puras | estado do ERP; números em destaque do Desempenho; divisão principais/técnicos dos indicadores | `features/configuracoes/erp.ts`, `features/desempenho/destaques.ts`, `features/desempenho/indicadores.ts` |
| frontend: telas | Ajustes (follow-up, retorno, indicação, comandos, ERP), Desempenho, Lojas, Qualidade, Como sua IA atende, revisão do onboarding, resto | `features/*`, `app/*` |
| docs | regra dos 60 caracteres no §5 | `DESIGN.md` |

## Contratos

### Design system (`components/ui`)
```tsx
// interruptor.tsx — base shadcn Switch (npx shadcn@latest add switch, renomeado), role="switch", aria-checked
export function Interruptor(p: { rotulo: string; marcado: boolean; aoMudar: (v: boolean) => void; desabilitado?: boolean; ocupado?: boolean }): JSX.Element
//   rotulo vai em aria-label (o texto visível "Ligado"/"Desligado" fica ao lado, dentro do componente)

// selo.tsx — bolinha colorida + texto; nunca só cor
export type TomSelo = "sucesso" | "aviso" | "perigo" | "neutro"
export function Selo(p: { tom: TomSelo; children: ReactNode }): JSX.Element   // data-slot="selo", data-tom

// sequencia-passos.tsx — lista ordenada de passos numerados ligados por uma linha (vira coluna < sm)
export function SequenciaPassos(p: { passos: string[]; apagada?: boolean; rotulo: string }): JSX.Element  // <ol aria-label={rotulo}>

// expansivel.tsx — <details>/<summary> controlado; `abrir` true força abrir (erro dentro do bloco)
export function Expansivel(p: { titulo: string; aberto?: boolean; aoMudar?: (v: boolean) => void; children: ReactNode }): JSX.Element

// cartao-grafico.tsx — descricao passa a opcional; ajuda vira o "?" ao lado do título (AjudaCampo);
// destaque é o número do período, grande, sob o título (ex.: "12", "US$ 3,40", "1,8 s")
{ titulo: string; descricao?: string; ajuda?: ReactNode; destaque?: { valor: string; rotulo: string }; tabela?; children; className? }
```
As etiquetas ("Horário comercial", "Sem valores", "Desligado", "Só para testes") usam o `Badge variant="outline"` que já existe.

### Varredor de textos (`src/test/textos-curtos.ts`, só para testes)
```ts
export type Violacao = { arquivo: string; linha: number; texto: string; motivo: ("longo" | "frases" | "ponto-e-virgula" | "lead")[] }
export const LIMITE_CARACTERES = 60
/** Varre os .tsx (sem testes) da pasta, relativa a src/. */
export function violacoesDeTexto(pasta: string): Violacao[]
```
O que conta como **texto de apoio** (com valor literal: string, template sem `${}` ou com os `${}` contados como 1 caractere):
- atributos JSX `dica`, `descricao`, `description` (inclui `EmptyState`, `PageHeader`, `Campo`, `Checkbox`, diálogos);
- filhos literais de `CardDescription`, `DialogDescription`, `SheetDescription` e `p`;
- o 3º argumento de `numero(campo, rotulo, dica)` em `followup-config.tsx` (ou o que o substituir).

Fora da regra: texto dentro de `AjudaCampo` / prop `ajuda`; elemento com `role="alert"` ou classe `text-danger`/`text-destructive` (erro); `StatTile.dica` (é dica de passar o mouse, não fica à vista); `placeholder`; texto que vem do servidor (não é literal); `app/design/` (vitrine). Exceção pontual só com comentário `// texto-longo-ok: <motivo>` na linha anterior.
"lead": `/\bleads?\b/i` em texto JSX, em atributos de texto (`aria-label`, `title`, `dica`, `descricao`, `description`, `rotulo`, `label`) e em strings passadas a `toast.*`; nunca em `href`, `key`, `className`, `id`, `data-*` nem em nomes de variáveis.

### Follow-up (`features/configuracoes`)
- O formulário continua um só (`PUT /lojas/{loja_id}/config/followup`, payload completo). Um gancho `useConfigFollowup` guarda o **último salvo** e expõe `salvar(parcial)`, que manda `{...ultimoSalvo, ...parcial}`; assim o interruptor e o cartão "Se o vendedor não responder" salvam só o que é deles, sem levar edições pendentes dos detalhes.
- Interruptor: `salvar({ ligado })`; ok → toast "Follow-up ligado" / "Follow-up desligado"; erro de validação (ligar sem prazos) → volta, abre "Ajustar detalhes" e mostra o erro em `prazos`; falha de rede → volta e toast de erro de hoje.
- "Ajustar detalhes" abre sozinho quando `salvar` devolve erro em campo que está dentro dele.

### ERP (`features/configuracoes/erp.ts`)
```ts
export type EstadoErp = { tom: TomSelo; rotulo: "Em dia" | "Com avisos" | "Falhou" | "Sem sincronizar" | "Não conectado" }
export function estadoDoErp(conexao: { configurada: boolean }, ultima: { status: string } | null): EstadoErp
//   !configurada → Não conectado/neutro; sem última → Sem sincronizar/neutro; ok → Em dia/sucesso; parcial → Com avisos/aviso; erro → Falhou/perigo
```

### Desempenho (`features/desempenho`)
```ts
// destaques.ts
export function totalDaSerie(series: PontoSerie[], chave: "conversas_novas" | "mensagens_recebidas"): number
// indicadores.ts
export const INDICADORES_PRINCIPAIS  // conversas_ativas, acordos_fechados, taxa_conversao, tempo_resposta_media_ms, taxa_handoff
export const INDICADORES_TECNICOS    // custo_total_usd, custo_por_conversa_usd, erros
```
Gasto por dia → `destaque` = `kpis.custo_total_usd.valor`; Tempo de resposta por dia → `kpis.tempo_resposta_media_ms.valor` (mesma formatação dos tiles). "Detalhes técnicos" = `Expansivel` com os indicadores técnicos, Custo e uso e Qualidade.

## Dados e migrations
Nenhum. Nenhum endpoint novo; `openapi.json` e o cliente TS não mudam.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Nenhum texto à vista acima de 60 caracteres, com mais de uma frase ou ";"; texto novo fora da regra quebra | `src/test/textos-curtos.test.ts` (o varredor pega exemplos de cada motivo e respeita as exceções) + `src/test/painel-sem-texto-longo.test.ts` (`violacoesDeTexto("")` vazio) | unit |
| Follow-up: interruptor, uma linha, sequência, etiquetas; 12 ajustes só em "Ajustar detalhes"; nome sem repetir | `features/configuracoes/followup-config.test.tsx` | componente |
| Ligar salva `ligado` com os demais valores salvos e avisa | `followup-config.test.tsx` (payload do PUT; edição pendente nos detalhes não vai junto); ligar sem prazos abre os detalhes com o erro | componente |
| "Se o vendedor não responder" cartão próprio, salva como hoje | `followup-config.test.tsx` (testes do prazo e de "A IA nunca volta sozinha" migrados) | componente |
| Selo do ERP nos 5 estados; "Ajustar conexão" aberto só sem conexão; relatório em "Ver detalhes" | `features/configuracoes/erp.test.ts` (`estadoDoErp`) + `erp-config.test.tsx` | unit + componente |
| Indicação vazia → "Desligado"; Comandos → "Só para testes" | `followup-config.test.tsx`, `configuracoes.test.tsx` | componente |
| Desempenho: 5 números à vista; técnicos só em "Detalhes técnicos" | `features/desempenho/desempenho.test.tsx` | componente |
| Gráficos com título e "?"; números do período (4, 6, 2 → 12) | `features/desempenho/destaques.test.ts` + `desempenho.test.tsx` | unit + componente |
| Lojas e Qualidade dentro do limite, diálogos com a consequência | `features/lojas/__tests__/*`, `features/qualidade/__tests__/*` (varredor na pasta + textos dos diálogos) | componente |
| Nenhum "lead" visível | `painel-sem-texto-longo.test.ts` (motivo `lead`) | unit |
| 390 px sem rolar para o lado | conferência no navegador na integração (como nas M31 e M32) + classes `flex-wrap`/`min-w-0` cobertas nos testes de componente | manual + componente |
| Fluxos de hoje continuam | testes existentes de cada tela, migrados para os rótulos novos | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Design system: Interruptor, Selo, SequenciaPassos, Expansivel, `CartaoGrafico` com ajuda/destaque, varredor de textos e regra no DESIGN.md | 1 | — | `components/ui/{interruptor,selo,sequencia-passos,expansivel,cartao-grafico}.tsx` + testes, `components/ui/switch.tsx` (se o shadcn criar), `src/test/textos-curtos.ts`, `src/test/textos-curtos.test.ts`, `app/design/vitrine.tsx`, `DESIGN.md`, `package.json`/`package-lock.json` (se o switch pedir dependência) | #369 |
| T2 | Como sua IA atende e revisão do onboarding com menos texto | 1 | — | `features/perfil-atendimento/*`, `app/configuracoes/atendimento/page.tsx`, `features/onboarding/revisao-envio.tsx` + testes | #370 |
| T3 | Ajustes: Follow-up com interruptor e sequência, "Se o vendedor não responder" e Programa de indicação | 2 | T1 | `features/configuracoes/followup-config.tsx` (pode dividir em arquivos novos na mesma pasta), `followup.ts`, `followup*.test.*` | #371 |
| T4 | Ajustes: ERP com selo e blocos fechados, Comandos do cliente e cartão "Como sua IA atende" | 2 | T1 | `features/configuracoes/{erp-config,erp,configuracoes}.tsx/.ts` + testes, `app/configuracoes/page.tsx` | #372 |
| T5 | Desempenho: título e "?", números do período e "Detalhes técnicos" | 2 | T1 | `features/desempenho/*`, `components/ui/titulos-sora.test.tsx` | #373 |
| T6 | Lojas e Qualidade da IA com menos texto | 2 | T1 | `features/lojas/*`, `features/qualidade/*` | #374 |
| T7 | Varredor no painel todo, sem "lead", e limpeza do resto (Conversas, Kanban, Simulador, onboarding, login) | 3 | T1–T6 | `src/test/painel-sem-texto-longo.test.ts`, `features/{inbox,kanban,simulador,onboarding,auth}/*` (fora `revisao-envio.tsx`), `app/{simulador,onboarding}/page.tsx` | #375 |

**Arquivos compartilhados e dono por onda:** `package.json`/`package-lock.json`: T1 · migrations, `openapi.json` e cliente TS: ninguém · `src/test/frases.ts`: ninguém (fica como está) · `DESIGN.md`: T1.

## Riscos e decisões
- Varredor estático não vê texto montado em tempo de execução → o que vem do servidor fica de fora de propósito; o que é montado no painel com `${}` conta o resto da frase. Os testes de componente que já usam `conferirUmaFrasePorCartao` continuam valendo.
- Teste do Desempenho exige descrição em todo gráfico (`desempenho.test.tsx`) → T5 troca a exigência por "título + botão de ajuda".
- Testes que fixam textos longos (ERP "chave de acesso", prazo do retorno, "só aparece agora", "custo sem base de comparação", `/conforme a IA atender/`) → cada tarefa migra os seus: o texto vai para o "?" e o teste abre a ajuda antes de procurar.
- Interruptor salvando na hora com o formulário ao lado → `salvar(parcial)` sobre o último salvo, para não mandar edição pendente; coberto por teste.
- Bloco fechado escondendo erro → `Expansivel` com `aberto` controlado; quem salva abre o bloco se o erro for de campo de dentro.
- `app/design/` fica fora do varredor — motivo: a vitrine mostra exemplos do design system, inclusive textos de demonstração.
- Onda 3 com uma tarefa só (T7) — motivo: o teste do painel todo só fica verde depois que todas as telas estão limpas.

## Fora do escopo técnico
- Backend, endpoints, migrations, cliente TS.
- `StatTile.dica` (dica de passar o mouse) e os textos dentro do "?".
- Textos de erro e de toast (fora o "lead").

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-09 | Rascunho inicial |
| 2026-12-09 | Implementada na M33 (#369–#375) |
