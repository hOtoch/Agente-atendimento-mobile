# Tech-spec 034 — Horário de atendimento da IA

- **Status:** aprovado em 2026-12-14
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M44 — Horário de atendimento da IA` (épico no Jira)
- **Branch:** `milestone/m44-horario-da-ia`

## Resumo da solução
O horário da IA vira um value object do domínio (`HorarioIa`), guardado numa tabela própria (`horario_ia`, sem linha = 24h) e editado por uma rota de config com um card em Ajustes.

A `GuardaLiberacao`, por onde já passam o turno, a vigia, a varredura e o retorno da IA, passa a devolver uma situação tipada: atende, não liberada ou fora do horário. Com isso, fora do horário tudo o que hoje usa `ia_atende` fica calado sem mudar nada nesses módulos. O simulador continua respondendo a qualquer hora. O follow-up ganha a mesma checagem em `loja_liberada`.

Quando a mensagem chega fora do horário, o turno:
- consome a mensagem como hoje;
- grava o evento `ia_fora_do_horario`;
- avisa o vendedor no WhatsApp sem transferir, uma vez por período fechado.

Um cron novo, a cada minuto, retoma as conversas com esse evento ainda sem resposta, de até 72 h. Ele faz três coisas:
- acrescenta à transcrição a instrução "peça desculpa pela demora";
- rebobina o cursor;
- agenda o turno.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `FaixaIa`, `HorarioIa` (None por dia = fechado; `HorarioIa.vinte_e_quatro_horas()`), `HorarioIaInvalido(campo, mensagem)`, `ia_no_horario(h, agora_local)`, `inicio_do_fechamento(h, agora_local)`, `RETOMADA_MAXIMA = 72h`, `SituacaoIa` | `backend/app/domain/horario_ia.py` |
| application | `RepositorioHorarioIa` (Protocol), `ConfigurarHorarioIa` (obter/atualizar); `GuardaLiberacao.situacao_ia` e `ia_atende`, que considera o horário; `ProcessarConversa._processar` (evento e aviso fora do horário); `RetomarAposHorario` (cron) | `backend/app/application/horario_ia.py`, `application/onboarding/guarda.py`, `application/agente/processar_conversa.py`, `application/retomada_horario.py` |
| adapters / infra | tabela e repositório SQL, rota `GET/PUT /lojas/{id}/config/horario-ia`, leitura das candidatas à retomada, cron no worker, varredura que ignora o pendente de retomada | `adapters/outbound/db/horario_ia.py`, `adapters/inbound/http/horario_ia.py`, `adapters/outbound/db/retomada_horario.py`, `infra/worker.py`, `infra/composicao.py` |
| frontend | card "Horário da IA" em Ajustes (24h ou grade por dia com `Switch` e campos de hora) | `frontend/src/features/configuracoes/horario-ia*.ts(x)` |
| agente / prompt | instrução de sistema da retomada ("o cliente escreveu fora do horário; comece com uma desculpa curta pela demora e responda") | `application/retomada_horario.py` |

## Contratos
```python
# domain/horario_ia.py (onda 1)
@dataclass(frozen=True, slots=True)
class FaixaIa:
    inicio: time
    fim: time            # inicio < fim; mesmo dia (não passa da meia-noite)

@dataclass(frozen=True, slots=True)
class HorarioIa:
    dias: tuple[FaixaIa | None, ...] | None
    """None = 24h. Senão 7 posições (0 = segunda, como date.weekday()); None no dia = fechado.
    Valida no __post_init__: 7 dias, ao menos um aberto, inicio < fim."""

class SituacaoIa(StrEnum):
    ATENDE = "atende"
    NAO_LIBERADA = "nao_liberada"
    FORA_DO_HORARIO = "fora_do_horario"

RETOMADA_MAXIMA = timedelta(hours=72)
EVENTO_FORA_DO_HORARIO = "ia_fora_do_horario"   # payload: {"avisou": bool}
EVENTO_RETOMOU_HORARIO = "ia_retomou_horario"

def ia_no_horario(h: HorarioIa, agora: datetime) -> bool: ...          # agora = hora local (naive)
def inicio_do_fechamento(h: HorarioIa, agora: datetime) -> datetime | None:
    """Fim da última janela antes de `agora` (o período fechado atual começou ali); None em 24h ou
    se a IA está no horário. Procura até 8 dias para trás."""

