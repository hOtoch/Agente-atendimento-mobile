# Tech-spec 053 — Ganho fora do horário no Desempenho e horário da loja em grade

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-401)
- **Branch:** `task/053-ganho-fora-do-horario`

## Resumo da solução
1. **Horário da loja em formato canônico.** `perfil_loja.horarios` continua JSONB `dia -> texto`, mas passa a ser gravado só no formato que `HorarioFuncionamento.de_mapa` (`domain/retirada.py`) já lê: `{"seg": "09:00-18:00", ...}`, dias fechados omitidos. Coluna nova `perfil_loja.horario_observacao`. Rota nova `GET/PUT /lojas/{id}/config/horario-loja` (grade de 7 dias + observação). O `PUT /config/perfil` deixa de gravar `horarios`. Retirada, "loja aberta agora", retorno da IA e seed já entendem o canônico: nada muda neles.
2. **Conversão do texto antigo** por função pura de domínio (`converter_texto_livre`), chamada por uma migration de dados: converte o que entende, deixa intacto o resto. A rota de leitura devolve `texto_antigo` quando o salvo não é canônico.
3. **Métricas fora do horário** calculadas no domínio a partir das respostas da IA do período (uma consulta nova no `LeitorMetricasSql`) e da grade atual da loja; o `MetricasAgente` devolve o bloco `fora_do_horario` (ou `null` sem grade), com comparação ao período anterior.
4. **Frontend**: componente `GradeSemanal` no design system (extraído do Horário da IA), bloco "Horário da loja" em Ajustes, a mesma grade no passo do perfil do Onboarding, e a faixa "Enquanto sua loja estava fechada" no topo do Desempenho (componente `FaixaDestaque` no design system).
5. **IA**: o FAQ por código e o prompt informam o horário legível (função de domínio) mais a observação.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `GradeLoja` (7 faixas, valida, `para_mapa`, `de_mapa`), `HorarioLojaInvalido(campo, mensagem)`, `converter_texto_livre`, `texto_do_horario`; `fora_do_horario`, `espera_ate_abrir`, `resumir_fora_do_horario` | `backend/app/domain/horario_loja.py`, `backend/app/domain/fora_do_horario.py` |
| application | `ConfigurarHorarioLoja` (obter/atualizar; erro de domínio → `ErrosDeValidacao`, 422 por campo); `PerfilLoja.horario_observacao`; `atualizar_perfil` preserva `horarios` e `horario_observacao`; `LeitorMetricas.atividade_ia`; `MetricasAgente` lê a grade e monta `ForaDoHorarioResultado` | `backend/app/application/config/{modelos,casos_de_uso,portas}.py`, `backend/app/application/horario_loja.py`, `backend/app/application/metricas.py` |
| adapters / infra | Repositório do perfil (observação), router `horario_loja`, schemas; consulta `atividade_ia`; schema `ForaDoHorarioSchema`; fiação | `backend/app/adapters/outbound/db/{config,models,metricas}.py`, `backend/app/adapters/inbound/http/{horario_loja,schemas_horario_loja,schemas_metricas}.py`, `backend/app/main.py`, `backend/app/infra/dependencias.py`, `backend/migrations/versions/0033_horario_loja.py` |
| frontend | `GradeSemanal`, `FaixaDestaque` (design system); Horário da IA passa a usar `GradeSemanal`; painel Horário da loja; grade no passo do perfil; faixa no Desempenho | `frontend/src/components/ui/{grade-semanal,faixa-destaque}.tsx`, `frontend/src/features/configuracoes/*`, `frontend/src/features/onboarding/passo-perfil.tsx`, `frontend/src/features/desempenho/*` |
| agente / prompt | FAQ de horário e linha "Horários:" do prompt com o texto de `texto_do_horario` (legível + observação). Nenhuma decisão no prompt | `backend/app/domain/intencoes.py`, `backend/app/application/agente/{prompt,acordo}.py`, `backend/app/application/agente/turno/perguntas.py` |

