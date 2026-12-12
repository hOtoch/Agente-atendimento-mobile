# Tech-spec 032 — Cliente não fica sem resposta depois do vendedor (opções da loja)

- **Status:** implementado em 2026-12-12 (M42)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M42 — Retorno da IA com opções da loja` (épico SCRUM-185 no Jira; SCRUM-138 é filha do épico e fecha no merge)
- **Branch:** `milestone/m42-retorno-ia-opcoes`

## Resumo da solução
O domínio do retorno (`domain/retorno_ia.py`) passa a decidir **por que** a IA volta: `ESPERA` (o cliente escreveu e ninguém respondeu, com ou sem fala anterior do vendedor, conforme a opção A) ou `CALADO` (opção B: o cliente não escreveu desde a transferência, o vendedor também não, o prazo de B venceu e a loja está aberta). A margem "prazo + 60 min" vira **espera de até 12 h**. Três campos novos na `ConfigFollowup` (migration 0023, padrões ligados) guardam as opções. A consulta das candidatas calcula a espera desde a última fala do vendedor (opção A) e a transferência sem mensagem do cliente (opção B). No `CALADO`, a IA devolve a conversa a si e manda a frase de retorno com a retomada do assunto, redigida pelo mesmo redator do follow-up (sem ferramentas).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `MotivoRetorno`, `decidir_retorno(...)`, `ESPERA_MAXIMA = 12 h`; `ConfigFollowup` com as opções novas e validação | `domain/retorno_ia.py`, `domain/followup.py` |
| application | `ConfigurarFollowup` aceita os campos; `RetornarIA` trata `ESPERA` (como hoje) e `CALADO` (devolve, avisa o vendedor, envia frase + retomada, evento `ia_retornou` com `motivo`) | `application/followup.py`, `application/retorno_ia.py` |
| application | `RedatorFollowup.redigir_retomada(candidato)`: instrução "retome de onde parou, sem inventar pedido novo" | `application/followup.py` (só o redator) |
| adapters | colunas novas (modelo, repositório, schema HTTP); consulta das candidatas com A, B e 12 h | `adapters/outbound/db/{models,followup,retorno_ia}.py`, `adapters/inbound/http/{followup,schemas_followup}.py` |
| frontend | duas chaves e o prazo de B na tela do Retorno da IA, inativas com "a IA nunca volta" | `frontend/src/features/configuracoes/followup-retorno.tsx`, `followup.ts` |

## Contratos
```python
# domain/followup.py — ConfigFollowup (novos campos)
retorno_apos_fala_vendedor: bool = True          # opção A
retorno_cliente_calado: bool = True              # opção B
retorno_calado_minutos: int = 15                 # 5 a 120 (RETORNO_CALADO_MIN/MAX_MINUTOS)

# domain/retorno_ia.py
ESPERA_MAXIMA = timedelta(hours=12)              # substitui JANELA_MARGEM_MIN

class MotivoRetorno(StrEnum):
    ESPERA = "espera"   # cliente escreveu e ficou sem resposta (retorno normal ou opção A)
    CALADO = "calado"   # opção B

@dataclass(frozen=True, slots=True)
class SituacaoEspera:
    dono_vendedor: bool
    transferido_em: datetime | None
    ultima_fala_vendedor_em: datetime | None     # desde a devolução (inclui o celular da loja)
    primeira_espera_em: datetime | None          # 1ª msg do cliente depois de max(transferência, última fala do vendedor)
    cliente_escreveu_desde_transferencia: bool
    prazo_min: int | None                        # None = a IA nunca volta (desliga A e B)
    apos_fala_vendedor: bool                     # opção A
    cliente_calado: bool                         # opção B
    prazo_calado_min: int

