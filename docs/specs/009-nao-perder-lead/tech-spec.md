# Tech-spec 009 — Não perder lead: plano B no transbordo, menos transbordo e nenhum termo técnico

- **Status:** aprovado em 2026-12-04 · implementado em 2026-12-04 (M21)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M21 — Não perder lead`
- **Branch:** `milestone/m21-nao-perder-lead`

## Resumo da solução
- **Retorno da IA.** Um cron do worker roda a cada minuto e procura conversas com o vendedor em que o cliente espera além do prazo da loja e nenhum vendedor falou desde a última transferência. Para cada uma, roda `RetornarIA`, sob a trava da conversa, que:
  1. devolve a conversa à IA pelo `CasosHandoff.devolver` em modo automático;
  2. grava a frase de retorno, montada pelo domínio a partir dos horários da loja;
  3. avisa o vendedor;
  4. agenda a conversa, para a IA responder o que ficou pendente.
  Um gancho de saída garante que essa frase vai na resposta.
- **Transbordo.** `chamar_vendedor` passa a aceitar só motivos fechados, cada um conferido pelo código. Brinde deixa de transferir. O acordo fechado avisa o vendedor sem transferir a conversa: o lead recebe um vendedor, mas o dono continua sendo a IA.
- **Termo técnico.** A limpeza de saída (`texto_resposta`) passa a barrar frases de falha e de sistema e põe uma frase nossa no lugar. Os erros das ferramentas dizem à IA o que falar ao cliente.
- **Configurações.** O prazo (`retorno_ia_minutos`, de 2 a 60 ou `null` para desligado, padrão 5) fica na `config_followup`, com campo na tela de follow-up.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | decisão do retorno e frase de retorno; motivos de transferência e evidência de pós-venda; brinde sem passagem; prazo na config do follow-up | `domain/retorno_ia.py` (novo), `domain/transferencia.py` (novo), `domain/desconto.py`, `domain/followup.py` |
| application | `RetornarIA` e porta `LeituraRetorno`; `devolver(automatico=...)`; `avisar_sem_transferir`; estado com campos novos; gancho de saída `retorno`; `chamar_vendedor` e `liberar_desconto` novos; `pedido_atendente` depois do retorno; `_passar_ao_vendedor` com acordo e novo aviso | `application/retorno_ia.py` (novo), `application/handoff.py`, `application/notificar_vendedor.py`, `application/distribuir_lead.py`, `application/agente/estado.py`, `application/agente/turno/{retorno,pedido_atendente,__init__}.py`, `application/agente/ferramentas/{fechamento,negociacao,__init__}.py`, `application/agente/processar_conversa.py`, `application/agente/texto_resposta.py` |
| adapters / infra | leitura SQL dos candidatos; atribuir vendedor sem mudar o dono; migration 0014; schema e rota do follow-up; cron e composição | `adapters/outbound/db/retorno_ia.py` (novo), `adapters/outbound/db/` (atribuições, config do follow-up, models), `migrations/versions/0014_retorno_ia.py`, `adapters/inbound/http/{followup,schemas_followup}.py`, `infra/worker.py`, `infra/ganchos/retorno_ia.py` (novo) |
| frontend | campo do prazo, com "A IA nunca volta sozinha", na configuração do follow-up | `frontend/src/features/configuracoes/followup{,-config}.ts(x)` |
| agente / prompt | "Quando chamar o vendedor" reescrito; brinde, acessório, palavrão e pós-venda; acordo fechado sem transferência; evals | `templates/sistema_base.md`, `backend/evals/` |

## Contratos

```python
# domain/retorno_ia.py
PRAZO_PADRAO_MIN = 5; PRAZO_MIN = 2; PRAZO_MAX = 60

@dataclass(frozen=True, slots=True)
class SituacaoEspera:
    dono_vendedor: bool
    vendedor_falou_desde_transferencia: bool   # mensagem de autor vendedor desde a ultima devolucao a IA
    primeira_espera_em: datetime | None         # 1a mensagem do cliente sem saida depois dela (desde a transferencia)
    prazo_min: int | None                       # None = "a IA nunca volta sozinha"

