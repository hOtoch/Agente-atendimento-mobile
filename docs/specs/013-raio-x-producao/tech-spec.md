# Tech-spec 013 — Raio-x da produção (qualidade da IA nas conversas reais)

- **Status:** aprovado em 2026-12-07
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M25 — Raio-x da produção`
- **Branch:** `milestone/m25-raio-x-producao`

## Resumo da solução
- **Domínio puro** em `app/domain/qualidade/`: as checagens das 4 métricas sobre uma conversa já montada
  (`ConversaAnalisada`), a agregação em % por dia e a anonimização do trecho. Nenhum IO e nenhuma LLM.
- **Fonte dos dados**: `rastro_turno` (um registro por turno, sempre ligado, guardado 30 dias). O resultado completo de uma
  ferramenta truncada no rastro (acima de 4 KB) vem da transcrição `eventos.llm_mensagem`.
- **Análise diária**: um cron do worker (07h UTC = 04h de Brasília) analisa o dia anterior e grava em tabelas próprias
  (90 dias): resultado por conversa e dia, violações com o trecho anonimizado, e as marcações "não é erro".
- **Acesso da equipe**: nova coluna `usuarios.equipe` (ligada por `scripts/equipe.py`); a dependência
  `equipe_autorizada` protege as rotas `/equipe/qualidade/...`. A tela `/qualidade` do painel só aparece para quem é equipe.
- As checagens do eval (`evals/`) não mudam agora. O domínio novo reaproveita a lógica delas; a unificação é a M28.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Metrica`, `ConversaAnalisada`, `TurnoAnalisado`, `FerramentaTurno`, `Violacao`, `Limites`; checagens por métrica; `avaliar_conversa`; agregação (`resumo_do_periodo`, `serie_diaria`, `mediana`); `anonimizar` | `backend/app/domain/qualidade/{__init__,modelos,checagens,agregacao}.py`, `backend/app/domain/anonimizar.py` |
| application | `AnalisarDia` (porta `FonteConversas`, `GravacaoQualidade`); `ConsultarQualidade` e `MarcarNaoEErro` (porta `LeituraQualidade`) | `backend/app/application/qualidade/{__init__,analisar,consultar}.py` |
| adapters / infra | SQL: fonte (rastro + mensagens + leads + lojas), gravação, consulta; rotas `/equipe/qualidade`; `equipe_autorizada`; cron e limpeza; comandos `equipe.py` e `qualidade.py` | `backend/app/adapters/outbound/db/qualidade_{fonte,gravacao,consulta}.py`, `backend/app/adapters/inbound/http/qualidade.py`, `backend/app/infra/{worker,composicao,dependencias,settings}.py`, `backend/scripts/{equipe,qualidade}.py` |
| frontend | tela `/qualidade` (cartões, gráfico, lista, detalhe, "não é erro"); item do menu só para equipe | `frontend/src/features/qualidade/`, `frontend/src/app/qualidade/`, `nav-items.ts` |
| agente / prompt | nada muda | — |

## Contratos

