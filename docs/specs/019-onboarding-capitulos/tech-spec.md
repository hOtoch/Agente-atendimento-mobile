# Tech-spec 019 — Onboarding em 3 capítulos e menos texto

- **Status:** aprovado em 2026-12-08 (aprovação automática autorizada pelo dono)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M31 — Onboarding em capítulos`
- **Branch:** `milestone/m31-onboarding-capitulos`

## Resumo da solução
O servidor continua com as mesmas 11 abas (`Aba`), o mesmo estado e as mesmas validações: os capítulos são só um agrupamento no painel. Uma função pura do frontend (`capitulos.ts`) diz a que capítulo cada aba pertence, o estado de cada capítulo e a navegação. Dois componentes novos no design system (`AjudaCampo`, o "?", e `Capitulos`, os três cartões) e a prop `ajuda` em `CartaoPergunta` e `Campo` tiram os textos longos da tela. A aba Negócio passa a ter uma pergunta por vez. O exemplo de preço é calculado no backend por uma rota nova que recebe as regras ainda não salvas e usa as funções de domínio que a IA já usa (`calcular_pagamento`, `parcela_ate`).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `exemplo_preco(preco, regras, taxas, aceita_debito) -> ExemploPreco` (puro) | `backend/app/domain/pagamento.py` |
| application | `CasosDeUsoConfig.exemplo_preco(loja_id, entrada, preco_exemplo)`: valida a entrada com `montar_config_preco` (sem salvar), lê taxas e pagamento salvos, chama o domínio | `backend/app/application/config/casos_de_uso.py` |
| adapters | `POST /lojas/{loja_id}/config/preco/exemplo` no router de config (já protegido por `loja_autorizada_admin_altera`) | `backend/app/adapters/inbound/http/config.py`, `schemas_config.py` |
| frontend: design system | `AjudaCampo`, `Capitulos`, prop `ajuda` em `CartaoPergunta` e `Campo` | `frontend/src/components/ui/...` |
| frontend: onboarding | `capitulos.ts`, cabeçalho de capítulos, Negócio uma por vez, exemplo de preço, textos enxutos | `frontend/src/features/onboarding/...` |

## Contratos

### Domínio (`domain/pagamento.py`)
```python
@dataclass(frozen=True, slots=True)
class ExemploPreco:
    preco: Dinheiro
    pix: Dinheiro                     # calcular_pagamento(..., PixDinheiro()).total_pago
    debito: Dinheiro | None           # None se a loja não aceita débito
    parcela_maxima: ParcelaAte | None # parcela_ate(preco, regras, taxas); None se não parcela ou sem taxa
    sem_juros: ParcelaAte | None      # só com repassa_taxa e sem_juros_ate >= 2: N parcelas de preco/N
    depende_de_taxas: bool            # repassa_taxa e falta taxa para o crédito (ou para o débito com_taxa)

