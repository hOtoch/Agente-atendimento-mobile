# Tech-spec 039 — Tela do caso no "Eval da IA" mais simples

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-273)
- **Branch:** `task/039-tela-caso-eval`

## Resumo da solução
A tela do caso (`frontend/src/features/eval/caso.tsx`, `tentativa.tsx`, `conversa.tsx`) é reescrita em formato de chat:
- as falas usam o `MessageBubble` do design system;
- cada ferramenta vira uma linha curta num `Expansivel` fechado;
- a resposta da tentativa selecionada fecha o chat, com o rótulo "Resposta avaliada";
- o seletor de tentativa é um `Tabs`, que abre na primeira tentativa reprovada;
- o veredito do juiz fica junto da resposta;
- as checagens, a ficha, o estado e o ambiente vão para um `Expansivel` "Detalhes técnicos".

No backend muda uma regra só: para a tentativa contar como revisada, as checagens exigidas passam a ser apenas as aplicáveis que **reprovaram**, em vez de todas as aplicáveis. Exceção (ajuste na execução): sem critério do juiz e sem nada reprovado (caso sem rubrica ou juiz fora do ar), continuam todas as aplicáveis, porque são o único veredito. Não há tabela, rota nem schema novo.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | sem mudança de código: `AlvosTentativa.checagens` passa a significar "checagens que o admin precisa marcar" (as que reprovaram); docstring atualizada | `backend/app/domain/eval_curadoria.py` |
| application | `TentativaEval` ganha `reprovadas` (aplicáveis com `passou` falso); `alvos` usa `reprovadas`; `tentativas_do_item` lê `checagens[].passou` | `backend/app/application/eval_curadoria.py` |
| adapters / infra | nada. A API continua aceitando marcação em qualquer checagem do item, e as marcações antigas ficam como estão | — |
| frontend | chat, seletor, veredito, detalhes; `alvosDaTentativa` (atalho "Concordo com tudo") passa a incluir só as checagens reprovadas; `tentativaInicial(tentativas)` escolhe a aba | `frontend/src/features/eval/*` |
| agente / prompt | nada | — |

## Contratos
```python
# application/eval_curadoria.py
@dataclass(frozen=True, slots=True)
class TentativaEval:
    numero: int
    valida: bool
    criterios: tuple[str, ...]
    checagens: tuple[str, ...]      # todas
    aplicaveis: tuple[str, ...]     # as que se aplicam
    reprovadas: tuple[str, ...]     # aplicaveis com passou == False (o admin marca so estas)

    @property
    def alvos(self) -> AlvosTentativa:
        return AlvosTentativa(criterios=self.criterios, checagens=self.reprovadas)
```
```ts
// frontend/src/features/eval/formatar.ts
export function alvosDaTentativa(t: TentativaLida): Alvo[]   // critérios do juiz + checagens aplicáveis que reprovaram
export function tentativaInicial(ts: readonly TentativaLida[]): number  // número da 1ª com passou === false; senão a 1ª
```
- O dict da tentativa já traz `checagens[].passou` (`item_para_dict` do eval). O teste de contrato `tests/contract/test_item_eval_contrato.py` passa a conferir essa chave.
- Endpoints: sem mudança.