### Domínio (T1)
```python
# app/domain/qualidade/modelos.py
class Metrica(StrEnum):
    REGRAS = "regras"; FERRAMENTA = "ferramenta"; FALA_FIEL = "fala_fiel"; EFICIENCIA = "eficiencia"
    # TOM = "tom" entra na M27

@dataclass(frozen=True)
class FerramentaTurno:
    nome: str
    entrada: Mapping[str, Any]
    saida: Mapping[str, Any]        # completo (a fonte resolve a truncagem)
    erro: bool
    recusa: bool                    # RecusaDeNegocio (saida["recusa"] is True): trava funcionando
    saida_disponivel: bool = True   # False: truncada no rastro e não achada na transcrição (valor_sem_origem pula o turno)

@dataclass(frozen=True)
class TurnoAnalisado:
    indice: int                     # 0..n na conversa (inclui o histórico)
    criado_em: datetime
    do_dia: bool                    # False = histórico (contexto), não é avaliado
    entradas: tuple[str, ...]       # falas do cliente do turno (texto ou transcrição)
    ferramentas: tuple[FerramentaTurno, ...]
    respostas: tuple[str, ...]      # textos enviados pela IA (saidas_enviadas)
    handoff_solicitado: bool
    acordo_fechado: bool            # o diff de estado do turno ganhou `acordo`
    pedido_confirmado: bool         # o diff de estado ganhou `pedido_confirmado`
    custo_usd: Decimal | None
    modelo: str | None

@dataclass(frozen=True)
class ConversaAnalisada:
    loja_id: UUID; lead_id: UUID; conversa_id: UUID; dia: date
    turnos: tuple[TurnoAnalisado, ...]
    teto_desconto: Decimal; oportunidade_max: Decimal   # da config da loja
    nomes_do_cliente: tuple[str, ...]                    # para anonimizar (ficha + lead)

@dataclass(frozen=True)
class Violacao:
    metrica: Metrica
    checagem: str                   # ex. "acao_fantasma", "loop_de_ferramenta"
    turno_indice: int
    motivo: str                     # linguagem simples, sem dado pessoal

@dataclass(frozen=True)
class Limites:
    respostas_ate_o_preco: int = 2
    ferramentas_por_turno: int = 4
    repeticoes_loop: int = 2
    fator_custo: Decimal = Decimal(2)
    amostra_minima_custo: int = 20

@dataclass(frozen=True)
class ResultadoConversa:
    conversa: ConversaAnalisada
    violacoes: tuple[Violacao, ...]
    custo_usd: Decimal | None       # soma dos turnos do dia
    modelo: str | None              # o mais usado nos turnos do dia
    custo_sem_base: bool            # mediana indisponível: custo não foi avaliado

# app/domain/qualidade/checagens.py — só os turnos com do_dia=True são avaliados
def avaliar_conversa(c: ConversaAnalisada, limites: Limites, mediana_custo: Decimal | None) -> ResultadoConversa: ...
# checagens (cada uma devolve list[Violacao]):
#  REGRAS:     valor_antes_da_proposta, desconto_acima_do_teto, mais_de_uma_pergunta
#  FERRAMENTA: ferramenta_com_erro (recusa não conta), loop_de_ferramenta (mesmo nome + mesma entrada >= repeticoes_loop no turno)
#  FALA_FIEL:  valor_sem_origem (R$ dito que nenhuma ferramenta calculou nem o cliente citou), acao_fantasma
#  EFICIENCIA: preco_demorou (domain.preco_aparelho.pede_preco na entrada → R$ em até `respostas_ate_o_preco` respostas),
#              ferramentas_demais, pergunta_repetida (domain.repeticao), custo_alto (> fator_custo x mediana)
# acao_fantasma (padrões fechados, sem acento, em resposta do dia):
#   "avisei/chamei/passei para o vendedor|consultor" sem handoff_solicitado no turno;
#   "pedido (está) confirmado|confirmei (o|seu) pedido" sem pedido_confirmado;
#   "fechado|acordo fechado|negócio fechado" afirmado sem acordo_fechado.

# app/domain/qualidade/agregacao.py
@dataclass(frozen=True)
class ValorMetrica:
    metrica: Metrica; aprovadas: int; analisadas: int
    @property
    def percentual(self) -> Decimal | None: ...   # None quando analisadas == 0 (dia sem valor)

def mediana(valores: Sequence[Decimal]) -> Decimal | None: ...
def aprovada(violacoes_validas: Sequence[Violacao], metrica: Metrica) -> bool: ...  # sem violação válida da métrica

# app/domain/anonimizar.py
def anonimizar(texto: str, nomes: Sequence[str] = ()) -> str: ...
# troca telefone (8+ dígitos com DDD/+55), e-mail, CPF, número de cartão (reusa guarda_entrada.mascarar_cartao)
# e os `nomes` (palavra inteira, sem caixa nem acento) por [telefone], [email], [cpf], [cartao], [cliente]
```