## Contratos
```python
# backend/app/domain/horario_loja.py  (T1)
DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")   # mesmo de retirada._DIAS
LIMITE_OBSERVACAO = 200

class HorarioLojaInvalido(ValueError):
    campo: str      # "dias", "dias[3].fim", "dias[2].inicio", "observacao"
    mensagem: str

@dataclass(frozen=True, slots=True)
class GradeLoja:
    faixas: tuple[FaixaHorario | None, ...]   # 7 posições, 0 = segunda; None = fechado (FaixaHorario de retirada.py)
    observacao: str = ""
    # __post_init__: 7 dias, ao menos um aberto, abre < fecha, observacao.strip() <= 200
    def para_mapa(self) -> dict[str, str]: ...          # {"seg": "09:00-18:00", ...}, fechados omitidos
    @classmethod
    def de_mapa(cls, mapa: Mapping[str, str], observacao: str = "") -> GradeLoja | None: ...
        # None se o mapa estiver vazio ou tiver qualquer chave/valor fora do canônico

def converter_texto_livre(mapa: Mapping[str, str]) -> GradeLoja | None: ...
    # Entende chaves "Segunda a sexta", "Seg a Sex", "seg-sex", "Sábado", "Domingo", "Domingo e feriados",
    # "Todos os dias", "Segunda a sábado"; valores "9h às 19h", "9h-18h", "09:00 - 18:00", "9:30 às 18h",
    # "Fechado". Menção a feriado vira observação ("Feriados: fechado" / "Feriados: 9h às 13h").
    # Qualquer entrada que não entender -> None (nada convertido). Já canônico -> GradeLoja equivalente.

def texto_do_horario(mapa: Mapping[str, str], observacao: str = "") -> str: ...
    # canônico -> "Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. Feriados: fechado"
    # não canônico -> "k: v; k: v" como hoje (+ observação). Substitui acordo.horarios_legiveis.

# backend/app/domain/fora_do_horario.py  (T2)
def fora_do_horario(horarios: HorarioFuncionamento, instante: datetime) -> bool  # hora local; abre conta aberta, fecha já é fora
def espera_ate_abrir(horarios: HorarioFuncionamento, instante: datetime) -> timedelta | None  # via relogio_turno.situacao_loja

@dataclass(frozen=True, slots=True)
class RespostaIa:            # uma mensagem autor='ia' direcao='saida' do período
    conversa_id: UUID; lead_id: UUID | None; enviada_em: datetime; cliente_em: datetime | None  # última msg do cliente antes dela

@dataclass(frozen=True, slots=True)
class HandoffIa:
    lead_id: UUID | None; em: datetime

@dataclass(frozen=True, slots=True)
class ResumoForaDoHorario:
    conversas: int; acordos: int; prontos_vendedor: int
    espera_media: timedelta | None; tempo_resposta_medio: timedelta | None

def resumir_fora_do_horario(
    horarios: HorarioFuncionamento, respostas: Sequence[RespostaIa],
    leads_com_acordo: frozenset[UUID], handoffs: Sequence[HandoffIa],
) -> ResumoForaDoHorario
    # conversa conta se tiver >= 1 resposta fora; espera = da 1ª resposta fora até a abertura;
    # tempo de resposta = 1ª resposta fora - cliente_em (ignora None); acordos = leads das conversas fora
    # em leads_com_acordo; prontos = leads distintos das conversas fora com handoff em instante fora.
    # Instantes recebidos em UTC e convertidos para FUSO (domain/metricas.py) antes de comparar.

# backend/app/application/metricas.py  (T2)
@dataclass(frozen=True, slots=True)
class AtividadeIa:
    respostas: Sequence[RespostaIa]; leads_com_acordo: frozenset[UUID]; handoffs: Sequence[HandoffIa]

class LeitorMetricas(Protocol):
    ...
    async def atividade_ia(self, loja_id: UUID, periodo: Periodo) -> AtividadeIa: ...

class LeitorHorarioLoja(Protocol):     # implementado pelo repositório de config (obter_perfil)
    async def horarios(self, loja_id: UUID) -> Mapping[str, str]: ...

@dataclass(frozen=True, slots=True)
class ForaDoHorarioResultado:
    conversas: Indicador; acordos: Indicador; taxa_conversao: Indicador; fatia: Indicador
    espera_media_ms: Indicador; tempo_resposta_media_ms: Indicador; prontos_vendedor: Indicador
# MetricasResultado.fora_do_horario: ForaDoHorarioResultado | None   (None = loja sem grade canônica)
# taxa_conversao = acordos / conversas; fatia = conversas / conversas_ativas (razao: None sem denominador)
```
- **Endpoints**
  - `GET /lojas/{id}/config/horario-loja` → `{"cadastrado": bool, "dias": [{"aberto", "inicio": "HH:MM", "fim": "HH:MM"}]×7, "observacao": str, "texto_antigo": str | null}`. Sem grade canônica: `cadastrado=false`, `dias` de exemplo (seg–sex 09:00–18:00, sáb 09:00–13:00, dom fechado) e `texto_antigo` = o texto salvo, se houver (formato `"Segunda a sexta: 9h às 19h; Sábado: …"`).
  - `PUT /lojas/{id}/config/horario-loja` corpo `{"dias": [...]×7, "observacao": str}` → 200 com o mesmo corpo do GET; 422 `{"erros":[{"caminho": "dias[3].fim", ...}]}`; 404 loja. Guarda `loja_autorizada_admin_altera` (como o Horário da IA; entra em `ESCRITAS_DO_ADMIN` do `test_rotas_protegidas.py`). Grava `horarios = grade.para_mapa()` e `horario_observacao`.
  - `PUT /config/perfil`: `horarios` continua no schema (o GET devolve), mas o caso de uso ignora o valor recebido e preserva o salvo, junto com `horario_observacao`.
  - `GET /lojas/{id}/metricas`: `MetricasSchema.fora_do_horario: ForaDoHorarioSchema | null` com os 7 `IndicadorSchema` (razões com 4 casas, durações em ms inteiros como os outros).