def decidir_retorno(
    s: SituacaoEspera, agora: datetime, horarios: HorarioFuncionamento
) -> MotivoRetorno | None: ...
```
Regras de `decidir_retorno` (hora local da loja):
- `prazo_min is None` ou `not dono_vendedor` → `None`.
- **ESPERA**: há `primeira_espera_em`, `prazo_min ≤ agora − primeira_espera_em ≤ ESPERA_MAXIMA`, e (vendedor não falou desde a transferência **ou** `apos_fala_vendedor`). Com a opção A desligada e o vendedor tendo falado → `None` (como hoje).
- **CALADO**: `cliente_calado`, nenhuma fala do vendedor, `not cliente_escreveu_desde_transferencia`, `prazo_calado_min ≤ agora − transferido_em ≤ ESPERA_MAXIMA` e loja aberta agora (sem horário cadastrado conta como aberta).
- "Uma vez por transferência" sai naturalmente: ao retomar, o dono vira IA; uma nova transferência abre outro ciclo.
- Endpoint: `PUT/GET /lojas/{loja_id}/config/followup` ganha `retorno_apos_fala_vendedor`, `retorno_cliente_calado` e `retorno_calado_minutos` (422 fora da faixa).
- Evento `ia_retornou` ganha `motivo` (`espera` | `calado`); os antigos ficam sem a chave (leitura trata como `espera`).

## Dados e migrations
- `0023_retorno_ia_opcoes`: em `config_followup`, `retorno_apos_fala_vendedor BOOLEAN NOT NULL DEFAULT true`, `retorno_cliente_calado BOOLEAN NOT NULL DEFAULT true`, `retorno_calado_minutos INTEGER NOT NULL DEFAULT 15` com `CHECK (retorno_calado_minutos BETWEEN 5 AND 120)`. Lojas existentes ganham as opções ligadas (decisão do dono). Loja sem linha usa os padrões do domínio. O `downgrade` remove as colunas.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| A ligada: vendedor falou, cliente escreveu depois → a IA volta | `tests/unit/domain/test_retorno_ia.py::test_opcao_a_*`, `tests/integration/test_retorno_ia_sql.py::test_opcao_a_vendedor_falou_e_cliente_escreveu` | unit + integration |
| B ligada: cliente calado, loja aberta → aviso + retomada, uma vez | `test_retorno_ia.py::test_opcao_b_*`, `tests/unit/application/test_retorno_ia.py::test_calado_devolve_envia_frase_e_retomada`, `test_retorno_ia_sql.py::test_opcao_b_cliente_calado` | unit + integration |
| B com loja fechada → retoma ao abrir se dentro de 12 h | `test_retorno_ia.py::test_opcao_b_fora_do_horario_espera_abrir`, `::test_opcao_b_passou_de_12h` | unit |
| Opções desligadas → igual a hoje | `test_retorno_ia.py::test_opcoes_desligadas_igual_a_hoje` (casos atuais parametrizados) | unit |
| "Nunca" → nada volta | `test_retorno_ia.py::test_nunca_desliga_tudo` | unit |
| Espera de até 12 h volta; mais velha não | `test_retorno_ia.py::test_espera_ate_12h`, `test_retorno_ia_sql.py::test_espera_de_3h_e_candidata` | unit + integration |
| Tela: opções ligadas por padrão, B 15 min (5 a 120), inativas com "nunca" | `frontend/src/features/configuracoes/followup-config.test.tsx` (casos novos), `tests/integration/test_followup_api.py::test_opcoes_do_retorno` | componente + integration |
| Config valida faixas | `tests/unit/domain/test_followup.py::test_retorno_calado_minutos_fora_da_faixa` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Opções do retorno: domínio, config, migration e API | 1 | — | `domain/retorno_ia.py`, `domain/followup.py`, `application/followup.py` (só `EntradaFollowup`/`ConfigurarFollowup`), `adapters/outbound/db/models.py`, `adapters/outbound/db/followup.py`, `adapters/inbound/http/{followup,schemas_followup}.py`, `migrations/versions/0023_*.py`, `openapi.json`, cliente TS (`frontend/src/lib/api/*`), testes de domínio/config/API | SCRUM-186 |
| T2 | Retorno com A, B e 12 h no SQL e no caso de uso | 2 | T1 | `adapters/outbound/db/retorno_ia.py`, `application/retorno_ia.py`, `application/followup.py` (só `RedatorFollowupLLM.redigir_retomada` e o Protocol `RedatorFollowup`), `infra/worker.py`/`infra/composicao.py` (montagem do redator no retorno), testes de retorno (unit + integration) | SCRUM-187 |
| T3 | Tela do Retorno da IA com as opções | 2 | T1 | `frontend/src/features/configuracoes/followup-retorno.tsx`, `followup.ts`, `followup-config.test.tsx`, `followup.test.ts` | SCRUM-188 |

**Arquivos compartilhados e dono por onda:** migrations, `openapi.json` e cliente TS: T1 (onda 1) · `application/followup.py`: T1 (onda 1), T2 (onda 2, só o redator) · `pyproject.toml`/`uv.lock`: nenhuma.

## Riscos e decisões
- **Retomada sem mensagem nova do cliente** → não roda o turno do agente (ele precisa de entrada nova). Usa o redator do follow-up, que já lê a ficha e as últimas mensagens e respeita a voz da loja, com uma instrução de retomada. A frase de retorno do domínio vai na frente, montada pelo código. Se o LLM falhar, sai só a frase fixa (o cliente não fica sem nada).
- **Espera de até 12 h fora do horário (A e normal)** → a IA volta como hoje, dizendo quando a loja abre. Só B espera o horário (PRD).
- **Prazo + 60 min deixa de existir** → a janela da consulta passa a ser `agora − 12 h`; o índice já usado continua servindo (filtro por `leads.dono = 'vendedor'` primeiro).
- **Opções ligadas para lojas existentes** → muda o comportamento em produção no deploy; registrado no PRD (decisão do dono) e no `context.md` §10.
- **Vendedor e IA ao mesmo tempo** → o `RetornarIA` já roda sob a trava da conversa e relê a situação antes de agir; `devolver` levanta `ConflitoDono` se o vendedor assumiu.

## Fora do escopo técnico
- Follow-up com dono vendedor.
- Mudar o `vigia` ou a mensagem de espera dele.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial |
| 2026-12-12 | A montagem do `RetornarIA` com o redator ficou em `infra/ganchos/retorno_ia.py` (com `composicao.montar_redator_followup`), onde ele já era montado. A retomada também cai na frase fixa se o texto citar valor. Implementada |
