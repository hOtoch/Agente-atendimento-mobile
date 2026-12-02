# Tech-spec 003 — Onboarding guiado e liberação do agente

- **Status:** aprovado em 2026-12-02
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M16 — Onboarding guiado e liberação do agente`
- **Branch:** `milestone/m16-onboarding-guiado`

## Resumo da solução
1. **Situação do agente por loja** (`lojas.situacao_agente`): `aguardando_onboarding` → `aguardando_liberacao` → `liberado` ⇄ `suspenso`. As transições e a pergunta "a IA pode responder?" são funções puras do domínio.
2. **Trava única** (`GuardaLiberacao`, application) consultada por **todo envio automático**: turno da IA (`ProcessarConversa`), vigia, comandos `/reset` e `/ia` e follow-up. A resposta do vendedor pelo painel não passa pela trava. A mensagem do cliente continua sendo gravada (lead, conversa, SSE) como hoje.
3. **Simulador isento**: o painel passa a abrir a sessão do simulador por uma rota **autenticada** que registra a sessão no Redis; a trava libera a IA para `(loja, webchat, sessão registrada)`.
4. **Estado do onboarding** (`onboarding_lojas`): respostas de "Sobre o seu negócio" (JSONB) e abas adiadas ("vou ver na reunião"). O estado das 10 abas é calculado no domínio a partir do checklist atual, das respostas, das adiadas e da conexão do WhatsApp. A API recusa o envio com pendências.
5. **Painel**: onboarding em abas no topo, com barra de progresso, cartões de pergunta e opções em botões (componentes novos no design system). O painel abre nele quando o onboarding não foi enviado, e um aviso no topo do painel mostra a situação.
6. **Comando da equipe** `scripts/liberar_loja.py`: `--listar`, `--ver`, `--liberar [--forcar]`, `--suspender`.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `SituacaoAgente`, `Aba`, `RespostasNegocio` + `validar_respostas`, `avaliar_abas`, `pendencias_envio`, transições (`enviar`, `liberar`, `suspender`), `ia_pode_responder`, `negocio_editavel`; erros tipados | `backend/app/domain/onboarding.py` |
| application | Portas (`RepositorioOnboarding`, `SituacaoLojas`, `SessoesSimulador`, `ConexaoWhatsapp`, `ChecklistLoja`); casos de uso `CasosOnboarding` (estado, salvar negócio, adiar, enviar) e `CasosLiberacao` (listar, ver, liberar, suspender); `GuardaLiberacao`; fakes em memória | `backend/app/application/onboarding/{__init__,portas,casos_de_uso,guarda,memoria}.py` |
| application (trava) | Parâmetro opcional `guarda` em `ProcessarConversa`, `Vigia`, `criar_preprocessador` (comandos) e `EnviarFollowups`; `None` mantém o comportamento atual | `application/agente/processar_conversa.py`, `application/vigia.py`, `application/entrada/comandos.py`, `application/followup.py` |
| adapters / infra | Migration 0011; `Loja` ganha colunas; `RepositorioOnboardingSql`, `SituacaoLojasSql`; `SessoesSimuladorRedis`; rotas `/lojas/{id}/onboarding*` e `/lojas/{id}/simulador/sessoes`; `IdentidadeSchema.situacao_agente`; composição da trava (API, worker, ganchos); `criar_loja` e seed | ver tarefas |
| frontend | `components/ui/{progresso,grupo-opcoes,cartao-pergunta}.tsx`; onboarding em abas; aba Negócio; Revisão e envio; adiar; abertura automática; aviso no topo; simulador com sessão autenticada; passos com opções prontas | `frontend/src/...` |
| agente / prompt | Nada muda no prompt nem nas ferramentas | — |

## Contratos

### Domínio (`backend/app/domain/onboarding.py`)
```python
class SituacaoAgente(StrEnum):
    AGUARDANDO_ONBOARDING = "aguardando_onboarding"
    AGUARDANDO_LIBERACAO = "aguardando_liberacao"
    LIBERADO = "liberado"
    SUSPENSO = "suspenso"

class Aba(StrEnum):  # ordem = ordem de exibição
    NEGOCIO = "negocio"; LOJA = "loja"; VENDEDORES = "vendedores"; PRECO = "preco"
    PAGAMENTO = "pagamento"; TAXAS = "taxas"; TROCA = "troca"; ESTOQUE = "estoque"
    WHATSAPP = "whatsapp"; REVISAO = "revisao"