- **Compatibilidade**: o eval de passo sobrepõe `perfil_loja` por `replace(perfil, ...)` na aplicação (não pela rota): nada quebra; os casos já usam o canônico do seed.

## Dados e migrations
- `0033_horario_loja` (T1): `ALTER TABLE perfil_loja ADD COLUMN horario_observacao TEXT NOT NULL DEFAULT ''`; depois, para cada linha com `horarios` não vazio e não canônico, `converter_texto_livre(horarios)`; se der grade, grava `horarios = para_mapa()` e `horario_observacao`. Importa a função pura do domínio (sem ORM, SQL com `sa.text`).
- Downgrade: remove a coluna. A conversão não é desfeita (o canônico funciona em todo lugar); fica escrito na docstring.
- Sem tabela nova. Métricas sem schema novo (lê `mensagens`, `eventos`).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Salvar a grade e reabrir mostra a mesma grade; resumo no bloco | `backend/tests/integration/test_horario_loja_api.py::test_put_grava_a_grade_canonica_e_o_get_devolve`; `frontend/src/features/configuracoes/horario-loja.test.tsx` | integration / componente |
| Todos fechados ou fecha ≤ abre não salva, erro no campo | `backend/tests/unit/domain/test_horario_loja.py::test_validacoes`; `test_horario_loja_api.py::test_422_por_campo`; `horario-loja.test.tsx` | unit / integration / componente |
| IA responde sábado 09:00–13:00 e cita a observação | `backend/tests/unit/domain/test_intencoes.py` (FAQ com canônico + observação); `backend/tests/unit/application/agente/test_prompt.py` (linha Horários) | unit |
| Onboarding usa a grade | `frontend/src/features/onboarding/passo-perfil.test.tsx` | componente |
| Texto antigo legível é convertido (inclui "Domingo e feriados: Fechado" → observação) | `test_horario_loja.py::test_converter_*`; `backend/tests/integration/test_migration_0033.py` | unit / integration |
| Texto ilegível fica intacto e o GET devolve `texto_antigo` | `test_migration_0033.py`; `test_horario_loja_api.py::test_texto_ilegivel_fica_intacto_e_o_get_mostra_o_texto_antigo`; `horario-loja.test.tsx` | integration / componente |
| Terça 21h10 e sábado 15h contam, terça 17h59 não (= 2) | `backend/tests/unit/domain/test_fora_do_horario.py`; `backend/tests/integration/test_metricas_sql.py::test_atividade_ia` | unit / integration |
| 40 fora, 6 acordos, 100 atendidas → 6 (15%) e 40% | `backend/tests/unit/application/test_metricas.py::test_fora_do_horario_taxas` | unit |
| Espera média 27,5 h (terça 21h → 12 h; sábado 14h → 43 h) e tempo de resposta | `test_fora_do_horario.py::test_espera_*` | unit |
| Handoff às 23h conta uma vez em "prontos" | `test_fora_do_horario.py::test_prontos_vendedor` | unit |
| Setas de variação | `test_metricas.py::test_fora_do_horario_compara_anterior`; `frontend/src/features/desempenho/fora-do-horario.test.tsx` | unit / componente |
| Loja sem grade vê o convite com link para `?ajuste=horario-loja` | `test_metricas.py::test_sem_grade_none`; `fora-do-horario.test.tsx` | unit / componente |
| Demo mostra números plausíveis | avaliação no local (`popular_metricas_demo.py` na loja demo, cujo seed já é canônico) | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Horário da loja: domínio, conversão, migration e rota | 1 | — | `backend/app/domain/horario_loja.py`, `backend/app/application/horario_loja.py`, `backend/app/application/config/{modelos,casos_de_uso,portas,validacao}.py`, `backend/app/adapters/outbound/db/{config,models}.py`, `backend/app/adapters/inbound/http/{horario_loja,schemas_horario_loja,config,schemas_config}.py`, `backend/app/main.py`, `backend/migrations/versions/0033_horario_loja.py`, `backend/tests/unit/test_rotas_protegidas.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` + testes | EQ-402 |
| T2 | Métricas fora do horário: domínio, consulta e caso de uso | 1 | — | `backend/app/domain/fora_do_horario.py`, `backend/app/application/metricas.py`, `backend/app/adapters/outbound/db/metricas.py`, `backend/app/infra/dependencias.py` (`get_metricas_agente`) + testes (`test_metricas.py`, `test_metricas_sql.py`, `test_fora_do_horario.py`) | EQ-403 |
| T3 | Faixa "Enquanto sua loja estava fechada" no Desempenho (schema da API + tela) | 2 | T1, T2 | `backend/app/adapters/inbound/http/schemas_metricas.py`, `backend/tests/integration/test_metricas_api.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}`, `frontend/src/components/ui/faixa-destaque.tsx`, `frontend/src/features/desempenho/*` | EQ-404 |
| T4 | Grade do horário da loja em Ajustes e no Onboarding | 2 | T1 | `frontend/src/components/ui/grade-semanal.tsx`, `frontend/src/features/configuracoes/{horario-ia-cartao,horario-ia,horario-loja,horario-loja-painel,use-config-horario-loja,configuracoes}.ts(x)` + testes, `frontend/src/features/onboarding/{passo-perfil,colunas}.tsx` + teste | EQ-405 |
| T5 | IA informa o horário da grade e a observação | 2 | T1 | `backend/app/domain/intencoes.py`, `backend/app/application/agente/{prompt,acordo}.py`, `backend/app/application/agente/turno/perguntas.py` + testes | EQ-406 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: T1 · `openapi.json` + cliente TS: T1 (onda 1), T3 (onda 2) · `dependencias.py`: T2 (a rota de T1 usa o `get_casos_config`/`Casos` que já existe; se precisar de um `get_configurar_horario_loja`, ele fica em `horario_loja.py` do router ou T1 avisa e a integração resolve).