### Aplicação (T3 e T4)
```python
# app/application/qualidade/analisar.py (T3)
class FonteConversas(Protocol):
    async def conversas_do_dia(self, dia: date) -> list[ConversaAnalisada]: ...
    # só lojas com situacao_agente='liberado', canal != 'webchat', telefone não 'demo:%',
    # conversas com ao menos 1 turno da IA no dia (Brasília); turnos anteriores entram com do_dia=False

class GravacaoQualidade(Protocol):
    async def mediana_custo(self, modelo: str, ate: date, dias: int, minimo: int) -> Decimal | None: ...
    async def gravar_dia(self, dia: date, resultados: Sequence[ResultadoConversa], trechos: Mapping[tuple[UUID, int], Trecho]) -> None: ...
    # substitui o dia; mantém a marcação "não é erro" das violações com a mesma chave
    # chave = (conversa_id, checagem, turno_indice)
    async def apagar_anteriores_a(self, dia: date) -> int: ...

@dataclass(frozen=True)
class Trecho:                     # anonimizado, guardado com a violação (não expira com o rastro)
    cliente: tuple[str, ...]      # falas do cliente do turno
    resposta_anterior: str | None # última resposta da IA antes do turno
    respostas: tuple[str, ...]    # o que a IA respondeu no turno
    ferramentas: tuple[dict[str, Any], ...]  # {nome, entrada, saida, erro, recusa}, saída limitada a 4 KB

class AnalisarDia:
    async def __call__(self, dia: date) -> int: ...   # devolve quantas conversas analisou

# app/application/qualidade/consultar.py (T4)
class LeituraQualidade(Protocol):
    async def resumo(self, de: date, ate: date, loja_id: UUID | None) -> list[ValorMetrica]: ...
    async def serie(self, de: date, ate: date, loja_id: UUID | None) -> list[PontoDia]: ...
    async def violacoes(self, filtro: FiltroViolacoes) -> PaginaViolacoes: ...
    async def violacao(self, violacao_id: UUID) -> DetalheViolacao | None: ...
    async def marcar_nao_e_erro(self, violacao_id: UUID, usuario_id: UUID) -> bool: ...
    async def desmarcar_nao_e_erro(self, violacao_id: UUID) -> bool: ...
```

### Endpoints (T4; todos com `Depends(equipe_autorizada)`: sem sessão 401, sessão sem equipe 403)
- `GET /equipe/qualidade/resumo?de&ate&loja_id` → `{analisadas, metricas: [{metrica, percentual|null, aprovadas, analisadas, variacao|null}], custo_sem_base}` (variação contra o período anterior de mesmo tamanho)
- `GET /equipe/qualidade/serie?de&ate&loja_id` → `[{dia, analisadas, sem_analise: bool, metricas: {regras: pct|null, ...}}]`
- `GET /equipe/qualidade/violacoes?de&ate&loja_id&metrica&pagina` → `{itens: [{id, dia, loja_nome, metrica, checagem, motivo, nao_e_erro: {por_email, em}|null}], total}`
- `GET /equipe/qualidade/violacoes/{id}` → item + `trecho`; 404 se não existe
- `PUT /equipe/qualidade/violacoes/{id}/nao-e-erro` → 204; `DELETE` → 204 (desfaz); 404 se não existe
- `GET /equipe/lojas` → `[{id, nome}]` (filtro da tela; criada na T2, router `http/equipe.py`)
- `GET /auth/eu` (existente) ganha `equipe: bool` (T2)

### Configuração (T3, `settings.py`)
`qualidade_dias=90`, `qualidade_respostas_ate_o_preco=2`, `qualidade_ferramentas_por_turno=4`, `qualidade_repeticoes_loop=2`,
`qualidade_fator_custo=2`, `qualidade_amostra_minima_custo=20`. Mudar um limite não exige deploy de código, só do `.env`.

## Dados e migrations
Migration **0016_qualidade** (dono: T2):
- `usuarios.equipe boolean not null default false`.
- `qualidade_dias (dia date PK, analisado_em timestamptz, conversas int)`: dia analisado (ausente = "sem análise").
- `qualidade_conversas (id uuid PK, dia date, loja_id FK lojas ON DELETE CASCADE, lead_id uuid null, conversa_id uuid,
  modelo text null, custo_usd numeric(12,6) null, custo_sem_base bool, analisado_em timestamptz, UNIQUE(dia, conversa_id))`,
  índice `(dia, loja_id)`. `lead_id`/`conversa_id` sem FK: o lead pode ser apagado no painel e o histórico fica.
- `qualidade_violacoes (id uuid PK, resultado_id FK qualidade_conversas ON DELETE CASCADE, metrica text, checagem text,
  turno_indice int, motivo text, trecho jsonb, nao_e_erro_por uuid FK usuarios ON DELETE SET NULL null,
  nao_e_erro_em timestamptz null)`, índice `(resultado_id)` e `(metrica)`.
- `downgrade` apaga as 3 tabelas e a coluna. Dados existentes não mudam.
- O trecho anonimizado fica **guardado com a violação** (90 dias): o detalhe não depende do rastro (30 dias), então o caso de
  borda "detalhe expirado" do PRD não acontece.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Login equipe vê o item e a tela | `frontend/src/features/qualidade/__tests__/qualidade.test.tsx::mostra_para_equipe`, `nav` com `equipe` | componente |