## Dados e migrations
Nenhuma. As marcações já gravadas em checagens que passaram continuam no banco. Elas não entram na concordância (já era assim) e deixam de ser exigidas.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Histórico como chat; ferramenta em linha curta que abre | `frontend/src/features/eval/__tests__/caso.test.tsx` — "mostra o histórico como chat e a ferramenta fechada" | componente |
| Resposta avaliada depois da última fala do cliente | `caso.test.tsx` — "marca a resposta avaliada no fim da conversa" | componente |
| Abre na 1ª tentativa reprovada; todas aprovadas → 1 | `__tests__/formatar.test.ts::tentativaInicial` + `caso.test.tsx` — "abre na tentativa reprovada" | unit TS + componente |
| Trocar de tentativa mostra só a dela | `caso.test.tsx` — "trocar a tentativa troca resposta, veredito e detalhes" | componente |
| Juiz rodou: só critérios com Concordo/Discordo; "Concordo com tudo" grava só os critérios | `caso.test.tsx` + `__tests__/formatar.test.ts::alvosDaTentativa`; `backend/tests/unit/application/test_eval_curadoria.py::test_tentativa_revisada_sem_marcar_checagens_que_passaram` | componente + unit |
| Reprovada por checagem: a checagem aparece com motivo e marcação, e marcá-la revisa | `caso.test.tsx` — "checagem que reprovou fica junto da resposta"; `test_eval_curadoria.py::test_tentativa_reprovada_por_checagem_revisada_com_a_checagem` | componente + unit |
| Detalhes técnicos: todas as checagens, ficha, estado, ambiente, sem botão nas que passaram | `caso.test.tsx` — "detalhes técnicos fechados, sem marcação nas checagens que passaram" | componente |
| Golden considera revisado o caso só com os critérios marcados | `backend/tests/unit/application/test_eval_curadoria.py::test_golden_pronto_com_so_criterios_marcados` | unit |
| Contrato: dict traz `checagens[].passou` | `tests/contract/test_item_eval_contrato.py` | contract |
| Fumaça no mesmo chat, sem marcação | `caso.test.tsx` — teste da fumaça existente, ajustado | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Regra: tentativa revisada exige só as checagens que reprovaram | 1 | — | `backend/app/application/eval_curadoria.py`, `backend/app/domain/eval_curadoria.py` (docstring), `backend/tests/unit/application/test_eval_curadoria.py`, `backend/tests/unit/domain/test_eval_curadoria.py`, `backend/tests/contract/test_item_eval_contrato.py` | EQ-274 |
| T2 | Tela do caso em formato de chat | 1 | — | `frontend/src/features/eval/{caso,tentativa,conversa,formatar,fixtures}.ts(x)`, `frontend/src/features/eval/__tests__/caso.test.tsx`, `frontend/src/features/eval/__tests__/formatar.test.ts` (novo) | EQ-275 |

**Arquivos compartilhados e dono por onda:** nenhum (`pyproject.toml`, migrations, `openapi.json` e cliente TS não mudam).

As duas tarefas são independentes. A tela calcula sozinha o que marcar, e a regra do backend só afeta a contagem de "revisado".

## Riscos e decisões
- A tela e o backend podem divergir sobre o que precisa ser marcado. Mitigação: as duas regras são a mesma frase ("critérios do juiz + checagens aplicáveis que reprovaram"), cada uma tem teste, e o revisor confere as duas.
- Usar `MessageBubble`, que é do inbox, para o chat. Motivo: já tem o lado cliente/IA e o símbolo da IA, o que evita outro balão. Se ele exigir props que não cabem (horário, mídia), elas são opcionais.
- Decisão: o seletor de tentativa usa `Tabs` do design system. Cada aba leva "Tentativa N" e o selo passou, reprovou ou não contou.
- Decisão: as marcações antigas em checagens que passaram não são apagadas (PRD, fora do escopo). A API continua aceitando marcar qualquer checagem do item, o que evita uma mudança de contrato à toa.

## Fora do escopo técnico
- Lista de rodadas e de casos (`rodada.tsx`, `rodadas.tsx`), `decisao.tsx`, a API e o banco.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Ajuste na execução: `TentativaEval.alvos` e `checagensParaMarcar` (front) exigem todas as aplicáveis quando não há critério do juiz nem checagem reprovada (os 10 casos sem rubrica nunca contariam como revisados); testes `test_sem_criterio_do_juiz_revisa_marcando_as_checagens_aplicaveis` e "caso sem critério do juiz" em `caso.test.tsx` |
| 2026-12-15 | Rascunho inicial |