## Riscos e decisões
- **A IA muda de comportamento nas lojas convertidas**: com o horário canônico, a IA passa a saber se a loja está aberta, valida retirada e o retorno da IA respeita o horário (hoje, para essas lojas, nada disso funcionava). É o objetivo, mas muda conversa em produção → o CD roda o eval de passo real (mudança em `domain/` e `application/agente/`, ~US$ 0,75, autorizado em §1.6).
- **Conversão errada** de um texto ambíguo → regra conservadora: qualquer entrada não entendida cancela a conversão da loja inteira; testes com os formatos reais vistos (anonimizados).
- **Migration importa código do domínio** → se `converter_texto_livre` mudar depois, a migration antiga roda com a versão nova; aceito (função pura, só roda uma vez por banco).
- **Volume da consulta `atividade_ia`**: uma linha por resposta da IA do período (até 366 dias). Com o índice `ix_mensagens_conversa_id_criado_em` e o filtro por loja/período é aceitável; a `cliente_em` vem de `LATERAL (... ORDER BY criado_em DESC LIMIT 1)`. Medir no teste de integração com volume de demo.
- **Grade atual vale para o passado** (decisão do PRD) → sem histórico de horários.
- Fuso fixo UTC−3 (como o resto das métricas).
- Decisão: dois horários continuam separados (Horário da IA = quando a IA fala; Horário da loja = expediente do lojista).

## Fora do escopo técnico
- Feriados nas contas, várias faixas por dia, faixa após meia-noite, histórico de horários, fuso por loja.
- Mudar `popular_metricas_demo.py` (os picos noturnos e o seed canônico da loja demo já geram respostas fora do horário).
- Ligar o Horário da IA ao horário da loja.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Implementada: `atualizar_perfil` segue gravando o perfil inteiro (seed e eval) e o PUT do perfil usa `atualizar_perfil_sem_horario`; `LeitorHorarioLojaSql` mora em `db/metricas.py`; `RepositorioHorarioLoja` próprio (cria o `perfil_loja` com o nome da loja se faltar) |
