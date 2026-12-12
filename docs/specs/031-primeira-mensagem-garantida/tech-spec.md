# Tech-spec 031 — Primeira mensagem garantida

- **Status:** implementado em 2026-12-12 (M41)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M41 — Primeira mensagem garantida` (épico SCRUM-167 no Jira; SCRUM-137 é filha do épico e fecha no merge)
- **Branch:** `milestone/m41-primeira-mensagem-garantida`

## Resumo da solução
Uma regra única de domínio decide o que fazer quando uma mensagem não foi respondida: na 1ª falha há nova tentativa e na 2ª a conversa vai ao vendedor. Quatro caminhos usam essa regra: a falha do turno, o turno que estoura o tempo, o reinício do worker e a varredura.

| Risco (PRD) | O que muda |
|---|---|
| 1. Fila cai entre gravar e agendar | A mensagem repetida que ainda não foi atendida (depois do cursor) é agendada de novo. A varredura de 5 min é a rede de segurança. |
| 2. Turno estoura o tempo | Tempo-limite interno do turno (240 s), menor que o do job (300 s): a nossa camada recebe um erro comum e tem tempo de arrumar. Falha ou estouro → o cursor volta para antes da mensagem, há 1 nova tentativa e depois o vendedor. Cancelamento (deploy) → o cursor volta e o arq roda o job de novo. |
| 3. Trava menor que o turno | Trava de 300 s, renovada a cada 60 s enquanto o turno roda. |
| 4. Duas conversas por lead | Índice único em `conversas.lead_id` (a migration junta as duplicadas que já existem) e `INSERT ... ON CONFLICT DO NOTHING`. |
| 5. Mídia não suportada | O normalizador para de descartar vídeo, localização, contato, figurinha e reação e devolve o tipo. O domínio decide a ação. A entrada é gravada como texto-marcador (`[cliente enviou um vídeo]`). Vídeo, localização ou contato com a IA: transferência sem LLM. Com o vendedor: aviso. |

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `decidir_apos_falha(falhas_na_mensagem)` → `NOVA_TENTATIVA \| VENDEDOR`; `TipoNaoSuportado`, `marcador(tipo)`, `ler_marcador(texto)`, `acao_para_midia(tipo, primeira_mensagem, dono)` → `TRANSFERIR \| AVISAR \| ATENDER \| IGNORAR` | `domain/resiliencia.py` (novo), `domain/midia.py` (novo) |
| domain | Motivos `midia_nao_suportada` e `turno_falhou` contam como Falha técnica | `domain/metricas.py` |
| application | Trava com `renovar`; renovação durante o turno; falha, estouro e cancelamento do turno; mensagem repetida pendente reagenda | `application/agendamento.py`, `application/canal.py` |
| application | Decisão da mídia na entrada (grava o marcador e agenda ou avisa) | `application/whatsapp.py` |
| application / agente | Tempo-limite interno do turno; cursor rebobinado na falha; gancho `midia_nao_suportada` (transfere sem LLM, com a frase fixa) | `agente/processar_conversa.py`, `agente/turno/midia_nao_suportada.py` (novo), `agente/turno/__init__.py` |
| application | Varredura "sem resposta há 5 min" | `application/varredura_sem_resposta.py` (novo) |
| adapters | Normalizador devolve `NaoSuportada(tipo, contato)`; conversa única; consulta da varredura; trava com renovação; agendamento | `adapters/inbound/evolution/normalizar.py`, `adapters/inbound/http/whatsapp.py`, `adapters/outbound/db/conversas.py`, `adapters/outbound/db/varredura.py` (novo), `infra/fila.py` |
| infra | `job_timeout` explícito, TTL da trava, cron da varredura (a cada minuto) | `infra/settings.py`, `infra/worker.py` |
| handoff | Textos dos motivos novos (vendedor e painel) | `application/handoff.py`, `frontend/src/features/inbox/resumo-handoff.ts` |
| carga | Cenário de primeiras mensagens simultâneas do mesmo contato e checagem de "toda mensagem respondida" | `infra/k6/*`, `backend/scripts/checar_contagem.py` |

## Contratos
```python
# domain/resiliencia.py
class AposFalha(StrEnum):
    NOVA_TENTATIVA = "nova_tentativa"
    VENDEDOR = "vendedor"

MAX_TENTATIVAS_POR_MENSAGEM = 2          # 1ª falha → nova tentativa; 2ª → vendedor
SEM_RESPOSTA_APOS = timedelta(minutes=5)
def decidir_apos_falha(falhas_na_mensagem: int) -> AposFalha: ...

# domain/midia.py
class TipoNaoSuportado(StrEnum):
    VIDEO = "video"; LOCALIZACAO = "localizacao"; CONTATO = "contato"
    FIGURINHA = "figurinha"; REACAO = "reacao"
class AcaoMidia(StrEnum):
    TRANSFERIR = "transferir"   # IA atendendo: vendedor + frase fixa
    AVISAR = "avisar"           # vendedor atendendo: aviso sem nova transferência
    ATENDER = "atender"         # figurinha/reação como 1ª mensagem: turno normal (a IA cumprimenta)
    IGNORAR = "ignorar"
def marcador(tipo: TipoNaoSuportado) -> str: ...            # "[cliente enviou um vídeo]"
def ler_marcador(texto: str) -> TipoNaoSuportado | None: ...
def acao_para_midia(tipo: TipoNaoSuportado, *, primeira_mensagem: bool, dono_ia: bool) -> AcaoMidia: ...

# motivos de transferência do código (application/handoff.py, como falha_llm)
MOTIVO_MIDIA_NAO_SUPORTADA = "midia_nao_suportada"
MOTIVO_TURNO_FALHOU = "turno_falhou"

# frases fixas ao cliente
MSG_MIDIA_NAO_SUPORTADA = "Vou chamar alguém da equipe pra ver isso com você."
MSG_TURNO_FALHOU = "Vou pedir pro vendedor te responder, ele já te chama."

# application/agendamento.py
class TravaConversa(Protocol):
    async def adquirir(...) -> str | None: ...
    async def liberar(...) -> None: ...
    async def renovar(self, conversa_id: UUID, ttl_s: float) -> bool: ...  # novo; o token fica dentro da trava (só o dono renova)
```
- **Falhas por mensagem:** evento `turno_falhou` na tabela `eventos`, com `payload = {"mensagem_id": <última entrada do cliente>, "causa": "erro" | "tempo" | "sem_resposta"}`. A contagem é o número desses eventos para a mesma `mensagem_id`. Isso não precisa de migration e serve de auditoria. O cancelamento por deploy não grava evento, porque não é falha.
- **Rebobinar o cursor:** volta `consumido_ate` para antes da 1ª entrada não respondida, como o `retorno_ia` já faz em `_rebobinar_cursor`. Assim o turno seguinte vê a mensagem como nova.
- **Tempos:** `TURNO_TIMEOUT_S = 240` (interno), `job_timeout = 300` (arq), `fila_trava_ttl_s = 300`, renovação a cada 60 s.

## Dados e migrations
- `0022_conversa_unica_por_lead`:
  1. Para cada lead com mais de uma conversa, mantém a **mais recente** (é a que o painel e a IA usam). As linhas filhas das outras conversas (mensagens, eventos, transcrição, rastro do turno e o que mais tiver FK para `conversas`) passam para ela, e as outras são apagadas.
  2. Troca `ix_conversas_lead_id` por um índice único.
  - O `downgrade` volta o índice a não único. As conversas apagadas não voltam, e isso fica registrado na docstring.
- Sem coluna nova. A mídia não suportada é gravada como `tipo="texto"` com o marcador, como o documento já faz.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Fila falha e o WhatsApp reenvia → agenda e responde uma vez | `tests/unit/application/test_canal.py::test_duplicada_pendente_reagenda` (+ `test_duplicada_ja_atendida_nao_reagenda`) | unit |
| Sem resposta há 5 min → IA chamada; já tentou → vendedor | `tests/unit/application/test_varredura_sem_resposta.py`, `tests/integration/test_varredura_sql.py` | unit + integration |
| Estouro de tempo → nova tentativa; mensagem não dada como lida | `tests/unit/application/test_agendamento.py::test_turno_estourado_rebobina_e_reagenda`, `tests/integration/test_processar_conversa_sql.py::test_falha_no_llm_rebobina_cursor` | unit + integration |
| Dois estouros → vendedor com a frase e aviso à equipe | `test_agendamento.py::test_segunda_falha_passa_ao_vendedor` | unit |
| Turno de até 5 min com a trava | `test_agendamento.py::test_trava_renovada_durante_o_turno`, `tests/integration/test_fila_redis.py::test_renovar` | unit + integration |
| Cancelamento (deploy) → cursor volta, sem evento de falha | `test_agendamento.py::test_cancelado_rebobina_e_repropaga` | unit |
| Duas primeiras mensagens simultâneas → uma conversa | `tests/integration/test_conversas_sql.py::test_obter_ou_criar_concorrente` (`asyncio.gather`), `test_migration_conversa_unica` | integration |
| Vídeo, localização ou contato → vendedor, motivo próprio, frase e aviso | `tests/unit/domain/test_midia.py`, `tests/unit/adapters/test_evolution_normalizar.py` (fixtures novas), `tests/unit/agente/turno/test_midia_nao_suportada.py`, `tests/integration/test_evolution_webhook_api.py::test_video_transfere` | unit + integration |
| Figurinha ou reação: 1ª → IA cumprimenta; no meio → nada | `test_midia.py::test_acao_figurinha_*`, `test_whatsapp.py::test_figurinha_primeira_agenda` | unit |
| Regra única 1 → nova, 2 → vendedor | `tests/unit/domain/test_resiliencia.py` | unit |
| Cenário k6 de primeiras mensagens simultâneas + toda mensagem respondida | `infra/k6/carga-webhook.js` (cenário `primeiras_simultaneas`), `backend/tests/unit/scripts/test_checar_contagem.py` | unit (checagem) + manual (k6) |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Uma conversa por lead | 1 | — | `migrations/versions/0022_*.py`, `adapters/outbound/db/models.py`, `adapters/outbound/db/conversas.py`, `tests/integration/test_conversas_sql.py`, `tests/integration/test_migration_conversa_unica.py` | SCRUM-168 |
| T2 | Mídia não suportada vai ao vendedor | 1 | — | `domain/midia.py`, `domain/metricas.py`, `adapters/inbound/evolution/normalizar.py`, `adapters/inbound/http/whatsapp.py`, `application/whatsapp.py`, `application/handoff.py` (os 2 motivos novos), `agente/turno/midia_nao_suportada.py`, `agente/turno/__init__.py`, `frontend/src/features/inbox/resumo-handoff.ts`, fixtures `tests/fixtures/evolution/*` e testes | SCRUM-169 |
| T3 | Trava cobre o turno inteiro | 1 | — | `infra/fila.py`, `infra/settings.py`, `infra/worker.py`, `application/agendamento.py` (só a renovação), `tests/integration/test_fila_redis.py`, `tests/unit/application/test_agendamento.py`, `tests/unit/test_settings.py` | SCRUM-170 |
| T4 | Cenário de carga: primeiras mensagens simultâneas | 1 | — | `infra/k6/*`, `backend/scripts/checar_contagem.py`, `backend/tests/unit/scripts/test_checar_contagem.py` | SCRUM-171 |
| T5 | Turno que falha ou estoura: nova tentativa e depois vendedor | 2 | T2, T3 | `domain/resiliencia.py`, `application/agendamento.py`, `application/canal.py`, `agente/processar_conversa.py`, testes de agendamento, canal e processar_conversa | SCRUM-172 |
| T6 | Varredura de mensagens sem resposta | 3 | T5 | `application/varredura_sem_resposta.py`, `adapters/outbound/db/varredura.py`, `infra/worker.py` (cron), `infra/composicao.py` (se preciso), testes | SCRUM-173 |

**Arquivos compartilhados e dono por onda:** migrations: T1 (onda 1) · `infra/worker.py`: T3 (onda 1), T6 (onda 3) · `application/agendamento.py`: T3 (onda 1), T5 (onda 2) · `pyproject.toml`/`uv.lock`, `openapi.json` e cliente TS: nenhuma tarefa mexe.

## Riscos e decisões
- **A migration junta conversas que já existem** → mantém a mais recente e passa para ela todas as filhas (a lista de FKs é conferida no `information_schema` dentro do teste). Antes do deploy, contar as duplicadas na VPS com `SELECT lead_id, count(*) FROM conversas GROUP BY 1 HAVING count(*) > 1`. Se houver, avisar o dono.
- **Tempo-limite interno em vez de capturar `CancelledError`.** Motivo: um erro comum chega à nossa camada com tempo para gravar o evento e rebobinar. O cancelamento só ocorre no deploy, e aí basta rebobinar (com `asyncio.shield`) e repropagar para o arq rodar de novo.
- **Rebobinar o cursor pode reenviar algo que já saiu** (por exemplo, o turno caiu depois de enviar parte da resposta) → a varredura e a falha só rebobinam se **não houver saída** depois da última entrada do cliente. Se houver, a conversa está respondida.
- **Mídia com o vendedor atendendo:** `avisar_sem_transferir` com o motivo novo, sem agendar turno.
- **`@lid` sem número:** fora desta spec (PRD, questões em aberto).
- **A varredura respeita a loja desligada:** usa `_ia_atende` (loja liberada e IA ligada) e ignora dono vendedor.

## Fora do escopo técnico
- Reescrever o turno para gravar o cursor só depois da resposta. O rebobinamento na falha resolve com mudança menor.
- Mudar a janela de 6 s ou as 40 vagas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial |
| 2026-12-12 | Aprovada; renumerada de 030/M40 para 031/M41 (030 e M40 já eram da landing page); tarefas publicadas no Jira |
| 2026-12-12 | T3: `renovar(conversa_id, ttl_s)` em vez de `(chave, token, ttl_s)`: a porta já é indexada pela conversa e o token é interno da trava. T2: a ligação do aviso ao vendedor e da leitura do painel no webhook entrou em `infra/dependencias.py` (`get_aviso_handoff`) |
| 2026-12-12 | T5: a mensagem repetida pendente é lida na sessão da requisição (`EntradaPendenteSql`). T6: a varredura ignora mensagens com mais de 2 h (`IDADE_MAXIMA`), para não responder conversas antigas ao liberar uma loja, e só volta à mesma mensagem 5 min depois do último `turno_falhou`. Implementada |
