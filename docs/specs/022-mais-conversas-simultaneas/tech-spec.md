# Tech-spec 022 — Mais conversas simultâneas (resposta mais rápida no pico)

- **Status:** aprovado em 2026-12-09
- **PRD:** [prd.md](prd.md)
- **Formato:** issue única (#382)
- **Branch:** `task/022-mais-conversas-simultaneas`

## Resumo da solução
O `WorkerSettings` passa a declarar `max_jobs` lido de `Settings.worker_max_jobs` (padrão 40, mínimo 1; env
`WORKER_MAX_JOBS`). O padrão de `fila_janela_s` cai de 10.0 para 6.0. Um teste de integração prova que nenhuma
conexão do pool fica emprestada enquanto o `LLMPort.responder` está rodando; **só se ele falhar** entra o decorador
`LLMSemConexaoPresa` (infra), que faz `commit` da sessão do turno antes de cada chamada ao LLM. O `ProcessarConversa`
recebe a janela e grava `tempo_fila_ms` no evento `llm_uso` do rastro. O teste de carga k6 (sem custo) compara 10 e 40
vagas e o resultado vai para `docs/black-friday.md`.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | nada | — |
| application | `ProcessarConversa(..., janela_s: float \| None = None)`; no início da rodada calcula a espera na fila; `llm_uso` ganha `tempo_fila_ms` | `backend/app/application/agente/processar_conversa.py` |
| adapters / infra | `Settings.worker_max_jobs` (`Field(40, ge=1)`), `fila_janela_s = 6.0`; `WorkerSettings.max_jobs`; `montar_processar_conversa` repassa `settings.fila_janela_s`; se o teste exigir, `LLMSemConexaoPresa(llm, session)` aplicado em `montar_processar_conversa` | `backend/app/infra/settings.py`, `backend/app/infra/worker.py`, `backend/app/infra/composicao.py` |
| frontend | nada | — |
| agente / prompt | nada (prompt e ferramentas intactos) | — |

## Contratos
```python
# backend/app/infra/settings.py
worker_max_jobs: int = Field(default=40, ge=1)
"""Conversas (jobs) atendidas ao mesmo tempo por worker. Teste de 2026-12-09: com 10 (padrao do arq) a fila
somava ~20 s a resposta no pico de 30+ conversas."""
fila_janela_s: float = 6.0  # era 10.0 (decisao de 2026-11-22, revista em 2026-12-09, spec 022)

# backend/app/infra/worker.py
class WorkerSettings:
    max_jobs = get_settings().worker_max_jobs   # lido no import, como o redis_settings

# backend/app/application/agente/processar_conversa.py
# tempo_fila_s = max(0, inicio_da_rodada_parede - (ultima_entrada_consumida.criado_em + janela_s))
# so e gravado quando janela_s e o relogio de parede existem; arredondado em ms como os demais campos.

# backend/app/infra/composicao.py (so se o teste de integracao falhar sem ele)
class LLMSemConexaoPresa:
    """LLMPort que encerra a transacao da sessao do turno antes de cada chamada ao modelo."""
    def __init__(self, llm: LLMPort, session: AsyncSession) -> None: ...
    async def responder(self, sistema, mensagens, ferramentas, max_tokens=1024) -> RespostaLLM:
        await self._session.commit()   # commit, nunca rollback: os repositorios ja commitam por metodo
        return await self._llm.responder(sistema, mensagens, ferramentas, max_tokens)
```
- Rastro: evento `llm_uso` ganha a chave opcional `tempo_fila_ms` (int). Rastros antigos não têm a chave;
  `adapters/outbound/db/metricas.py` não lê essa chave (nada muda no Desempenho).
- Env novo: `WORKER_MAX_JOBS` (`.env.example` com o padrão e o comentário). `FILA_JANELA_S` muda só o padrão.

## Dados e migrations
Nenhuma. O campo novo fica dentro do JSON `rastro_turno.dados` (evento `llm_uso`).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Padrão de 40 conversas por worker | `tests/unit/infra/test_worker_vagas.py::test_worker_atende_ate_40_conversas_por_padrao` (arquivo novo) (`WorkerSettings.max_jobs == get_settings().worker_max_jobs == 40`) | unit |
| `WORKER_MAX_JOBS=20` vale; `0`, negativo e texto impedem a subida | `tests/unit/test_settings.py::test_worker_max_jobs_do_ambiente` e `::test_worker_max_jobs_invalido_recusa` (`ValidationError`) | unit |
| Rodada começa 6 s depois da última mensagem | `tests/unit/test_settings.py::test_janela_padrao_e_6_segundos` + `tests/unit/infra/test_composicao.py` (agendador do worker usa `fila_janela_s`, já existe) | unit |
| Nenhuma conexão do banco ocupada durante a chamada à IA | `tests/integration/test_turno_sem_conexao_presa.py::test_turno_nao_segura_conexao_do_banco_durante_o_llm` (LLM espião anota `engine.pool.checkedout()` dentro de `responder`; espera 0 em todas as chamadas, inclusive na rodada com ferramenta); docstring cita o teste de 2026-12-09 | integration |
| Tempo de fila no rastro (0 sem espera) | `tests/unit/application/agente/test_processar_telemetria.py`: `::test_llm_uso_grava_tempo_de_fila` (relógio de parede falso: entrada às t0, rodada em t0+6+12 → 12000 ms) e `::test_tempo_de_fila_zero_quando_nao_esperou` (rodada em t0+6 → 0) e `::test_sem_janela_nao_grava_tempo_de_fila` | unit |
| k6: com 40 vagas a fila some, nada perdido ou duplicado | execução manual de `infra/k6/rodar_carga.sh` com `LLM_FAKE_LATENCIA_MS=8400 LLM_FAKE_JITTER_MS=2000 RATE_POR_MIN=80` e `WORKER_MAX_JOBS=10` vs `40`; resultado em `docs/black-friday.md` | carga (manual, sem custo) |
| Média perto de 15 s em produção | teste real do dono depois do deploy; conferido no rastro (`tempo_resposta_ms`, `tempo_fila_ms`) | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Worker com 40 vagas, janela de 6 s, turno sem conexão presa durante a IA e tempo de fila no rastro | — | — | `backend/app/infra/settings.py`, `backend/app/infra/worker.py`, `backend/app/infra/composicao.py`, `backend/app/application/agente/processar_conversa.py`, `.env.example`, `backend/tests/unit/infra/test_worker_vagas.py` (novo), `backend/tests/unit/test_settings.py`, `backend/tests/unit/infra/test_composicao.py`, `backend/tests/unit/application/agente/test_processar_telemetria.py`, `backend/tests/integration/test_turno_sem_conexao_presa.py`, testes existentes que fixam a janela de 10 s | #382 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json` + cliente TS: nenhum.

Depois da integração (orquestrador, na `/executar`): rodar o k6 nas duas configurações e registrar em
`docs/black-friday.md` no commit `docs(onboarding)`; registrar a decisão nova da janela e das vagas no `context.md` §10.

## Riscos e decisões
- **Limite da conta da OpenAI** (~16 chamadas/s no pico com 40 vagas) → o adaptador já repete com espera em 408/409/429/5xx e cai no
  modelo reserva; o dono confere o limite no painel da OpenAI e, se preciso, baixa `WORKER_MAX_JOBS` no `.env` (sem deploy de código).
- **Pool de 15 conexões por processo** → resolvido pelo item "sem conexão presa"; com o turno usando o banco só em rajadas curtas,
  40 jobs dividem 15 conexões. Se o k6 mostrar espera no pool, ajustar `pool_size` vira outra issue.
- **`LLMSemConexaoPresa` faz commit no meio do turno** → é o comportamento que os repositórios já têm (commit por método); o descarte de
  resposta já aceita que gravações das ferramentas fiquem. Decisão: `commit`, nunca `rollback` (rollback perderia algo pendente).
- **Janela de 6 s gera mais respostas descartadas** quando o cliente escreve com 6 a 10 s de intervalo → custo pequeno de IA; o limite de
  2 descartes seguidos continua. Medir depois pelo evento de descarte.
- **Worker reiniciando refaz até 40 rodadas** → igual a hoje em escala; trava expira em 120 s, nada se perde.
- **`job_timeout` (300 s) maior que a trava (120 s)** → pegadinha já documentada, sem mudança; fora do escopo.
- **O CD vai rodar o roteiro real da Power** (≈ US$ 0,61, autorizado no CLAUDE.md §1.6), porque `processar_conversa.py` é código da conversa.
- Decisão: padrão 40 no código (e não só no `.env` da VPS) para o deploy aplicar sozinho, como o dono pediu ("direto 40").

## Fora do escopo técnico
- `pool_size`/`max_overflow` explícitos na engine.
- Aplicar o `LLMSemConexaoPresa` no follow-up (cron, um envio por vez, não disputa vaga).
- Mostrar `tempo_fila_ms` no Desempenho.
- Segundo worker no systemd/CD.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-09 | Rascunho inicial |
| 2026-12-09 | Implementação (#382): o teste de integração passou sem correção (`engine.pool.checkedout() == 0` nas chamadas ao LLM, com controle negativo que falha com um `select 1` aberto), então o `LLMSemConexaoPresa` **não foi criado**. `montar_processar_conversa` ganhou o parâmetro `janela_s` (ela não recebe `settings`); quem repassa `settings.fila_janela_s` é o `criar_processador`. `tempo_fila_ms` também é gravado quando a resposta é descartada. |