ABAS_ADIAVEIS: frozenset[Aba] = {TAXAS, TROCA, ESTOQUE, WHATSAPP}
ABAS_OBRIGATORIAS: tuple[Aba, ...] = (NEGOCIO, LOJA, VENDEDORES, PRECO, PAGAMENTO, TAXAS, TROCA, ESTOQUE, WHATSAPP)

# Opções (StrEnum): FaixaAtendimentos(ate_100, de_100_a_500, de_500_a_2000, mais_de_2000)
# FaixaVendedores(um, de_2_a_5, de_6_a_10, mais_de_10); Condicao(novos, seminovos, ambos)
# Marca(apple, samsung, motorola, xiaomi, outras); FaixaTicket(ate_1500, de_1500_a_3000, de_3000_a_6000, mais_de_6000)
# Erp(mercado_phone, outro, nenhum); CanalAtendimento(whatsapp, instagram, site, loja_fisica)
# Objetivo(responder_rapido, fora_do_horario, qualificar, vender_troca)

@dataclass(frozen=True)
class RespostasNegocio:  # todos opcionais: salvar parcial é permitido
    atendimentos_mes: FaixaAtendimentos | None = None
    vendedores: FaixaVendedores | None = None
    condicao: Condicao | None = None
    marcas: frozenset[Marca] = frozenset()
    aceita_troca: bool | None = None
    ticket_medio: FaixaTicket | None = None
    erp: Erp | None = None
    erp_outro: str | None = None          # até 100 caracteres
    canais: frozenset[CanalAtendimento] = frozenset()
    objetivos: frozenset[Objetivo] = frozenset()
    desafio: str | None = None            # opcional, até 500 caracteres

@dataclass(frozen=True)
class ErroCampo:
    campo: str
    mensagem: str   # ex.: ("erp_outro", "Diga qual sistema a loja usa")

def validar_respostas(r: RespostasNegocio) -> list[ErroCampo]: ...      # coerência e tamanhos (não exige completude)
def faltantes_negocio(r: RespostasNegocio) -> list[str]: ...           # rótulos das perguntas sem resposta

@dataclass(frozen=True)
class FatosOnboarding:
    checklist: Mapping[str, bool]       # chaves do checklist atual (perfil, vendedores, regras_preco, pagamento, taxas, tabela_troca, estoque, mapeamento_sku)
    detalhes: Mapping[str, str | None]  # detalhe do checklist, para a mensagem de pendência
    negocio: RespostasNegocio
    adiadas: frozenset[Aba]
    whatsapp_conectado: bool | None     # None = não deu para consultar
    situacao: SituacaoAgente

@dataclass(frozen=True)
class EstadoAba:
    aba: Aba
    completa: bool
    adiada: bool
    adiavel: bool
    pendencias: tuple[str, ...]         # frases para o usuário

def avaliar_abas(f: FatosOnboarding) -> list[EstadoAba]: ...           # 10 abas, em ordem
def pendencias_envio(abas: Sequence[EstadoAba]) -> list[str]: ...       # "WhatsApp: conecte ou marque 'vou ver isso na reunião'"

class OnboardingIncompleto(Exception): pendencias: list[str]
class TransicaoInvalida(Exception): situacao: SituacaoAgente; acao: str
class LiberacaoSemEnvio(Exception): ...   # liberar a partir de aguardando_onboarding sem forcar

