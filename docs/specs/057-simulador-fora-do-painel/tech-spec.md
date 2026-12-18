# Tech-spec 057 — Conversas do simulador fora do painel

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-437), 1 onda com 2 subtarefas paralelas
- **Branch:** `task/057-simulador-fora-do-painel`

## Resumo da solução
Uma regra única na aplicação, `e_conversa_de_teste(canal)` (webchat = simulador), decide o que é conversa de teste. Ela é aplicada
em quatro pontos de leitura, sem tocar no banco: (1) `CasosPainel._visiveis`, que alimenta Kanban, `GET /leads` e as pendências da
tela Hoje; (2) o filtro do SSE do painel, que passa a valer para todos os papéis e não entrega o conteúdo das conversas de teste
(sem isso cada mensagem do simulador faria os painéis abertos recarregarem a lista inteira); (3) o gancho do handoff
`NotificarVendedorNoHandoff`, que sai antes de distribuir; (4) as consultas SQL da tela Desempenho. `obter_lead`/`detalhe` **não**
filtram: a barra de depuração e o link direto continuam funcionando. Como é filtro de leitura, as conversas antigas de produção somem
no deploy, sem migration nem comando.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | nada (o `Canal` vive em `application/canal.py`) | — |
| application | `e_conversa_de_teste(canal: Canal) -> bool`; filtro em `CasosPainel._visiveis`; `decidir_entrega` ganha `de_teste`; o filtro do SSE vale para todos os papéis; `NotificarVendedorNoHandoff` sai cedo | `backend/app/application/simulador/conversa_de_teste.py` (novo), `backend/app/application/painel/{casos_de_uso,filtro_eventos}.py`, `backend/app/application/notificar_vendedor.py` |
| adapters / infra | a consulta do lead do SSE devolve o canal; a rota do SSE aplica o filtro para todo papel; as consultas de métricas excluem o canal de teste | `backend/app/adapters/outbound/db/painel.py`, `backend/app/adapters/inbound/http/painel.py`, `backend/app/adapters/outbound/db/metricas.py` |
| frontend | nada: as listas vêm do backend já filtradas, e o SSE deixa de mandar o evento | — |
| agente / prompt | nada | — |

## Contratos
```python
# backend/app/application/simulador/conversa_de_teste.py
CANAIS_DE_TESTE: frozenset[Canal] = frozenset({Canal.WEBCHAT})

def e_conversa_de_teste(canal: Canal) -> bool:
    """Conversa do Simulador do painel (desde o M17 todo webchat e o Simulador)."""

# backend/app/application/painel/filtro_eventos.py
LeadDoEvento = tuple[str, UUID | None, Canal]   # (dono, vendedor_id, canal)

def decidir_entrega(evento: str, *, visivel: bool | None) -> bool: ...  # inalterada
# o filtro calcula `visivel`:
#   conversa de teste -> False (qualquer papel)
#   vendedor          -> pode_ver_lead(...)
#   gerente/admin     -> True
class FiltroEventosPainel:  # renomeia FiltroEventosVendedor
    def __init__(self, *, papel: Papel | None, vendedor_id: UUID | None, consulta: ConsultaLead, ...) -> None: ...
```
- `RepositorioPainelSql.dono_do_lead` passa a devolver `(dono, vendedor_id, canal)` (só a rota do SSE usa).
- `DonoMudou` e `LeadRemovido` continuam passando sempre (não levam conteúdo); o painel recarrega a lista, que já vem sem a conversa de teste.
- Endpoints: nenhum novo; `GET /lojas/{id}/kanban`, `GET /lojas/{id}/leads` e `GET /lojas/{id}/pendencias` deixam de devolver leads de canal `webchat`. `GET /lojas/{id}/leads/{lead_id}` não muda. `openapi.json` não muda.
- Métricas: na T2 o SQL usa a constante `CANAL_SIMULADOR` já existente em `backend/app/adapters/outbound/db/simulador.py` (`"webchat"`), só para leitura. Os filtros:
  - `leads`: `AND canal <> :canal_teste`;
  - `mensagens`: `AND conversa_id NOT IN (SELECT id FROM conversas WHERE loja_id = :loja AND canal = :canal_teste)` (no `_SQL_RESPOSTAS_IA`, `AND c.canal <> :canal_teste` no join que já existe);
  - `eventos`: `AND (lead_id IS NULL OR lead_id NOT IN (SELECT id FROM leads WHERE loja_id = :loja AND canal = :canal_teste))` (evento sem lead, de lead apagado, continua contando, como hoje).