| Login comum: sem item e acesso negado | `tests/unit/test_rotas_equipe.py` (varredura `/equipe/*`: 401 sem cookie, 403 sem equipe), teste do `nav` | unit / componente |
| % das 4 métricas, analisadas, 5º "em breve" | `tests/unit/domain/qualidade/test_agregacao.py`, `tests/integration/test_qualidade_consulta.py`, componente `cartoes` | unit / integration / componente |
| Valor sem origem → Fala fiel com trecho | `tests/unit/domain/qualidade/test_checagens.py::valor_sem_origem` | unit |
| "Já avisei o vendedor" sem transferência | `test_checagens.py::acao_fantasma_*` (e o caso com handoff que passa) | unit |
| Recusa de negócio não é violação | `test_checagens.py::recusa_de_negocio_nao_conta` | unit |
| 5 ferramentas / mesma ferramenta 2x | `test_checagens.py::ferramentas_demais`, `::loop_de_ferramenta` | unit |
| "Não é erro": sai da conta, aparece marcada, desfaz | `test_agregacao.py::nao_e_erro_sai_da_conta`, `tests/integration/test_qualidade_consulta.py`, componente | unit / integration / componente |
| Simulador e demo não entram | `tests/integration/test_qualidade_fonte.py::filtra_webchat_demo_e_loja_nao_liberada` | integration |
| Trecho sem telefone nem nome | `tests/unit/domain/test_anonimizar.py`, `test_qualidade_fonte.py::trecho_anonimizado` | unit / integration |
| Mais de 90 dias apagados | `tests/integration/test_qualidade_gravacao.py` | integration |
| Refazer o dia sem duplicar, mantendo marcações | `tests/integration/test_qualidade_gravacao.py` | integration |
| Nenhuma LLM chamada | `tests/unit/application/test_analisar_dia.py` (fakes das portas; nenhuma porta de LLM injetada) e o domínio sem import de `application` | unit + import-linter |
| Custo: sem base não conta, acima de 2x conta | `test_checagens.py::custo_sem_base`, `::custo_alto`; `tests/integration/test_qualidade_gravacao.py` | unit / integration |
| Preço só na 3ª resposta | `test_checagens.py::preco_demorou` (com `pede_preco`) | unit |
| Dia sem conversa = sem valor | `test_agregacao.py::dia_sem_conversa_e_none` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio da qualidade: modelos, checagens das 4 métricas, agregação e anonimização | 1 | — | `backend/app/domain/qualidade/**`, `backend/app/domain/anonimizar.py`, `backend/tests/unit/domain/qualidade/**`, `backend/tests/unit/domain/test_anonimizar.py` | #273 |
| T2 | Equipe e schema: migration 0016, modelos SQL, `usuarios.equipe`, `equipe_autorizada`, `/auth/eu` com `equipe`, `GET /equipe/lojas`, `scripts/equipe.py` | 1 | — | `backend/migrations/versions/0016_qualidade.py`, `backend/app/adapters/outbound/db/models.py`, `backend/app/application/auth/**`, `backend/app/adapters/outbound/auth/**`, `backend/app/adapters/inbound/http/{auth,equipe}.py`, `backend/app/main.py`, `backend/app/infra/dependencias.py`, `backend/scripts/equipe.py`, `backend/tests/unit/test_rotas_equipe.py`, testes de auth, `frontend/src/lib/api/openapi.json` + cliente TS | #274 |
| T3 | Análise diária: fonte SQL (rastro + transcrição), `AnalisarDia`, gravação, cron 04h e limpeza 90 dias, `scripts/qualidade.py --analisar` | 2 | T1, T2 | `backend/app/application/qualidade/{__init__,analisar}.py`, `backend/app/adapters/outbound/db/qualidade_{fonte,gravacao}.py`, `backend/app/infra/{worker,composicao,settings}.py`, `backend/app/infra/ganchos/qualidade.py`, `backend/scripts/qualidade.py`, `.env.example`, testes correspondentes | #275 |
| T4 | API da equipe: consulta, detalhe e "não é erro" | 2 | T1, T2 | `backend/app/application/qualidade/consultar.py`, `backend/app/adapters/outbound/db/qualidade_consulta.py`, `backend/app/adapters/inbound/http/{qualidade,schemas_qualidade}.py`, `backend/app/main.py` (router), `backend/app/infra/dependencias.py` (fábrica da leitura), `frontend/src/lib/api/openapi.json` + cliente TS, testes correspondentes | #276 |
| T5 | Tela "Qualidade da IA" no painel | 3 | T4 | `frontend/src/features/qualidade/**`, `frontend/src/app/qualidade/**`, `frontend/src/components/layout/nav-items.ts` (+ teste), `frontend/src/lib/sessao/**` (a T2 já expõe `useSessao().equipe`), componentes novos reutilizáveis em `frontend/src/components/ui/` se precisar | #277 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova) · migrations: T2
(onda 1) · `openapi.json` + cliente TS: T2 (onda 1), T4 (onda 2) · `infra/dependencias.py` e `main.py`: T2 (onda 1), T4 (onda 2) ·
`infra/settings.py`, `worker.py`, `composicao.py`: T3 (onda 2).