def deve_retornar(s: SituacaoEspera, agora: datetime) -> bool: ...
def frase_retorno(horarios: HorarioFuncionamento, agora: datetime) -> str:
    """Dentro do horario: "O vendedor esta ocupado agora; enquanto isso eu sigo com voce."
    Fora: "O vendedor te responde quando a loja abrir, amanha as 9h; enquanto isso eu sigo com voce."
    (hoje/amanha/dia da semana pelo proximo dia aberto; sem horario cadastrado: "assim que puder")."""

# domain/transferencia.py
class MotivoTransferencia(StrEnum):
    PEDIDO_DO_CLIENTE = "pedido_do_cliente"; POS_VENDA = "pos_venda"
    AVALIACAO_NA_LOJA = "avaliacao_na_loja"; ACORDO_FECHADO = "acordo_fechado"
def fala_de_pos_venda(texto: str) -> bool: ...   # compra ja feita/defeito/reclamacao ("comprei ai", "parou de", "procon")
def motivo_valido(texto: str) -> MotivoTransferencia | None: ...

# domain/desconto.py: brinde vira AnotarBrinde(liberado) (nao PassarAoVendedor)
# domain/followup.py: ConfigFollowup.retorno_ia_minutos: int | None = 5 (validado 2..60)

# application/agente/estado.py (EstadoAtendimento, JSON versionado, campos com padrao -> estado antigo le igual)
ia_retornou: bool = False            # True so na devolucao automatica; devolucao manual grava False
frase_retorno: str | None = None     # consumida pelo gancho `retorno` na 1a resposta
reavisar_vendedor: bool = False      # cliente pediu pessoa depois do retorno
acordo_avisado: bool = False         # vendedor avisado do acordo (uma vez)
brindes_pedidos: tuple[str, ...] = ()  # vai ao resumo
# fatos_do_lead: handoff_realizado = handoff_solicitado or acordo is not None

# application/handoff.py
async def devolver(self, loja_id, lead_id, *, automatico: bool = False,
                   frase_retorno: str | None = None) -> LeadRegistro: ...
async def avisar_sem_transferir(self, loja_id, lead_id, motivo: str) -> ResumoHandoff:
    """Resumo + ganchos (distribui e atribui vendedor_id, avisa no WhatsApp, ERP) SEM mudar o dono."""
# ResumoHandoff ganha `conversa_com_ia: bool = False`; NotificarVendedorNoHandoff, com ele True,
# so atribui (AtribuicoesLead.atribuir_sem_dono) e nao define dono vendedor.
# Motivos legiveis novos: "ia_retornou", "cliente_pediu_de_novo".

# application/retorno_ia.py
class LeituraRetorno(Protocol):
    async def candidatas(self, agora: datetime) -> list[tuple[UUID, UUID]]: ...  # (loja_id, conversa_id)
    async def situacao(self, conversa_id: UUID) -> SituacaoEspera | None: ...