## Dados e migrations
Nenhuma. Os dados de produção não são tocados; o filtro de leitura cobre as conversas antigas.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Kanban só com leads do WhatsApp | `tests/unit/application/painel/test_casos_painel.py::test_kanban_ignora_conversa_do_simulador` e `tests/integration/test_painel_api.py::test_kanban_e_leads_sem_simulador` | unit + integration |
| Lista de Conversas só com WhatsApp | `tests/unit/application/painel/test_casos_painel.py::test_lista_ignora_conversa_do_simulador` + o mesmo teste de API | unit + integration |
| Hoje não conta o simulador | `tests/unit/application/painel/test_pendencias.py::test_pendencias_ignoram_conversa_do_simulador` | unit |
| Desempenho sem o simulador | `tests/integration/test_metricas_sql.py::test_metricas_ignoram_simulador` (leads, funil, mensagens, mapa, uso de tokens, acordos, handoffs, respostas da IA) | integration |
| Handoff do simulador sem vendedor e sem WhatsApp | `tests/unit/application/test_notificar_vendedor.py::test_handoff_do_simulador_nao_distribui_nem_avisa` | unit |
| Barra de depuração continua | `tests/integration/test_depuracao_simulador_api.py` (existente, segue verde) + `test_casos_painel.py::test_detalhe_do_simulador_continua` | integration + unit |
| Antigas somem sem comando | coberto pelos testes acima (o filtro é de leitura, sem marcação nova); `tests/unit/test_filtro_sse.py::test_evento_do_simulador_nao_chega_ao_gerente` cobre o tempo real | unit |
| Regra única | `tests/unit/application/test_conversa_de_teste.py` (webchat sim; whatsapp e instagram não) | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Regra da conversa de teste + Kanban, lista, Hoje, SSE e handoff | 1 | — | `backend/app/application/simulador/conversa_de_teste.py` (novo), `backend/app/application/painel/{casos_de_uso,filtro_eventos}.py`, `backend/app/application/notificar_vendedor.py`, `backend/app/adapters/outbound/db/painel.py`, `backend/app/adapters/inbound/http/painel.py`, `backend/tests/unit/application/test_conversa_de_teste.py` (novo), `backend/tests/unit/application/painel/{test_casos_painel,test_pendencias}.py`, `backend/tests/unit/test_filtro_sse.py`, `backend/tests/unit/application/test_notificar_vendedor.py`, `backend/tests/integration/test_painel_api.py` | EQ-438 |
| T2 | Desempenho sem o simulador | 1 | — | `backend/app/adapters/outbound/db/metricas.py`, `backend/tests/integration/test_metricas_sql.py` | EQ-439 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém (não mudam).

## Riscos e decisões
- **Filtro do SSE para gerente e admin** passa a consultar o lead em cada evento de conteúdo (hoje só o vendedor consulta) → o cache de 30 s por `lead_id` que já existe absorve; o canal de um lead nunca muda, então o cache não erra.
- **Webchat = simulador** — motivo: o chat público saiu no M17; os leads antigos dele também somem, o que é desejado. Canal novo de teste no futuro entra em `CANAIS_DE_TESTE`.
- **Leads `demo:`** (dados do `popular_metricas_demo.py`) continuam no Desempenho quando são de WhatsApp. O script gera ~20% deles em `webchat`; esses saem do Desempenho e do Kanban como qualquer conversa de teste (visto no doc-sync; só afeta dados de demonstração).
- **`detalhe`/`obter_lead` sem filtro** — motivo: a barra de depuração e o "Apontar erro" do simulador dependem deles; ninguém chega a eles sem o id.
- **Métricas com subconsulta** por loja: o volume de leads de teste é pequeno e há índice por `loja_id`; aceitável. Se pesar, troca por `JOIN`.
- **Handoff do simulador**: o handoff em si (a IA para, o dono vira vendedor) continua; só a distribuição e o aviso no WhatsApp saem. A exportação ao ERP não muda (questão do PRD).

## Fora do escopo técnico
- Apagar ou marcar leads antigos no banco.
- Frontend (nenhuma mudança).
- Follow-up, retorno automático, varredura e exportação ao ERP no simulador.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Implementada (EQ-438, EQ-439); nota dos leads `demo:` em `webchat` |