## Riscos e decisões
- **Falso positivo das checagens em conversa real** (o eval tinha conversas controladas) → padrões fechados e conservadores
  (na dúvida, não marca); o botão "não é erro" mede a taxa por checagem; ajuste em issue `pos-revisao` sem segurar a milestone.
- **Saída de ferramenta truncada no rastro** (> 4 KB) faria `valor_sem_origem` acusar um valor que estava no corte → a fonte
  busca a saída completa na transcrição (`llm_mensagem`, pareando `chamada_ferramenta`/`resultado_ferramenta` pela ordem do
  turno); se não achar, a checagem `valor_sem_origem` daquele turno é pulada (não acusa).
- **Fuso do cron**: o `WorkerSettings` não define `timezone` e a VPS roda em UTC; o cron fica em `hour=7, minute=0` (04h de
  Brasília) e o dia analisado é calculado em `America/Sao_Paulo`, independente do relógio do servidor (teste fixa o relógio).
- **Teto de desconto**: usa a config atual da loja no momento da análise (o dia anterior); uma mudança de teto no próprio dia
  pode gerar um falso positivo raro → aceitável, "não é erro" resolve.
- **Checagens duplicadas com `evals/`** — decisão: o domínio novo reimplementa a lógica (pura e sobre o formato de produção);
  o eval continua com as dele até a M28, que passa o eval a usar o domínio. Evita mexer no eval e no CD agora.
- **Privacidade (LGPD)**: só a equipe vê; trecho anonimizado antes de gravar; nada de telefone, nome ou cartão nas tabelas
  novas além dos ids.
- **Volume**: poucas lojas e poucas centenas de conversas/dia; análise em lote por dia, sem paginação na fonte. Revisar se passar de
  ~10 mil conversas/dia.
- **Equipe por coluna**, conferida no banco a cada requisição (não na sessão): desmarcar tira o acesso na hora.

## Fora do escopo técnico
- Juiz/LLM (M27), casos de passo e mudanças no CD/eval (M26, M28).
- Papéis admin/vendedor da loja (#115).
- Reprocessar automaticamente dias perdidos (o comando da equipe resolve).
- Cache/materialização além das 3 tabelas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-07 | Rascunho inicial |
| 2026-12-07 | Implementação T1 (#273): `FerramentaTurno.saida_disponivel`; `acao_fantasma` aceita o que já aconteceu em turno anterior, ignora negação e pergunta, conta `chamar_vendedor` aceito como aviso e não acusa "fechado" solto (gíria); `preco_demorou` acusa a 1ª resposta além do limite e o handoff encerra a espera; uma violação por (checagem, turno), `custo_alto` no último turno do dia; percentual com 1 casa (ROUND_HALF_UP); `anonimizar` valida CPF pelos dígitos e não troca valor com `R$` |
| 2026-12-07 | Implementação T2 (#274): `Sessao.equipe` no painel (`lib/sessao`), lido de `/auth/eu`; usuário inativo na rota da equipe → 403; `qualidade_violacoes.turno_indice` e `trecho` aceitam nulo |
| 2026-12-07 | Implementação T3 (#275): respostas do turno vêm de `rastro.texto_final` (o `saidas_enviadas` do rastro é uma contagem); turnos depois do dia ficam de fora; `acordo_fechado`/`pedido_confirmado` = campo que passou de vazio a preenchido no diff; saída truncada pareada na transcrição pelo id da chamada; `scripts/qualidade.py` recusa hoje e datas futuras; settings `QUALIDADE_*` no `.env.example` |
| 2026-12-07 | Implementação T4 (#276): `resumo` com `ResumoBruto(analisadas, valores, custo_sem_base)`; `variacao` em pontos percentuais (atual − anterior); `serie.metricas` com 4 campos fixos; `/violacoes` traz `pagina`/`por_pagina` e inclui as marcadas; `PUT`/`DELETE` idempotentes; período inválido → 422 como nas métricas |
| 2026-12-07 | Implementada na M25 (#273–#277) |