def exemplo_preco(
    preco: Dinheiro, regras: RegrasPreco, taxas: TabelaTaxas, *, aceita_debito: bool
) -> ExemploPreco
```
- Sem desconto e sem troca (`Dinheiro.zero()`); bandeira `None` (maior taxa), a mesma conta que a IA faz.
- `TaxaNaoCadastrada` no débito `com_taxa` → `debito=None` e `depende_de_taxas=True` (nunca levanta).
- Exemplos-teste (do PRD): R$ 3.000 + Pix 5% → `pix` 2.850,00; 12x sem repasse → `parcela_maxima` 12 × 250,00; repasse sem taxas → `parcela_maxima=None`, `depende_de_taxas=True`; sem juros até 6 com repasse → `sem_juros` 6 × 500,00.

### Rota
`POST /lojas/{loja_id}/config/preco/exemplo`
- Corpo `ExemploPrecoIn`: os campos de `PrecoSchema` (o formulário como está na tela) + `preco_exemplo: Num = 3000`.
- Resposta `ExemploPrecoSchema`: `preco`, `pix`, `debito | null`, `parcela_maxima: {parcelas, valor_parcela} | null`, `sem_juros: {parcelas, valor_parcela} | null`, `depende_de_taxas: bool`. Valores em string decimal com 2 casas (padrão `Num` do projeto).
- 422 com os erros por campo, no mesmo formato de `PUT /config/preco` (mesma validação); `preco_exemplo` ≤ 0 → 422 no campo `preco_exemplo`.
- Não grava nada (sem `commit`).
- Rota nova em `/lojas/{loja_id}` já fica coberta pelo `test_rotas_protegidas.py`.

### Design system (`components/ui`)
```tsx
// ajuda-campo.tsx — o "?" que mostra/esconde uma explicação logo abaixo
<AjudaCampo rotulo="Parcelas sem juros" >Texto da ajuda (pode ter mais de uma frase)</AjudaCampo>
// botão `aria-label="Ajuda: <rotulo>"`, `aria-expanded`, `aria-controls`; texto em `text-sm text-muted-foreground`; fechado por padrão
// Exporta também `useAjuda()` / partes, se for preciso separar o botão (no título) do texto (abaixo).

// cartao-pergunta.tsx e campo.tsx ganham `ajuda?: ReactNode`
// o "?" fica ao lado do título/rótulo; o texto abre abaixo dele; `dica` continua para no máximo uma frase curta.