def enviar(situacao: SituacaoAgente, pendencias: Sequence[str]) -> SituacaoAgente: ...
def liberar(situacao: SituacaoAgente, *, forcar: bool) -> SituacaoAgente: ...
def suspender(situacao: SituacaoAgente) -> SituacaoAgente: ...
def ia_pode_responder(situacao: SituacaoAgente, *, e_simulador: bool) -> bool: ...
def negocio_editavel(situacao: SituacaoAgente) -> bool: ...
```
Regras das abas:
- `NEGOCIO`: completa quando `faltantes_negocio` está vazio e `validar_respostas` não aponta erro.
- `LOJA` = `perfil`; `VENDEDORES` = `vendedores`; `PRECO` = `regras_preco`; `PAGAMENTO` = `pagamento`.
- `TAXAS` = `taxas` **ou** adiada. `TROCA` = `tabela_troca` **ou** adiada. `ESTOQUE` = (`estoque` e `mapeamento_sku`) **ou** adiada.
- `WHATSAPP` = conectado **ou** adiada.
- `REVISAO` = situação diferente de `aguardando_onboarding`.

Transições:

| Ação | aguardando_onboarding | aguardando_liberacao | liberado | suspenso |
|---|---|---|---|---|
| `enviar` (sem pendências) | → aguardando_liberacao | `TransicaoInvalida` | `TransicaoInvalida` | `TransicaoInvalida` |
| `enviar` (com pendências) | `OnboardingIncompleto` | | | |
| `liberar` | `LiberacaoSemEnvio`; com `forcar` → liberado | → liberado | liberado (sem mudança) | → liberado |
| `suspender` | `TransicaoInvalida` | `TransicaoInvalida` | → suspenso | suspenso (sem mudança) |

- `ia_pode_responder`: `True` se `liberado` ou `e_simulador`.
- `negocio_editavel`: `True` em `aguardando_onboarding` e `aguardando_liberacao`.

### Application (`backend/app/application/onboarding/`)
```python
class RepositorioOnboarding(Protocol):
    async def obter(self, loja_id: UUID) -> tuple[RespostasNegocio, frozenset[Aba]]: ...   # vazio se não houver linha
    async def salvar_negocio(self, loja_id: UUID, r: RespostasNegocio) -> None: ...
    async def salvar_adiadas(self, loja_id: UUID, abas: frozenset[Aba]) -> None: ...

class SituacaoLojas(Protocol):
    async def obter(self, loja_id: UUID) -> tuple[SituacaoAgente, datetime | None] | None: ...  # (situação, enviado_em); None = loja não existe
    async def definir(self, loja_id: UUID, situacao: SituacaoAgente, *, enviado_em: datetime | None = None) -> None: ...
    async def listar(self) -> list[ResumoLoja]: ...   # ResumoLoja(loja_id, nome, email_dono, situacao, enviado_em)
    async def por_email(self, email: str) -> UUID | None: ...

class SessoesSimulador(Protocol):
    async def registrar(self, loja_id: UUID, sessao: str) -> None: ...
    async def e_simulador(self, loja_id: UUID, sessao: str) -> bool: ...

class ConexaoWhatsapp(Protocol):
    async def conectado(self, loja_id: UUID) -> bool | None: ...   # None = Evolution fora

class ChecklistLoja(Protocol):
    async def checklist(self, loja_id: UUID) -> list[ItemChecklist]: ...   # CasosDeUsoConfig satisfaz

@dataclass(frozen=True)
class EstadoOnboarding:
    situacao: SituacaoAgente; enviado_em: datetime | None
    abas: list[EstadoAba]; concluidas: int; total: int
    pode_enviar: bool; pendencias_envio: list[str]
    negocio: RespostasNegocio; negocio_editavel: bool

class CasosOnboarding:
    async def estado(self, loja_id) -> EstadoOnboarding
    async def salvar_negocio(self, loja_id, r) -> EstadoOnboarding     # ErrosDeValidacao (422) | TransicaoInvalida (409) se não editável
    async def salvar_adiadas(self, loja_id, abas) -> EstadoOnboarding  # ErrosDeValidacao se aba não adiável
    async def enviar(self, loja_id) -> EstadoOnboarding                 # OnboardingIncompleto | TransicaoInvalida (409); grava enviado_em = agora

class CasosLiberacao:
    async def listar(self) -> list[ResumoLoja]
    async def ver(self, email) -> tuple[ResumoLoja, RespostasNegocio]
    async def liberar(self, email, *, forcar=False) -> SituacaoAgente
    async def suspender(self, email) -> SituacaoAgente
    # UsuarioNaoEncontrado se o e-mail não existe

class GuardaLiberacao:
    def __init__(self, situacoes: SituacaoLojas, simulador: SessoesSimulador): ...
    async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool  # e_simulador só consultado para Canal.WEBCHAT
    async def loja_liberada(self, loja_id: UUID) -> bool                         # follow-up (ignora simulador)
