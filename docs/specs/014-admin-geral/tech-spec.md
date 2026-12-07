# Tech-spec 014 — Admin geral da plataforma

- **Status:** aprovado em 2026-12-07
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M26 — Admin geral da plataforma`
- **Branch:** `milestone/m26-admin-geral`

## Resumo da solução
- **Login sem loja**: `usuarios.loja_id` passa a aceitar nulo e ganha a coluna `admin` (CHECK: admin ⇔ sem loja). A sessão
  guarda `loja_id = null` para o admin. O repositório de usuários troca o join interno com `lojas` por externo.
- **A marca `equipe` sai de uso**: `equipe_autorizada` vira `admin_autorizada`, as rotas `/equipe/*` viram `/admin/*` e o
  `scripts/equipe.py` vira `scripts/admin.py` (criar, listar, desativar, reativar). A coluna `usuarios.equipe` fica no banco
  sem uso (migration só aditiva, para o rollback do CD continuar funcionando); sai numa limpeza futura.
- **Acesso às lojas**: `loja_autorizada` aceita a sessão do admin (ativo, conferido no banco a cada requisição) **só em GET**;
  uma segunda dependência, `loja_autorizada_admin_altera`, aceita também escrita e é declarada nos routers que o PRD libera
  (configurações, ERP, follow-up, onboarding, perfil, estoque/fotos/importação, vendedores, simulador). Conversas/kanban
  (`painel`), WhatsApp e métricas ficam só leitura. A regra de decisão é uma função pura com teste.
- **Operação**: rotas `/admin/lojas/...` reaproveitam os casos de uso dos comandos (`CasosLiberacao`, `CriarLojaComLogin`,
  `RedefinirSenha`, `CasosPerfilEquipe`), agora também por `loja_id`.
- **Painel**: a sessão do admin tem a **loja escolhida** (lembrada no navegador), seletor no topo, faixa "Vendo como admin",
  menu próprio e as ações de escrita de conversas, kanban e WhatsApp escondidas. Tela nova `/lojas`.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `decidir_acesso_loja(...)`: regra pura de quem acessa a rota de loja | `backend/app/domain/acesso.py` |
| application | `Usuario`/`Identidade`/`DadosSessao`/`SessaoAtual` com `loja_id: UUID \| None` e `admin: bool`; `ConferirAdmin`, `GerirAdmins`; `CasosLiberacao` por `loja_id`; `CasosPerfilEquipe` reaproveitado | `backend/app/application/auth/{modelos,portas,casos_de_uso,admin,memoria}.py`, `backend/app/application/onboarding/casos_de_uso.py` |
| adapters / infra | migration 0017; `UsuarioRow.admin`; join externo; sessão com `loja_id` nulo; `admin_autorizada`, `loja_autorizada`, `loja_autorizada_admin_altera`; router `/admin` (lojas e operação); `/admin/qualidade`; `scripts/admin.py` | `backend/migrations/versions/0017_admin_geral.py`, `backend/app/adapters/outbound/{db/models,auth/usuarios,auth/sessoes}.py`, `backend/app/infra/dependencias.py`, `backend/app/adapters/inbound/http/{admin,admin_operacao,qualidade,...}.py`, `backend/scripts/admin.py` |
| frontend | sessão do admin (loja escolhida), seletor, faixa, menu, guarda de rota, modo só leitura em conversas/kanban/WhatsApp; tela `/lojas` | `frontend/src/lib/sessao/`, `frontend/src/components/layout/`, `frontend/src/features/{inbox,kanban,onboarding,lojas}/`, `frontend/src/app/lojas/` |
| agente / prompt | nada muda | — |

## Contratos

### Auth e sessão (T1)
```python
# application/auth/modelos.py
@dataclass(frozen=True)
class Usuario:
    id: UUID
    loja_id: UUID | None          # None = admin geral
    loja_nome: str | None
    email: str
    senha_hash: str
    senha_provisoria: bool
    ativo: bool
    ultimo_login_em: datetime | None = None
    situacao_agente: SituacaoAgente | None = SituacaoAgente.LIBERADO   # None para o admin
    admin: bool = False           # substitui `equipe`

@dataclass(frozen=True)
class Identidade:                 # GET /auth/eu e POST /auth/login
    loja_id: UUID | None
    loja_nome: str | None
    email: str
    senha_provisoria: bool
    situacao_agente: SituacaoAgente | None
    admin: bool = False

DadosSessao(usuario_id: UUID, loja_id: UUID | None)       # Redis: {"usuario_id", "loja_id": null}
SessaoAtual(usuario_id: UUID, loja_id: UUID | None, token: str)

class AdminNaoAutorizado(Exception): ...   # substitui EquipeNaoAutorizada; 403, caminho "admin"

# application/auth/portas.py — RepositorioUsuarios ganha (e perde definir_equipe/listar_equipe):
async def criar_admin(self, email: str, senha_hash: str) -> Usuario: ...   # senha_provisoria=True
async def listar_admins(self) -> list[Usuario]: ...
async def definir_ativo(self, usuario_id: UUID, ativo: bool) -> None: ...

# application/auth/admin.py (substitui equipe.py)
class ConferirAdmin:      # __call__(usuario_id) -> None; inexistente, inativo ou não admin -> AdminNaoAutorizado
class GerirAdmins:        # criar(email) -> ContaAdmin(usuario, senha); listar(); desativar(email) (encerra as sessões); reativar(email)
                          # EmailJaCadastrado, UsuarioNaoEncontrado; desativar/reativar recusam login de loja (UsuarioNaoEncontrado)
```
- `POST /auth/login` e `GET /auth/eu` → `IdentidadeSchema {loja_id: uuid|null, loja_nome: str|null, email, senha_provisoria,
  situacao_agente: enum|null, admin: bool}` (o campo `equipe` sai).
- `admin_autorizada` (infra/dependencias.py): sem sessão 401; `ConferirAdmin` no banco a cada requisição → 403.
- `GET /admin/lojas` (router `admin`, `Depends(admin_autorizada)`) →
  `[{id, nome, email_dono: str|null, situacao: SituacaoAgente, enviado_em: datetime|null, perfil_em_analise: bool}]`, por nome.
- Qualidade: prefixo `/equipe/qualidade` → `/admin/qualidade` (mesmas rotas e corpos).

### Acesso às rotas de loja (T2)
```python
# domain/acesso.py
class Escrita(StrEnum):
    SO_LOJA = "so_loja"            # painel (conversas/kanban), whatsapp, metricas
    ADMIN_ALTERA = "admin_altera"  # config, ERP, follow-up, onboarding, perfil, estoque, vendedores, simulador

def decidir_acesso_loja(*, loja_da_url: UUID, loja_da_sessao: UUID | None, admin_ativo: bool,
                        metodo: str, escrita: Escrita) -> bool:
    """Dono da loja: só a própria. Admin (sessão sem loja e admin ativo): GET/HEAD sempre; escrita só em ADMIN_ALTERA."""
```
- `loja_autorizada` (escrita `SO_LOJA`) e `loja_autorizada_admin_altera` (escrita `ADMIN_ALTERA`). A conferência do admin no
  banco só acontece quando a sessão não tem loja (a sessão do lojista continua sem ida ao banco). Recusa → `LojaNaoAutorizada` (403).
- Routers com `loja_autorizada_admin_altera`: `config`, `conexao_erp`, `followup`, `onboarding`, `fotos`, `importacao.router_loja`,
  `perfil_atendimento`, `simulador`, `webchat`, `vendedores_erp`. Com `loja_autorizada`: `painel`, `whatsapp.router_loja`, `metricas`.
- A varredura `tests/unit/test_rotas_protegidas.py` ganha: (a) sessão de admin → GET de toda rota de loja passa da autorização;
  (b) lista fechada das rotas de escrita liberadas ao admin: qualquer outra rota de escrita com `{loja_id}` responde 403 ao admin
  (rota nova nasce fechada para o admin).

### Operação (T3) — router `admin_operacao`, `Depends(admin_autorizada)`; o parâmetro do caminho é `{id}` (não `{loja_id}`)
| Rota | Corpo | Resposta | Erros |
|---|---|---|---|
| `POST /admin/lojas` | `{nome, email}` | 201 `{loja_id, email, senha_provisoria}` | 409 `email_ja_cadastrado`; 422 |
| `POST /admin/lojas/{id}/liberar` | `{forcar: bool = false}` | `{situacao}` | 404; 409 `sem_envio` (sem onboarding e sem `forcar`); 409 `transicao_invalida` |
| `POST /admin/lojas/{id}/suspender` | — | `{situacao}` | 404; 409 `transicao_invalida` |
| `POST /admin/lojas/{id}/redefinir-senha` | — | `{email, senha_provisoria}` | 404 (loja sem dono) |
| `GET /admin/lojas/{id}/perfil` | — | `{em_analise: {versao, tentativas, falha, testado} \| null, vigente_versao: int\|null}` | 404 |
| `POST /admin/lojas/{id}/perfil/aprovar` | `{forcar: bool = false}` | `{versao, situacao}` | 404 `sem_versao_em_analise`; 409 `aprovacao_bloqueada`; 409 `transicao_invalida` |
| `POST /admin/lojas/{id}/perfil/recusar` | `{motivo}` (1–500) | `{versao, situacao}` | 404; 409; 422 motivo vazio |
- `CasosLiberacao` ganha `liberar_loja(loja_id, *, forcar)` e `suspender_loja(loja_id)` (as versões por e-mail continuam para o comando).
- Senhas provisórias só aparecem na resposta; nunca em log.

### Frontend (T4)
```ts
// lib/sessao
export type Sessao = {
  lojaId: string            // lojista: a loja dele; admin: a loja escolhida ("" se nenhuma)
  lojaNome: string
  email: string
  senhaProvisoria: boolean
  situacaoAgente: SituacaoAgente   // admin: a da loja escolhida
  admin: boolean
  /** Admin: escolhe/sai da loja (localStorage `admin.loja`); lojista: não faz nada. */
  escolherLoja: (lojaId: string | null) => void
  lojasDoAdmin: LojaAdmin[]        // GET /admin/lojas (vazio para o lojista)
  recarregarLojas: () => Promise<void>
  definirIdentidade, recarregarIdentidade, sair
}
```
- Menu: `itensDoMenu({ admin, temLoja })`: lojista = menu de hoje sem Qualidade; admin sem loja = Lojas + Qualidade;
  admin com loja = Lojas + Qualidade + menu da loja (sem Onboarding).
- Guarda: admin sem loja em rota de loja → `/lojas?aviso=escolha-loja`; `/` → admin `/lojas`, lojista como hoje; loja lembrada que
  não está mais em `lojasDoAdmin` → apaga a escolha.
- `podeAgir` (lojista = true, admin = false) esconde: caixa de resposta, assumir, devolver e resetar (inbox), arrastar card
  (kanban), botão conectar/QR (WhatsApp).

## Dados e migrations
`0017_admin_geral` (dono: T1), **só aditiva**:
- `usuarios.loja_id` → `NULL` permitido; `usuarios.admin BOOLEAN NOT NULL DEFAULT false`;
- CHECK `ck_usuarios_admin_sem_loja`: `(admin AND loja_id IS NULL) OR (NOT admin AND loja_id IS NOT NULL)`;
- `usuarios.equipe` continua no banco, sem uso no código (o modelo a mantém mapeada só para bater com o banco).
- Downgrade: apaga os usuários admin, remove CHECK e coluna, volta `loja_id NOT NULL`.
- Rollback do CD para um release anterior: o código antigo continua lendo `equipe` e não enxerga o admin (join interno) — o
  admin só não entra; nada quebra para as lojas.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Comando cria admin sem loja, senha uma vez; listar e desativar | `tests/unit/scripts/test_admin.py`, `tests/unit/application/auth/test_admin.py`, `tests/integration/test_admin_sql.py` | unit / integration |
| Admin entra, troca a senha e cai em Lojas com Lojas e Qualidade no menu | `tests/unit/adapters/test_auth_api.py::test_login_admin_sem_loja`, `tests/integration/test_migration_0017.py`, `frontend/src/lib/sessao/sessao.test.tsx`, `components/layout/nav-items.test.ts`, `app/page.test.tsx` | unit / integration / componente |
| Seletor: admin vê a Loja A com a faixa | `components/layout/seletor-loja.test.tsx`, `faixa-admin.test.tsx`, `sessao.test.tsx` | componente |
| Conversas/kanban/WhatsApp só leitura (tela e servidor) | `tests/unit/domain/test_acesso.py`, `tests/unit/test_rotas_protegidas.py::test_admin_*`, `features/inbox/*.test.tsx`, `features/kanban/*.test.tsx`, `features/onboarding/passo-whatsapp.test.tsx` | unit / componente |
| Admin altera configuração/perfil/onboarding/estoque/simulador | `tests/unit/test_rotas_protegidas.py::test_admin_escrita_liberada` | unit |
| Liberar, suspender, criar loja, redefinir senha | `tests/unit/adapters/test_admin_operacao_api.py`, `tests/unit/application/onboarding/test_liberacao_por_loja.py`, `features/lojas/__tests__/*.test.tsx` | unit / componente |
| Perfil em análise: aprovar/recusar | `tests/unit/adapters/test_admin_operacao_api.py::test_perfil_*`, `features/lojas/__tests__/perfil.test.tsx` | unit / componente |
| Login de loja (inclusive com `equipe` antiga) barrado em `/admin/*` e outras lojas | `tests/unit/test_rotas_admin.py`, `tests/unit/test_rotas_protegidas.py`, `tests/integration/test_migration_0017.py` | unit / integration |
| Admin desativado perde o acesso | `tests/unit/application/auth/test_admin.py::test_desativado`, `tests/unit/test_rotas_admin.py` | unit |
| Admin sem loja em rota de loja volta para Lojas | `lib/sessao/sessao.test.tsx` | componente |
| Nenhum teste chama LLM/API paga | fakes de sempre; simulador nos testes usa `FakeLLM` | — |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Admin sem loja: migration, sessão, login, `/admin` e `scripts/admin.py` (substitui a marca equipe) | 1 | — | migration 0017; `models.py`; `application/auth/{modelos,portas,casos_de_uso,memoria,admin}.py` (remove `equipe.py`); `adapters/outbound/auth/{usuarios,sessoes,equipe→admin}.py`; `http/{auth,equipe→admin,qualidade,erros}.py`; `main.py`; `infra/dependencias.py`; `scripts/admin.py` (remove `equipe.py`); testes de auth/equipe; `openapi.json` + cliente TS; ajuste mecânico do frontend (`equipe`→`admin`, `/equipe`→`/admin`) em `lib/sessao`, `nav-items`, `app-shell`, `trocar-senha-form`, `features/qualidade` | #285 |
| T2 | Admin nas rotas de loja: vê tudo, altera só o liberado | 2 | T1 | `domain/acesso.py`; `infra/dependencias.py`; routers de loja (só a linha do `dependencies=`); `tests/unit/test_rotas_protegidas.py`; `tests/unit/domain/test_acesso.py` | #286 |
| T3 | Operação das lojas pela API (`/admin/lojas/...`) | 2 | T1 | `http/admin_operacao.py` (+ schemas); `main.py`; `application/onboarding/casos_de_uso.py`; testes; `openapi.json` + cliente TS | #287 |
| T4 | Painel do admin: loja escolhida, seletor, faixa, menu e modo só leitura | 2 | T1 | `lib/sessao/*`; `components/layout/{app-shell,nav-items,seletor-loja,faixa-admin}*`; `app/page.tsx`; `features/auth/trocar-senha-form*`; `features/inbox/{conversa,inbox,painel-ficha}*`; `features/kanban/kanban-board*`; `features/onboarding/passo-whatsapp*` | #288 |
| T5 | Tela Lojas: lista e ações de operação | 3 | T3, T4 | `frontend/src/app/lojas/`; `frontend/src/features/lojas/` | #289 |

**Arquivos compartilhados e dono por onda:** migrations: T1 · `openapi.json` + cliente TS: T1 (onda 1), T3 (onda 2) ·
`main.py`: T1 (onda 1), T3 (onda 2) · `infra/dependencias.py`: T1 (onda 1), T2 (onda 2; T3 monta os casos de uso no próprio router
com os getters que já existem) · `pyproject.toml`/`uv.lock`: ninguém.

## Riscos e decisões
- **Admin vê dados de todas as lojas** (inclusive conversas de clientes) → só leitura onde há cliente; conferência no banco a cada
  requisição; desativar derruba na hora. Sem auditoria por decisão do dono (PRD).
- **Rota nova de escrita aberta ao admin por engano** → a varredura usa lista fechada: escrita nova nasce recusada ao admin.
- **Esconder botão não protege** → o servidor recusa (T2); a tela só evita o clique (T4).
- **Rollback do CD** → migration só aditiva; `equipe` fica no banco. Sessão de admin aberta durante um rollback dá 401 e pede login.
- **Admin enviando perfil gasta o teste pago da loja** → mesmo limite de 3 por dia; não muda o teto.
- Decisão: a coluna `admin` em vez de reaproveitar `equipe` — motivo: o significado mudou (sem loja) e o CHECK de consistência
  ficaria estranho com o nome antigo; a limpeza de `equipe` vira dívida registrada.
- Decisão: caminho `/admin/lojas/{id}` (e não `{loja_id}`) — motivo: a varredura de rotas de loja trata todo `{loja_id}` como rota de lojista.

## Fora do escopo técnico
- Remover a coluna `usuarios.equipe` (limpeza futura, depois que nenhum release antigo precisar dela).
- Auditoria de acesso; criar admin pela tela; `--testar` perfil pela tela.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-07 | Rascunho inicial |
| 2026-12-07 | Onda 1 (#285): `adapters/outbound/auth/admin.py` não existe (o `LeitorLojasSql`, `LeitorLojas`, `LojaResumo` e `get_leitor_lojas` saíram: `GET /admin/lojas` usa `SituacaoLojas.listar()` + `CasosPerfilEquipe.listar_em_revisao()`, resposta `LojaAdminSchema`); `infra/dependencias.py` ganhou `get_situacao_lojas` e `get_casos_perfil_equipe` (a T3 reaproveita). No painel, `Sessao.situacaoAgente` nulo vira `"liberado"` e `lojaId`/`lojaNome` nulos viram `""` até a T4 |
| 2026-12-07 | Onda 2: (#286) `get_usuarios_da_autorizacao` (sessão do banco por função, devolvida antes do SSE) e `tests/conftest.py` libera também `loja_autorizada_admin_altera`; a varredura classifica toda escrita de loja em `ESCRITAS_DO_ADMIN` (25) ou `ESCRITAS_SO_DA_LOJA` (6). (#287) os erros de `/admin/lojas` trazem `codigo` ao lado de `erros`; `CasosLiberacao.email_do_dono(loja_id)`; `PerfilAdminSchema`. (#288) `usePodeAgir()` exportado em `lib/sessao` (no lugar de `podeAgir` no tipo `Sessao`); `ehRotaDeLoja` em `volta.ts` é a lista de prefixos de rota de loja; `card-lead.tsx` também ficou só leitura. O modelo mantém `usuarios.equipe` mapeada (sem uso) para bater com o banco. A #289 leva o admin direto a `/lojas` depois do login (`login-form`) |
| 2026-12-07 | Implementada na M26 (#285–#289) |