class RetornarIA:  # __call__(conversa_id) -> bool (False = trava ocupada)
```
- **Estado e eventos:**
  - evento novo `ia_retornou`, com payload `{minutos_espera, dentro_do_horario}`;
  - a devolução automática grava `dono_mudou` com `origem: "retorno_automatico"`;
  - rótulo `ia_retornou` no rastro.
- **Endpoint:** `GET/PUT /lojas/{id}/config/followup` ganha `retorno_ia_minutos: int | null` (422 por campo fora de 2 a 60). `openapi.json` e o cliente TS são regerados.

## Dados e migrations
- Migration `0014_retorno_ia`: coluna `config_followup.retorno_ia_minutos INTEGER NULL DEFAULT 5`, com CHECK `retorno_ia_minutos IS NULL OR (retorno_ia_minutos BETWEEN 2 AND 60)`.
  - Loja sem linha em `config_followup` usa o padrão do domínio (5).
  - O downgrade remove a coluna.
- A leitura dos candidatos usa as tabelas que já existem (`leads.dono`, `mensagens.autor/direcao/enviada/criada_em`, `eventos` `dono_mudou`). Índice novo só se o `EXPLAIN` no teste de integração mostrar varredura cara.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Volta após o prazo, responde e avisa o vendedor | `tests/unit/domain/test_retorno_ia.py::test_volta_apos_prazo`, `tests/unit/application/test_retorno_ia.py::test_devolve_agenda_e_avisa`, `tests/integration/test_retorno_ia_sql.py::test_candidata_apos_prazo` | unit + integration |
| Fora do horário diz quando a loja abre | `test_retorno_ia.py::test_frase_fora_do_horario_amanha_9h`, `::test_frase_sem_horario`; `tests/unit/agente/turno/test_retorno.py::test_frase_na_resposta` | unit |
| Vendedor que falou: não volta | `test_retorno_ia.py::test_vendedor_falou_nao_volta`; integração com mensagem `enviada=false` não contando | unit + integration |
| "Assumir" sem mensagem: volta | `test_retorno_ia_sql.py::test_assumiu_sem_falar_e_candidata` | integration |
| "Nunca volta": só o aviso de hoje | `test_retorno_ia.py::test_prazo_none_nunca`; o teste do vigia segue verde | unit |
| Pede pessoa de novo depois do retorno: não transfere e avisa | `tests/unit/agente/turno/test_pedido_atendente.py::test_depois_do_retorno_reavisa`, `tests/unit/agente/test_processar_conversa.py::test_reaviso_sem_transferir` | unit |
| Acordo fechado: a IA responde, o vendedor é avisado e o lead fica em "Com o vendedor" | `tests/unit/agente/test_processar_conversa.py::test_acordo_avisa_sem_transferir`, `tests/unit/test_handoff.py::test_avisar_sem_transferir_mantem_dono`, `tests/unit/agente/test_estado.py::test_acordo_e_handoff_realizado` | unit |
| Brinde, acessório, outra marca, garantia, entrega e palavrão não transferem | `tests/unit/domain/test_desconto.py::test_brinde_anota`, `tests/unit/agente/ferramentas/test_chamar_vendedor.py::test_motivo_livre_recusado`; roteiro fake com os casos novos | unit + eval fake |
| Motivo fora da lista é recusado | `test_chamar_vendedor.py::test_motivo_livre_recusado`, `::test_pedido_sem_evidencia_recusado` | unit |
| Pós-venda transfere | `tests/unit/domain/test_transferencia.py::test_pos_venda` (parametrizado), `test_chamar_vendedor.py::test_pos_venda_com_evidencia` | unit |
| Termo técnico barrado; "sistema iOS" passa | `tests/unit/agente/test_texto_resposta.py::test_falha_tecnica_vira_frase_nossa` (parametrizado com os exemplos do relatório), `::test_sistema_ios_passa` | unit |
| Prazo em Configurações (2 a 60 ou "nunca"), com erro por campo | `tests/unit/domain/test_followup.py::test_prazo_retorno`, `tests/integration/test_config_followup.py::test_retorno_ia_minutos`, `frontend/.../followup-config.test.tsx` | unit + integration + componente |
| Roteiro e eval fake verdes com os casos novos | `evals/roteiro_power` (casos `brinde`, `acessorio`, `palavrao_preco`, `pos_venda`, `acordo_pergunta`), `evals.rodar --modo fake` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio e estado: decisão e frase de retorno, motivos de transferência, pós-venda, brinde anotado, campos novos do estado | 1 | — | `domain/retorno_ia.py`, `domain/transferencia.py`, `domain/desconto.py`, `application/agente/estado.py` + testes | #218 |
| T2 | Prazo do retorno em Configurações: domínio, migration 0014, API, cliente TS e tela | 1 | — | `domain/followup.py`, `migrations/versions/0014_*`, `adapters/outbound/db/models.py` (só `ConfigFollowupRow`), repositório SQL da config do follow-up, `adapters/inbound/http/{followup,schemas_followup}.py`, `openapi.json`, cliente TS, `frontend/src/features/configuracoes/followup*` + testes | #219 |
| T3 | Nenhum termo técnico ao cliente: limpeza da saída e erros das ferramentas | 1 | — | `application/agente/texto_resposta.py`, `application/agente/ferramentas/__init__.py` + testes | #220 |
| T4 | Avisar o vendedor sem transferir a conversa | 1 | — | `application/handoff.py`, `application/notificar_vendedor.py`, `application/distribuir_lead.py`, atribuições SQL (`atribuir_sem_dono`) + testes | #221 |
| T5 | Retorno automático da IA: leitura SQL, `RetornarIA`, devolução automática, cron e gancho `retorno` | 2 | T1, T2, T4 | `application/retorno_ia.py`, `application/handoff.py` (só `devolver`), `adapters/outbound/db/retorno_ia.py`, `infra/ganchos/retorno_ia.py`, `infra/worker.py`, `application/agente/turno/{retorno,__init__}.py` + testes | #222 |
| T6 | Transbordo só com motivo: `chamar_vendedor` fechado, brinde sem passagem, acordo sem transferência, pedido de pessoa depois do retorno | 2 | T1, T4 | `application/agente/ferramentas/{fechamento,negociacao}.py`, `application/agente/turno/pedido_atendente.py`, `application/agente/processar_conversa.py` + testes | #223 |
| T7 | Prompt e evals: "Quando chamar o vendedor", acordo sem transferência e casos novos no roteiro | 3 | T5, T6 | `application/agente/templates/sistema_base.md`, `backend/evals/` (checagens do acordo, casos novos do roteiro e do eval fake) + testes do prompt | #224 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém;
- migrations: T2;
- `openapi.json` + cliente TS: T2;
- `application/handoff.py`: T4 na onda 1, T5 na onda 2 (só `devolver`);
- `adapters/outbound/db/models.py`: T2.

## Riscos e decisões
- **O cron a cada minuto atrasa o retorno em até 1 min** (5 min viram até 6) → risco aceito: ele relê o prazo a cada conferência, como o PRD pede, e evita reagendar jobs. A consulta filtra por `dono = 'vendedor'` antes de qualquer outra coisa.
- **A devolução automática corre junto com um vendedor que assume no mesmo segundo** → `RetornarIA` relê a situação sob a trava da conversa, e `devolver` exige `dono = vendedor`. Se o vendedor já falou, não faz nada.
- **Laço com a LLM fora** (a IA volta, falha, transfere de novo) → o novo prazo conta da próxima mensagem do cliente depois da nova transferência, então no máximo um retorno por prazo.
- **Lead com `vendedor_id` e dono IA** (acordo e retorno) é um estado novo:
  - a distribuição já conta o `vendedor_id`;
  - o kanban usa `fatos_do_lead`;
  - o painel mostra o dono como `ia` e o vendedor no card. Conferir `DonoBadge` e o filtro por vendedor no teste de componente que já existe (sem mudar a tela).
- **`fala_de_pos_venda` por regras** deixa passar pós-venda escrito de outro jeito → a IA responde, e o cliente pode pedir uma pessoa, o que sempre transfere. A lista de padrões fica em dados editáveis.
- **O filtro de termo técnico pode cortar frase legítima** → só barra a combinação de erro, falha ou problema com consulta, sistema ou técnico. "Sistema iOS" e "sem erro" ficam fixados em teste.
- **Decisão:** `negociacao` continua só via `liberar_desconto`, fora da lista de `chamar_vendedor`. Motivo: o teto em degraus é do domínio.
- **Decisão:** `chamar_vendedor('acordo_fechado')` vira um "ok, vendedor avisado" sem transferência. O aviso sai pelo `_passar_ao_vendedor`, com `acordo_avisado`, uma vez. Motivo: compatibilidade com o fluxo atual do prompt e do eval.

## Fora do escopo técnico
- Horário por vendedor e fuso por loja (continua UTC-3).
- Nova tentativa do aviso ao vendedor quando a Evolution está fora (dívida que já existe).
- Instagram.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-04 | Rascunho inicial |
| 2026-12-04 | Decisões da implementação (ver abaixo) |
| 2026-12-05 | Correções da revisão 1 do PR #225 (fala pelo celular e janela da espera) |
| 2026-12-05 | Correção da revisão 2 do PR #225 (mensagem nova abre espera nova) |

## Decisões da implementação
- **#218:** `deve_retornar` e `frase_retorno` trabalham na hora local da loja, sem fuso, como `retirada.py`. A aplicação converte para UTC-3 antes de chamar.
- **#219:** o campo do prazo fica no mesmo formulário do follow-up e usa o mesmo "Salvar".
- **#220:**
  - criou-se uma regex própria (`_FALHA_TECNICA`, `tem_falha_tecnica`), com tratamento de negação ("sem erro"), em vez de ampliar `_VAZAMENTO_TECNICO`;
  - essa etapa roda antes da de termo proibido, e "erro no sistema" passa a virar `FRASE_FALHA`;
  - todo resultado de ferramenta com erro ganha `mensagem_ao_cliente` e `instrucao` via `setdefault`.
- **#221:** `atribuir_sem_dono` é igual ao `atribuir` que já existia (que só grava o `vendedor_id`). `DistribuirLead` passa a usar o novo, e `atribuir` fica como alias. O aviso sem transferência não publica `DonoMudou`, então o card mostra o vendedor só depois de recarregar.
- **#222:**
  - **Envio da mensagem do vendedor:** `mensagens` não guarda se ela foi enviada, então toda fala do vendedor conta como resposta. O caso de borda "mensagem do vendedor que falhou no envio não conta" fica fora.
  - **Marco da transferência:** é o primeiro `dono_mudou` para vendedor depois do último para `ia`. Assim o "Assumir" de uma conversa que já esperava o vendedor não zera a espera.
  - **Saídas da IA:** não zeram a espera (aviso do vigia e follow-up).
  - **Fala do vendedor (revisão 1):** conta desde o último `dono_mudou` para `ia`, e não desde `transferido_em`. Pelo celular da loja a mensagem do vendedor é gravada antes do `dono_mudou` da pausa e precisa contar; senão a IA toma a conversa dele.
  - **Janela da espera (revisões 1 e 2):** a espera conta da 1ª mensagem do cliente depois da transferência **e** dentro da janela `agora` − prazo − `JANELA_MARGEM_MIN` (60 min), no SQL (`candidatas` e `situacao(conversa, agora)`, que passou a receber `agora`) e no domínio (`deve_retornar` recusa espera além de prazo + margem). Sem o teto, o 1º minuto depois do deploy devolveria à IA todo o histórico com o vendedor, de qualquer data. Com o teto preso à 1ª mensagem (rodada 1), a conversa ficava fora para sempre; agora mensagem nova do cliente abre uma espera nova, e as antigas não são respondidas.
  - **Cursor da transcrição:** `RetornarIA` volta o cursor para antes da primeira mensagem sem resposta, para a IA responder o que ficou pendente.
  - **Estado devolvido pelos ganchos de saída:** `SaidaProcessada` ganha `estado`, aplicado por `_processar_saida`. Se a resposta é descartada por mensagem nova, a frase de retorno volta para a próxima rodada.
  - **Resumo:** `brindes_pedidos` entra no resumo do handoff, mas ainda não aparece no WhatsApp do vendedor nem no painel.
  - **Custo:** cada retorno chama a LLM uma vez, para as observações do resumo.
- **#223:**
  - **Sem a fala do cliente** (testes antigos e ferramenta fora de conversa): `pedido_do_cliente` e `pos_venda` valem sem conferir a fala.
  - **Acordo recém-fechado:** a resposta não é descartada por mensagem nova do cliente.
  - **Transbordo comum com acordo já fechado:** marca `acordo_avisado`.
  - **Resumo para o vendedor:** os motivos `pedido_do_cliente`, `pos_venda` e `avaliacao_na_loja` chegam em texto legível (correção do orquestrador).
- **#224:**
  - **Roteiro da Power:** passa de 14 para 18 casos (`brinde` já existia).
  - **Custo do roteiro real:** a estimativa com `gpt-5.4-mini` foi de US$ 0,395 para US$ 0,483, abaixo do teto de US$ 0,50. Com `gpt-4.1-mini`, US$ 0,307.
  - **Teto de tamanho do prompt:** ganha um acréscimo fixo documentado (`EXTRA_M21_*`).
  - **Lembrete por turno em `prompt.py`:** perde "sair do escopo".
  - **`MOTIVO_POR_CASO`:** ganha os 4 casos novos.
  - **Fim da conversa simulada:** acaba no acordo, salvo com `segue_apos_acordo`.
- **Orquestrador, na integração:**
  - **Rótulo do rastro:** o `ia_retornou` não foi criado, porque o evento é gravado pelo cron, fora das rodadas que o rastro mostra.
  - **Índice:** a migration 0014 não cria índice. Rever se a consulta do cron pesar.
  - **Dica do prazo na tela:** corrigida para "contados da primeira mensagem do cliente que ficou sem resposta do vendedor".