```
Na trava, loja sem situação (`None`) conta como **não liberada**. Os erros de validação reaproveitam `ErrosDeValidacao` (`application/config/modelos.py`), com `caminho` = nome do campo.

### Endpoints (router novo `adapters/inbound/http/onboarding.py`, com `dependencies=[Depends(loja_autorizada)]`)
- `GET /lojas/{loja_id}/onboarding` → `EstadoOnboardingSchema`
  `{situacao, enviado_em, abas: [{aba, completa, adiada, adiavel, pendencias}], concluidas, total, pode_enviar, pendencias_envio, negocio: RespostasNegocioSchema, negocio_editavel}`
- `PUT /lojas/{loja_id}/onboarding/negocio` com corpo `RespostasNegocioSchema` (campos opcionais; listas como arrays de strings) → 200 com o estado | 422 `{"erros":[{caminho, mensagem}]}` | 409 se não editável
- `PUT /lojas/{loja_id}/onboarding/adiadas` com `{abas: Aba[]}` (conjunto inteiro) → 200 com o estado | 422
- `POST /lojas/{loja_id}/onboarding/enviar` → 200 com o estado | 409 `{"erros":[{caminho:"onboarding", mensagem}]}` (uma entrada por pendência, ou "Onboarding já enviado")
- `POST /lojas/{loja_id}/simulador/sessoes` → 201 `{sessao}` (registra no Redis)
- `GET /auth/eu` e `POST /auth/login`: `IdentidadeSchema` ganha `situacao_agente: SituacaoAgente`
- `GET /lojas/{loja_id}/onboarding/checklist` continua igual.

### Redis
`[prefixo]simulador:<loja_id>:<sessao>` = "1", TTL de 30 dias, renovado a cada `registrar`. Sessão que expirou passa a ser tratada como chat público. O painel abre outra pelo **Nova conversa**.

### Comando `backend/scripts/liberar_loja.py`
`--listar` (tabela: loja, e-mail do dono, situação, enviado em) · `--ver --email X` (respostas de negócio + situação) · `--liberar --email X [--forcar]` · `--suspender --email X` · `--database-url`.
Saída 0 ok; 1 e-mail não encontrado; 2 transição inválida ou liberar sem envio e sem `--forcar`.

## Dados e migrations
Migration `0011_onboarding_liberacao.py` (`down_revision="0010"`):
- `lojas.situacao_agente VARCHAR(30) NOT NULL`, criada com `server_default 'liberado'` (as lojas existentes ficam liberadas). Em seguida o default muda para `'aguardando_onboarding'`. CHECK `ck_lojas_situacao_agente_valida` com os 4 valores.
- `lojas.onboarding_enviado_em TIMESTAMPTZ NULL`.
- Tabela `onboarding_lojas`: `loja_id UUID PK FK lojas ON DELETE CASCADE`, `respostas_negocio JSONB NOT NULL DEFAULT '{}'`, `abas_adiadas JSONB NOT NULL DEFAULT '[]'`, `atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()`.
- O downgrade remove a tabela, as colunas e o CHECK.

`criar_loja` cria a loja já em `aguardando_onboarding` (vem do default). O seed da loja demo grava `liberado` explicitamente (idempotente).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Primeiro acesso abre o onboarding | `frontend/src/lib/sessao/sessao.test.tsx` (troca de senha → `/onboarding` se `aguardando_onboarding`); `src/app/page.test.tsx` (raiz → `/onboarding` se não enviado, senão `/kanban`) | componente |
| Barra "N de 10" e 10 abas com ✓ | `features/onboarding/onboarding.test.tsx::abas_e_progresso` | componente |
| Aba Negócio salva e avança | `features/onboarding/aba-negocio.test.tsx`; `tests/unit/application/test_onboarding.py::test_salvar_negocio`; `tests/integration/test_onboarding_sql.py` | componente / unit / integration |
| ERP "outro" sem nome → erro | `tests/unit/domain/test_onboarding.py::test_erp_outro_exige_nome`; `aba-negocio.test.tsx::erro_erp_outro` | unit / componente |
| "Vou ver na reunião" completa a aba | `test_onboarding.py` (domínio) `::test_adiada_completa_aba` e `::test_aba_nao_adiavel_recusada` (application); `onboarding.test.tsx::adiar` | unit / componente |
| Envio bloqueado com pendências (tela e API) | domínio `::test_pendencias_envio`; `tests/unit/http/test_onboarding_api.py::test_enviar_incompleto_409`; `revisao-envio.test.tsx::desabilitado_lista_pendencias` | unit / componente |
| Envio completo → "Recebemos" e aguardando liberação | application `::test_enviar_grava_data_e_situacao`; `revisao-envio.test.tsx::enviado` | unit / componente |
| Aviso no topo até enviar | `components/layout/aviso-situacao.test.tsx` (3 textos por situação + liberado sem aviso) | componente |
| Loja não liberada: mensagem gravada, IA calada (WhatsApp e chat) | `tests/unit/application/agente/test_processar_conversa_guarda.py`; `tests/unit/application/test_vigia.py::test_nao_envia_loja_nao_liberada`; `tests/unit/application/entrada/test_comandos.py::test_ignora_loja_nao_liberada`; `tests/integration/test_webchat_guarda.py` (mensagem grava conversa e o canal não recebe saída) | unit / integration |
| Simulador responde antes de liberar | `test_processar_conversa_guarda.py::test_simulador_responde`; `tests/integration/test_sessoes_simulador_redis.py`; `features/simulador/simulador.test.tsx::abre_sessao_autenticada` | unit / integration / componente |
| Follow-up não envia em loja não liberada | `tests/unit/application/test_followup.py::test_pula_loja_nao_liberada` | unit |
| Liberar → IA responde; aviso some | domínio `::test_transicoes`; `tests/unit/scripts/test_liberar_loja.py::test_liberar`; `aviso-situacao.test.tsx::liberado_sem_aviso` | unit / componente |
| Suspender → IA para; aviso de pausa | domínio `::test_transicoes`; `test_liberar_loja.py::test_suspender`; `aviso-situacao.test.tsx::suspenso` | unit / componente |
| Listagem e ver respostas | `test_liberar_loja.py::test_listar` / `::test_ver`; `tests/integration/test_onboarding_sql.py::test_listar` | unit / integration |
| Lojas existentes continuam liberadas | `tests/integration/test_banco.py::test_0011_lojas_existentes_liberadas` | integration |
| Depois de liberado, Negócio só leitura | domínio `::test_negocio_editavel`; API `::test_negocio_409_liberado`; `aba-negocio.test.tsx::somente_leitura` | unit / componente |
| Celular 390 px | `onboarding.test.tsx::abas_rolam` (lista de abas com rolagem horizontal) + conferência manual no PR | componente / manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio e casos de uso do onboarding e da liberação | 1 | — | `backend/app/domain/onboarding.py`, `backend/app/application/onboarding/*`, `tests/unit/domain/test_onboarding.py`, `tests/unit/application/test_onboarding.py`, `tests/unit/application/test_guarda_liberacao.py`, `.importlinter` (se precisar) | #144 |
| T2 | Componentes de formulário guiado no design system | 1 | — | `frontend/src/components/ui/{progresso,grupo-opcoes,cartao-pergunta}.tsx` + testes, vitrine `frontend/src/app/design/*`, `DESIGN.md` §8.3 | #145 |
| T3 | Persistência: migration 0011, repositórios, identidade, criar_loja e seed | 2 | T1 | `backend/migrations/versions/0011_*.py`, `adapters/outbound/db/models.py`, `adapters/outbound/db/onboarding.py`, `application/auth/{modelos,memoria}.py`, `adapters/outbound/auth/usuarios.py`, `app/infra/seed.py`, `scripts/criar_loja.py`, testes de integração | #146 |
| T4 | Trava da IA no atendimento (turno, vigia, comandos, follow-up) + sessões do simulador no Redis | 2 | T1 | `application/agente/processar_conversa.py`, `application/vigia.py`, `application/entrada/comandos.py`, `application/followup.py`, `adapters/outbound/simulador/sessoes_redis.py`, testes unit e de integração Redis | #147 |
| T5 | API do onboarding, sessão do simulador, identidade e composição da trava | 3 | T3, T4 | `adapters/inbound/http/{onboarding,schemas_onboarding,simulador,auth}.py`, `adapters/inbound/http/erros.py`, `app/main.py`, `app/infra/{composicao,dependencias,worker}.py`, `app/infra/ganchos/comandos.py`, `openapi.json`, `frontend/src/lib/api/schema.d.ts`, testes de API | #148 |
| T6 | Comando da equipe `liberar_loja` | 3 | T3 | `backend/scripts/liberar_loja.py`, `tests/unit/scripts/test_liberar_loja.py` | #149 |
| T7 | Onboarding em abas: shell, aba Negócio, adiar, Revisão e envio | 4 | T2, T5 | `frontend/src/features/onboarding/{onboarding,passos,aba-negocio,revisao-envio,adiar-reuniao,use-onboarding}.tsx/ts` + testes | #150 |
| T8 | Abertura automática, aviso no topo e simulador com sessão autenticada | 4 | T5 | `frontend/src/lib/sessao/sessao.tsx`, `frontend/src/app/page.tsx`, `frontend/src/features/auth/*` (pós-troca de senha), `frontend/src/components/layout/{app-shell,aviso-situacao}.tsx`, `frontend/src/features/simulador/{api,chat-web}.ts(x)`, `frontend/src/app/simulador/page.tsx` + testes | #151 |
| T9 | Passos de configuração em cartões com opções prontas | 4 | T2, T5 | `frontend/src/features/onboarding/{passo-perfil,passo-preco,passo-pagamento,passo-whatsapp}.tsx` + testes | #152 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém (nenhuma dependência nova).
- Migrations: T3 (onda 2).
- `openapi.json` + cliente TS: T5 (onda 3).
- `app/main.py`: T5.
- `.importlinter`: T1.
- `features/onboarding/onboarding.tsx`: T7. T9 só mexe nos `passo-*.tsx`, que o shell da T7 renderiza dentro da aba.

## Riscos e decisões
- **Simulador e chat público eram indistinguíveis** → rota autenticada com registro no Redis (TTL 30 dias). Alternativa descartada: um valor novo em `Canal`, que mexeria em CHECKs do banco, no `CanalLiteral` e nas métricas.
- **Envio automático fora do turno da IA** (vigia "só um instante", `/reset`, `/ia`, follow-up) → todos recebem a mesma `GuardaLiberacao`. A T4 faz um `grep "\.enviar("` em `app/` e lista no relatório os envios que ficaram sem trava, com o motivo (o do painel é do vendedor e fica de fora de propósito).
- **Mensagem guardada e consumida sem resposta**: com a IA desligada, `ProcessarConversa` marca as entradas como consumidas (igual ao caso "dono vendedor"). Ao liberar, a IA **não** responde mensagens antigas; responde a próxima que chegar. Decisão: evita respostas atrasadas de dias.
- **Lojas existentes**: o default `liberado` na criação da coluna, trocado em seguida, evita que a Power pare de atender no deploy. Há teste de integração para isso.
- **WhatsApp fora do ar no envio**: `conectado = None` conta como pendente (a não ser que a aba esteja adiada). A mensagem de pendência diz "não foi possível conferir o WhatsApp agora".
- **Abertura automática "pode pausar"**: o redirecionamento acontece na raiz (`/`) e depois da troca de senha. Ninguém fica preso: dá para navegar para qualquer tela.
- **Custo**: nenhum teste chama LLM; a trava não muda o prompt (o roteiro da Power não é afetado).

## Fora do escopo técnico
- Tela de admin e papéis (#115).
- Mudar `CasosDeUsoConfig.checklist` ou as validações de configuração.
- Reprocessar mensagens acumuladas na liberação.
- Renomear a rota `/onboarding`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-02 | Rascunho inicial |
| 2026-12-02 | Onda 1 (#144): construtores `CasosOnboarding(repositorio, situacoes, checklist, whatsapp, relogio)`, `CasosLiberacao(situacoes, repositorio)`, `GuardaLiberacao(situacoes, simulador)`; `ResumoLoja.email_dono: str \| None`; `SituacaoLojas.definir(..., enviado_em=None)` **não apaga** a data já gravada (o adaptador SQL deve manter essa semântica); `enviar` fora de `aguardando_onboarding` → `TransicaoInvalida` antes de checar pendências; `salvar_negocio` checa a edição antes de validar; `CasosLiberacao.liberar/suspender/ver` levantam `UsuarioNaoEncontrado` para e-mail inexistente; frases de pendência: `pendencias_envio` = "<Aba>: <frase>"; fakes exportados em `application/onboarding/memoria.py`. Import-linter fica no `pyproject.toml` (não há `.importlinter`). |
| 2026-12-02 | Implementada (#144–#152). Na integração da onda 4: rodapé "Salvar e continuar" unificado em todas as abas de configuração (decisão do dono), via `registrarSalvar` nos passos; situação recarregada (`recarregarIdentidade`) após o envio; título interno dos passos removido (o cabeçalho da aba já mostra). Testes de API ficam em `tests/unit/adapters/`; `ConexaoWhatsappGateway` em `application/onboarding/conexao.py`. |