// capitulos.tsx — os três cartões do topo (genérico, sem saber de onboarding)
type ItemCapitulo = { id: string; titulo: string; estado: "pronto" | "agora" | "a-seguir"; detalhe?: string }
<Capitulos itens={ItemCapitulo[]} aoEscolher={(id) => void} rotulo="Capítulos do onboarding" />
// lista ordenada (`<ol>`), cada item é um `<button>`; o atual tem `aria-current="step"`;
// estado em texto ("Pronto", "Agora", "A seguir") + cor de token (success / primary / muted-foreground), nunca só cor.
// em 390 px: sem rolagem lateral (grid que quebra ou versão compacta).
```

### Capítulos (`features/onboarding/capitulos.ts`, puro)
```ts
export type IdCapitulo = "loja" | "regras" | "conectar"
export const CAPITULOS: { id: IdCapitulo; titulo: string; abas: IdPasso[] }[]
// loja: negocio, loja, vendedores, atendimento · regras: preco, pagamento, taxas, troca, estoque · conectar: whatsapp, revisao
export function capituloDaAba(aba: IdPasso): IdCapitulo
export function estadoDosCapitulos(estado: EstadoOnboarding, abaAtual: IdPasso): ItemCapitulo[]
//   "pronto" = todas as abas não opcionais completas (adiada conta como completa, `estadoDaAba`); "agora" = capítulo da abaAtual (prevalece);
//   detalhe do atual = "N de M" (posição da aba no capítulo, contando a opcional)
export function abaAoEscolherCapitulo(estado: EstadoOnboarding, cap: IdCapitulo): IdPasso  // 1ª pendente não opcional, senão a 1ª
export function vizinhas(aba: IdPasso): { anterior: IdPasso | null; proxima: IdPasso | null }  // ordem dos capítulos
```
A ordem de navegação é a dos capítulos (negocio, loja, vendedores, atendimento, preco, pagamento, taxas, troca, estoque, whatsapp, revisao). Ela difere de `PASSOS` e de `Aba` no servidor, que põem `atendimento` depois de `whatsapp`: para ir à próxima etapa use `vizinhas`, nunca o índice em `PASSOS`.

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Três capítulos, sem a fileira de 11 abas | `features/onboarding/onboarding.test.tsx` (lista "Capítulos do onboarding" com 3 itens; nenhum `tablist` de abas) | componente |
| "Agora" e "2 de 4" em Dados da loja; demais "A seguir" | `capitulos.test.ts` (`estadoDosCapitulos`) + `onboarding.test.tsx` | unit + componente |
| Sua loja "Pronto" com Atendimento em branco | `capitulos.test.ts` | unit |
| Clicar em Suas regras abre a 1ª pendente | `capitulos.test.ts` (`abaAoEscolherCapitulo`) + `onboarding.test.tsx` | unit + componente |
| Fim do capítulo leva ao próximo | `capitulos.test.ts` (`vizinhas`) + `onboarding.test.tsx` (salvar e continuar em Atendimento → Preço) | unit + componente |
| `?passo=taxas` cai em Taxas, capítulo Suas regras | `onboarding.test.tsx` | componente |
| Negócio uma pergunta por vez, "Pergunta N de 10", Próxima salva | `aba-negocio.test.tsx` | componente |
| Negócio liberado = resumo só leitura | `aba-negocio.test.tsx` | componente |
| "?" abre e fecha, nome acessível e `aria-expanded` | `components/ui/ajuda-campo.test.tsx`, `cartao-pergunta.test.tsx`, `campo.test.tsx` | componente |
| No máximo uma frase de apoio por cartão | teste novo `features/onboarding/textos.test.tsx`: renderiza cada etapa com a API falsa e confere que nenhum `[data-slot=cartao-pergunta]` tem dica visível com mais de uma frase (conta `. ` / `? ` / `! `) | componente |
| Pix 5% → R$ 2.850,00 sem salvar | backend `tests/unit/test_exemplo_preco.py` (domínio) + `tests/integration/test_config_api.py` (rota) + `passo-preco.test.tsx` (chama a rota com o formulário atual, mostra o valor) | unit + integration + componente |
| 12x sem repasse → 12x de R$ 250,00 | `test_exemplo_preco.py` + `passo-preco.test.tsx` | unit + componente |
| Repasse sem taxas → depende das taxas, leva à etapa Taxas | `test_exemplo_preco.py` + `passo-preco.test.tsx` | unit + componente |
| Campo inválido → pede para ajustar, sem números | `test_config_api.py` (422 por campo) + `passo-preco.test.tsx` | integration + componente |
| 390 px sem rolagem lateral | `capitulos.test.tsx` (classes de quebra) e conferência no navegador na integração | componente + manual |
| Fluxo completo segue funcionando | suíte existente do onboarding verde (salvar, adiar, planilha, WhatsApp, envio), ajustando só navegação e textos | regressão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Exemplo de preço no backend (domínio, caso de uso e rota) | 1 | — | `backend/app/domain/pagamento.py`, `backend/app/application/config/casos_de_uso.py`, `backend/app/adapters/inbound/http/config.py`, `backend/app/adapters/inbound/http/schemas_config.py`, `backend/tests/unit/test_exemplo_preco.py` (novo), `backend/tests/integration/test_config_api.py`, `backend/tests/unit/test_rotas_protegidas.py` (rota nova em `ESCRITAS_DO_ADMIN`), `frontend/src/lib/api/openapi.json`, `frontend/src/lib/api/schema.d.ts` | #348 |
| T2 | Ajuda "?" e capítulos no design system | 1 | — | `frontend/src/components/ui/ajuda-campo.tsx` (+ teste, novo), `frontend/src/components/ui/capitulos.tsx` (+ teste, novo), `frontend/src/components/ui/cartao-pergunta.tsx` (+ teste), `frontend/src/components/ui/campo.tsx` (+ teste), `frontend/src/app/design/vitrine.tsx`, `frontend/src/app/design/design-page.test.tsx`, `DESIGN.md` (§5 regra "uma frase por cartão" e §8.3 componentes) | #349 |
| T3 | Modelo dos capítulos e títulos curtos das etapas | 1 | — | `frontend/src/features/onboarding/capitulos.ts` (+ `capitulos.test.ts`, novos), `frontend/src/features/onboarding/passos.ts` (descrições de no máximo uma frase curta) | #350 |
| T4 | Cabeçalho de capítulos e navegação do onboarding | 2 | T2, T3 | `frontend/src/features/onboarding/onboarding.tsx`, `onboarding.test.tsx`, `rodape-aba.tsx` | #351 |
| T5 | Sobre o seu negócio: uma pergunta por vez | 2 | T2 | `frontend/src/features/onboarding/aba-negocio.tsx`, `aba-negocio.test.tsx` | #349 |
| T6 | Regras de preço com o exemplo ao vivo e ajudas | 2 | T1, T2 | `frontend/src/features/onboarding/passo-preco.tsx`, `passo-preco.test.tsx`, `exemplo-preco.tsx` (+ teste, novo) | #353 |
| T7 | Menos texto nas demais etapas e teste de "uma frase por cartão" | 2 | T2 | `frontend/src/features/onboarding/{passo-perfil,passo-pagamento,adiar-reuniao,importar-planilha,passo-grade,passo-whatsapp,revisao-envio,aba-atendimento,importar-vendedores-erp,fotos-estoque}.tsx` (+ testes existentes deles), `frontend/src/features/onboarding/textos.test.tsx` (novo) | #349 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T1 (onda 1) · `DESIGN.md`: T2 · `frontend/package.json`: ninguém (o "?" é um botão com `aria-expanded`, sem biblioteca nova).

T6 precisa do tipo da resposta gerado pela T1 (`schema.d.ts`), por isso fica na onda 2. T7 não mexe em `passo-preco.tsx` nem em `aba-negocio.tsx` (T6 e T5); o `textos.test.tsx` da T7 cobre todas as etapas, inclusive as da T5 e T6, e roda depois da integração da onda 2 (se falhar por texto de T5/T6, o orquestrador corrige na integração).

## Riscos e decisões
- `onboarding.test.tsx` (911 linhas) navega pelas abas → T4 troca só a forma de navegar (capítulos e marcadores de etapa), mantendo as asserções de comportamento (salvar, adiar, envio).
- Corridas no exemplo ao vivo → debounce de ~400 ms e descarte de respostas antigas (id da última requisição); `AbortController` quando disponível.
- Texto longo virar "?" esconde informação → a regra é mover, nunca apagar regra de negócio; o que é aviso de consequência (ex.: "o vendedor recebe um resumo") vai para a ajuda.
- Gradiente na barra de progresso, como no protótipo → não; mantém a regra da spec 018 (gradiente só em marca e IA).
- O exemplo usa a maior taxa entre as bandeiras → é o mesmo número que a IA dá ao cliente; registrado no texto da ajuda do cartão.

## Fora do escopo técnico
- Mudar `Aba`, o estado do onboarding, as validações ou o que conta como completo no servidor.
- Componentes das grades (`DataGrid`) por dentro.
- Outras telas (Desempenho, Configurações, Conversas, Lojas).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial e aprovação automática autorizada pelo dono |
| 2026-12-08 | Integração da onda 1: a ordem de navegação é a dos capítulos, não a de `PASSOS` (o servidor põe Atendimento depois do WhatsApp); `ItemCapitulo` vem só de `@/components/ui/capitulos`; a rota do exemplo entra em `ESCRITAS_DO_ADMIN` no teste de varredura; erros das regras e de `preco_exemplo` saem juntos num único 422. |
| 2026-12-08 | Integração da onda 2: `grades.ts` entra na posse da T7 (as descrições das grades moram em `DefinicaoGrade`, que ganhou `ajuda`); o `textos.test.tsx` passou a cobrir Negócio (uma por vez e resumo) e Preço; o cartão "Planilha de …" e dois textos de Negócio e Preço foram encurtados na integração. A sessão reiniciou no meio da onda 2 e os operários foram retomados das próprias worktrees. |
| 2026-12-08 | Implementada (M31). Conferência no navegador: título repetido do topo removido (o título da página passou a ser "Vamos colocar a sua loja no ar") e pendências resumidas ("Faltam N itens" com a lista no ?; Negócio não repete a lista). |