# application/horario_ia.py (onda 1)
class RepositorioHorarioIa(Protocol):
    async def obter(self, loja_id: UUID) -> HorarioIa: ...   # sem linha = 24h
    async def salvar(self, loja_id: UUID, horario: HorarioIa) -> None: ...
```
- **Endpoint** `GET/PUT /lojas/{loja_id}/config/horario-ia` (dependência `loja_autorizada_admin_altera`, como o follow-up).
  - Corpo: `{"modo": "24h" | "proprio", "dias": [{"aberto": bool, "inicio": "HH:MM" | null, "fim": "HH:MM" | null} × 7]}`.
  - `dias` é ignorado em `24h`.
  - `HorarioIaInvalido` vira 422 com `campo` (`dias[3].fim`, `dias`).
- **Eventos** (tabela `eventos`, por lead):
  - `ia_fora_do_horario`: gravado pelo turno a cada lote consumido fora do horário. `avisou` = o aviso saiu nesse lote.
  - `ia_retomou_horario`: gravado pela retomada.
  - Dados antigos não têm esses eventos: nada a migrar.
- **Fuso:** hora local da loja = UTC−3 (`_FUSO_LOJA`, como em `retorno_ia.py`).

## Dados e migrations
- Migration `0025_horario_ia`: tabela `horario_ia` com as colunas:
  - `loja_id` (PK, FK `lojas` ON DELETE CASCADE);
  - `dias` (JSONB, não nulo, 7 itens `{"inicio": "HH:MM", "fim": "HH:MM"}` ou `null`);
  - `atualizado_em`.
- "24h" = sem linha: o PUT em `24h` apaga a linha. Lojas existentes continuam 24h.
- Downgrade: `drop_table`.

## Decisões de desenho
- **Silêncio fora do horário pela `GuardaLiberacao`.**
  - `situacao_ia(loja_id, canal, contato)` devolve `SituacaoIa`, e `ia_atende` passa a ser `situacao_ia(...) is ATENDE`.
  - No simulador (webchat com sessão de simulador) o horário é ignorado.
  - Com isso, vigia, varredura e retorno da IA ficam calados fora do horário sem código novo.
  - O follow-up usa `loja_liberada`, que passa a exigir também o horário.
  - Os comandos do cliente (`/reset`, `/ia`) mantêm a regra atual: ganham `ia_liberada`, que é o `ia_atende` antigo.
- **Turno fora do horário** (`_processar`):
  1. Consome as entradas, como hoje.
  2. Grava `ia_fora_do_horario`.
  3. Avisa o vendedor se ainda não houve evento com `avisou=true` desde `inicio_do_fechamento(...)`.
  - O aviso usa o caminho que já existe para avisar sem transferir: `NotificarVendedorNoHandoff` com `conversa_com_ia`, com o vendedor do lead ou o próximo da distribuição.
  - O motivo é legível ("Cliente escreveu com a IA fora do horário").
  - **Sem chamada de LLM** no aviso: só o resumo estruturado.
  - Falha no aviso não é fatal.
- **Retomada** (`RetomarAposHorario.executar`, cron a cada minuto, no máximo 20 conversas por rodada, a mais antiga primeiro). Candidata é a conversa que atende a todas estas condições:
  - dono IA;
  - última mensagem do cliente sem saída depois;
  - um `ia_fora_do_horario` posterior à última saída, sem `ia_retomou_horario` depois dele;
  - primeira mensagem sem resposta com no máximo `RETOMADA_MAXIMA`.

  Para cada candidata com `situacao_ia` = ATENDE, sob a trava da conversa:
  1. Acrescenta a instrução de sistema da retomada à transcrição.
  2. Rebobina o cursor até a primeira mensagem sem resposta (`DadosDoTurno.sem_resposta` + `rebobinar`, como `RetornarIA._rebobinar_cursor`).
  3. Grava `ia_retomou_horario`.
  4. Agenda o turno.

  A retomada não usa `RecuperarTurno.apos_falha`, que contaria falha.
- **Varredura de mensagens sem resposta:** ignora a conversa com `ia_fora_do_horario` pendente de retomada. Assim a mensagem calada pelo horário não vira `turno_falhou` na abertura.
- **Por que a candidata depende do evento e não do horário configurado:** se a loja mudar a janela no meio do período fechado, o que foi calado continua sendo retomado. A configuração atual só decide se a IA atende agora.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Validação de 24h ou grade (fim ≤ início, sem dia aberto, 7 dias) | `tests/unit/domain/test_horario_ia.py` | unit |
| Virada de dia, domingo fechado, 23h59, 0h, `inicio_do_fechamento` | `tests/unit/domain/test_horario_ia.py` (relógio falso) | unit |
| GET/PUT da config, 422 por campo, 24h apaga a linha | `tests/integration/test_horario_ia_api.py` | integration |
| Fora do horário: sem resposta, evento gravado, aviso uma vez por período | `tests/unit/application/agente/test_processar_conversa_horario.py` | unit |
| Simulador responde fora do horário; comandos seguem a regra antiga | `tests/unit/application/onboarding/test_guarda_horario.py` | unit |
| Follow-up não sai fora do horário | `tests/unit/application/test_followup_horario.py` | unit |
| Retorno da IA e varredura calados fora do horário | `tests/unit/application/test_retorno_ia.py` e `test_varredura_sem_resposta.py` (casos novos) | unit |
| Retomada: até 72 h, desculpa na instrução, respondida pela equipe fica de fora, uma vez só | `tests/unit/application/test_retomada_horario.py`, `tests/integration/test_retomada_horario_sql.py` | unit + integration |
| Tela: 24h ou grade, validação e erro do backend no campo | `frontend/src/features/configuracoes/horario-ia.test.tsx` | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio, tabela e API do horário da IA | 1 | — | `domain/horario_ia.py`, `application/horario_ia.py`, migration `0025_horario_ia`, `adapters/outbound/db/models.py`, `adapters/outbound/db/horario_ia.py`, `adapters/inbound/http/horario_ia.py` (+schemas), `main.py`, `infra/dependencias.py`, `openapi.json`, cliente TS gerado, testes | SCRUM-202 |
| T2 | IA calada fora do horário, com aviso ao vendedor | 2 | T1 | `application/onboarding/guarda.py`, `domain/onboarding.py` (se precisar), `application/agente/processar_conversa.py`, `application/notificar_vendedor.py`/`handoff.py` (motivo e aviso sem LLM), `application/followup.py`, `infra/composicao.py`, `infra/ganchos/comandos.py`, testes | SCRUM-203 |
| T3 | Card "Horário da IA" em Ajustes | 2 | T1 | `frontend/src/features/configuracoes/horario-ia*.ts(x)`, `configuracoes.tsx`, testes | SCRUM-204 |
| T4 | Retomada na abertura do horário | 3 | T2 | `application/retomada_horario.py`, `adapters/outbound/db/retomada_horario.py`, `application/varredura_sem_resposta.py` + SQL da varredura, `infra/worker.py`, `infra/composicao.py`, testes | SCRUM-205 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: T1 · `openapi.json` + cliente TS: T1 · `infra/composicao.py`: T2 na onda 2, T4 na onda 3.

## Riscos e decisões
- Muitas conversas na abertura (segunda às 9h) → lote de 20 por minuto, a mais antiga primeiro. A fila do agente já limita a concorrência.
- Retomada e varredura disputam a mesma mensagem → a varredura ignora a mensagem com retomada pendente, e as duas rodam sob a trava da conversa.
- Aviso duplicado em corrida (duas mensagens ao mesmo tempo) → o turno roda sob a trava da conversa. O "já avisou" é lido dentro dela.
- O retorno da IA para conversas do vendedor volta a valer na abertura pelas regras dele (até 12 h). A retomada desta spec é só para conversas da IA.
- A vigia ("espera um instante") também fica calada fora do horário, pela guarda: o turno calado não manda nada ao cliente.

## Fora do escopo técnico
- Feriados, várias faixas por dia, janela que passa da meia-noite.
- Fuso por loja (todas em UTC−3, como o resto).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial |
| 2026-12-14 | Execução: o GET em 24h devolve uma grade padrão (seg–sex 9h–18h) para a tela editar; o fim da faixa é exclusivo; o componente do card ficou em `horario-ia-cartao.tsx` (o `.ts` homônimo sombreava o import) e o texto de ajuda foi para o "?" do card (regra do painel contra texto longo); os comandos do cliente usam `ia_liberada` em `application/entrada/comandos.py`; o aviso sem LLM é `avisar_sem_transferir(..., observacoes_llm=False)` com a porta `LeituraAvisoForaDoHorario`; a SQL da varredura está em `adapters/outbound/db/varredura.py`; `followup.py`, `notificar_vendedor.py` e `infra/ganchos/comandos.py` não precisaram mudar (o follow-up já usava `loja_liberada`). Spec implementada (M44) |
