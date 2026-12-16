# Tech-spec 046 — Logins da equipe da loja: gerente e vendedor

- **Status:** aprovado em 2026-12-15 · implementada em 2026-12-16
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-331)
- **Branch:** `task/046-logins-papeis`

## Resumo da solução
Cada login de loja (`usuarios` com `loja_id`) ganha um **papel**, `gerente` ou `vendedor`, e pode ficar ligado a um vendedor cadastrado (`usuarios.vendedor_id`). O login de hoje vira gerente.

A sessão passa a guardar o papel e o vendedor. Toda mudança de papel ou de acesso derruba as sessões abertas, então o que está na sessão está sempre em dia.

A autorização das rotas de loja passa a olhar o papel. **Por padrão a rota é só do gerente.** O vendedor entra só nas rotas de conversa (`/leads`, SSE, mídias e apontar erro) e só nas conversas que pode ver (regra de domínio `pode_ver_lead`).

Uma rota nova de gestão de acessos atende Ajustes. No painel:
- o menu e as guardas de rota seguem o papel;
- "Atendendo como" some e quem atende vem do login;
- Ajustes ganha o bloco **Equipe e acessos**.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Papel` (`gerente`, `vendedor`); `decidir_acesso_loja` recebe o papel e a `Area` da rota; `pode_ver_lead(papel, vendedor_do_login, dono, vendedor_do_lead)`; `pode_remover_gerente(gerentes_ativos, alvo)` | `backend/app/domain/acesso.py`, `backend/app/domain/equipe.py` (novo) |
| application | `DadosSessao`, `SessaoAtual` e `Identidade` com `papel`, `vendedor_id` e `nome`. `CasosAcessos` (listar, dar acesso, redefinir senha, tirar acesso, reativar) com a porta `RepositorioAcessos`. `CasosPainel` recebe o "quem pede" (`Solicitante`) para recortar, assumir em nome do login e criar o vendedor do gerente na primeira vez | `backend/app/application/auth/{modelos,casos_de_uso,acessos}.py`, `backend/app/application/painel/casos_de_uso.py` |
| adapters / infra | migration; `RepositorioAcessosSql`; dependências `loja_autorizada` (vira **só gerente**) e `loja_autorizada_equipe` (gerente e vendedor); filtro do SSE por visibilidade; rotas `/lojas/{id}/acessos`; `/auth/eu` com o papel | `backend/migrations/versions/0031_papeis.py`, `backend/app/adapters/outbound/auth/{usuarios,acessos}.py`, `backend/app/infra/dependencias.py`, `backend/app/adapters/inbound/http/{auth,acessos,painel,sse,midias,apontamentos}.py` |
| frontend | sessão com o papel; `NAV_ITEMS` por papel e guardas de rota (o vendedor abre só `/hoje` e `/conversas` e cai em Conversas); Inbox sem "Atendendo como"; bloco **Equipe e acessos** em Ajustes (vendedores com o estado do acesso e o botão Dar acesso; gerentes; senha provisória mostrada uma vez) | `frontend/src/lib/sessao/`, `frontend/src/components/layout/`, `frontend/src/features/inbox/`, `frontend/src/features/configuracoes/acessos*.tsx` |
| agente / prompt | nada | — |

## Contratos
```python
# domain/acesso.py
class Papel(StrEnum):
    GERENTE = "gerente"
    VENDEDOR = "vendedor"

class Area(StrEnum):
    GERENTE = "gerente"   # padrão: config, desempenho, onboarding, simulador, perfil, importação, ERP, IA, apontamentos (lista)
    EQUIPE = "equipe"     # gerente e vendedor: leads, SSE, mídias, fotos dos leads, POST de apontamento

def decidir_acesso_loja(*, loja_da_url, loja_da_sessao, papel: Papel | None, admin_ativo,
                        metodo, escrita: Escrita, area: Area) -> bool: ...
    # papel None numa sessão de loja = sessão antiga (antes da 0031) → tratada como GERENTE

def pode_ver_lead(*, papel: Papel, vendedor_do_login: UUID | None,
                  dono: str, vendedor_do_lead: UUID | None) -> bool:
    # gerente: sempre. vendedor: vendedor_do_lead == vendedor_do_login,
    # ou (dono == "ia" e vendedor_do_lead is None), ou (dono == "vendedor" e vendedor_do_lead is None)

# application/auth/modelos.py
@dataclass(frozen=True)
class DadosSessao:      usuario_id; loja_id; papel: Papel | None = None; vendedor_id: UUID | None = None
class SessaoAtual:      + papel, vendedor_id
class Identidade:       + papel: Papel | None; vendedor_id: UUID | None; nome: str | None

@dataclass(frozen=True)
class Solicitante:      # quem pede, nas rotas de conversa
    papel: Papel; usuario_id: UUID; vendedor_id: UUID | None; nome: str | None; admin: bool
```
- **`GET /auth/eu`**: ganha `papel` (`gerente` | `vendedor` | null no admin), `vendedor_id` e `nome`.
- **`POST /lojas/{id}/leads/{lead}/assumir`**: o corpo `vendedor_id` fica **opcional e é ignorado** numa sessão de loja. O vendedor assume como ele mesmo. O gerente assume pelo vendedor ligado ao login; se não houver, o servidor cria um vendedor com o nome do gerente (ou "Gerente"), `percentual = 0` e ligado ao login, e usa esse. O admin continua sem escrita.
- **Conversas para o vendedor**:
  - `GET /leads` devolve só as que `pode_ver_lead` permite;
  - `GET`, `POST` e `DELETE` numa conversa que ele não vê dão **404**;
  - `DELETE` (resetar) é só do gerente (403 para o vendedor);
  - `POST .../etapa` (mover no Quadro) vale para conversas que ele vê.
- **SSE** (`/lojas/{id}/eventos`) para o vendedor:
  - `MensagemNova` e `EtapaMudou` só de conversas que ele vê. O filtro consulta o lead uma vez por evento, com cache curto por `lead_id`, invalidado em `DonoMudou`;
  - `DonoMudou` e `LeadRemovido` passam sempre (não têm conteúdo), para a tela tirar ou trazer a conversa.
- **Acessos** (só gerente, e também o admin, `ADMIN_ALTERA`):
  - `GET /lojas/{id}/acessos` → `{acessos: [{usuario_id, email, papel, nome, vendedor_id, vendedor_nome, ativo, ultimo_login_em}]}`;
  - `POST /lojas/{id}/acessos` `{email, papel, vendedor_id?, nome?}` → `{acesso, senha_provisoria}`. Regras:
    - `vendedor` exige `vendedor_id` ativo da loja, ainda sem login;
    - `gerente` aceita `vendedor_id` opcional e `nome`;
    - e-mail de um login inativo **da mesma loja** reativa com senha nova;
    - e-mail de outra loja, ou já ativo: **409** "Este e-mail já tem acesso".
  - `POST /lojas/{id}/acessos/{usuario_id}/senha` → `{senha_provisoria}`; derruba as sessões.
  - `DELETE /lojas/{id}/acessos/{usuario_id}` → 204. Desativa o login e derruba as sessões. É **409** se for o último gerente ativo.
- **Remover um vendedor** em `PUT /config/vendedores` (que já desativa a linha) também desativa o login de papel `vendedor` ligado a ele. O login de gerente ligado não é tocado.

## Dados e migrations
Migration `0031_papeis` (**só aditiva**, para o rollback do CD rodar o código antigo):
- `usuarios.papel` `text` nulo com um só CHECK `papel IS NULL OR papel IN ('gerente','vendedor')` (sem amarrar ao `admin`: no rollback do CD o código antigo cria login de loja e admin sem papel). O backfill põe `'gerente'` em todo login de loja, e **papel nulo num login de loja vale gerente** na leitura (repositório, sessão e `/auth/eu`).
- `usuarios.vendedor_id` UUID nulo, FK `vendedores.id` `ON DELETE SET NULL`, com índice único parcial (`WHERE vendedor_id IS NOT NULL`): um login por vendedor.
- `usuarios.nome` `text` nulo.

O downgrade remove as três colunas.

As sessões antigas no Redis, sem `papel`, valem como gerente até expirar: é o que eram.

A spec 045 entrou antes na `main` com a `0030`; esta virou `0031` (`down_revision` = `0030`).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Loja antiga: o dono vira gerente | `tests/integration/test_migration_0031.py::test_login_de_loja_vira_gerente`; `test_acesso.py::test_sessao_sem_papel_vale_como_gerente` | integration / unit |
| Dar acesso mostra a senha provisória uma vez; 1º acesso troca a senha | `tests/integration/test_acessos_api.py::test_dar_acesso_vendedor_devolve_senha_provisoria`; `acessos.test.tsx` "mostra a senha uma vez" | integration / componente |
| E-mail já usado → "Este e-mail já tem acesso" | `test_acessos_api.py::test_email_de_outra_loja_409`; `test_acessos.py::test_email_ativo_recusa` | integration / unit |
| Vendedor: menu Hoje e Conversas; sem Ajustes, Desempenho, Minha loja ou Simulador (tela e API) | `app-shell.test.tsx` "vendedor vê só Hoje e Conversas"; `sessao.test.tsx` "vendedor em %s vai para /conversas sem mostrar a tela"; `tests/unit/test_rotas_protegidas.py::test_vendedor_so_entra_nas_rotas_de_equipe`; `test_acesso.py` (tabela papel × área × método) | componente / unit |
| Lista do vendedor: as dele, as da IA sem vendedor e as aguardando sem vendedor | `test_equipe.py` (tabela do `pode_ver_lead`); `tests/integration/test_painel_papeis.py::test_listar_recorta_para_o_vendedor` | unit / integration |
| Conversa de outro vendedor pela API → 404 | `test_painel_papeis.py::test_detalhe_de_outro_vendedor_404` (e assumir, mensagens) | integration |
| O vendedor assume sem "Atendendo como" | `test_painel_papeis.py::test_vendedor_assume_como_ele_mesmo`; `inbox.test.tsx` "sem Atendendo como; Assumir usa o login" | integration / componente |
| Gerente fora da lista assume: "Carlos (gerente)", fora do rodízio | `test_casos_painel.py::test_gerente_sem_vendedor_ganha_vendedor_com_zero_por_cento`; `test_distribuicao.py` (0% não entra, já existe) | unit |
| Tirar o acesso → a próxima chamada leva ao login | `test_acessos_api.py::test_tirar_acesso_derruba_sessoes` | integration |
| Último gerente não sai | `test_equipe.py::test_nao_remove_ultimo_gerente`; `test_acessos_api.py::test_ultimo_gerente_409` | unit / integration |
| Hoje do vendedor só com o dele | (Hoje lê `/leads`, já recortado pelo servidor) `test_painel_papeis.py::test_listar_recorta_para_o_vendedor` | componente / integration |
| SSE sem conteúdo de conversa alheia | `tests/unit/test_filtro_sse.py::test_vendedor_nao_recebe_mensagem_de_lead_alheio` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Papéis: migration, domínio de acesso, sessão, `/auth/eu` e classificação das rotas | 1 | — | `backend/migrations/versions/0031_papeis.py`, `backend/app/domain/{acesso,equipe}.py`, `backend/app/application/auth/{modelos,casos_de_uso}.py`, `backend/app/adapters/outbound/auth/{usuarios,sessoes}.py`, `backend/app/adapters/outbound/db/models.py`, `backend/app/infra/dependencias.py`, `backend/app/adapters/inbound/http/auth.py`, os `APIRouter` de loja (só a dependência: `loja_autorizada` → `loja_autorizada_equipe` em `painel` (inclui o SSE) e no POST de `apontamentos`; `fotos` é do estoque e fica só do gerente; `/midias/{nome}` não tem `loja_id` e não muda), `backend/tests/unit/test_rotas_protegidas.py`, `backend/app/application/auth/contas.py` + `backend/scripts/criar_loja.py` (login nasce gerente), `openapi.json` + cliente TS (`/auth/eu`, `assumir` com `vendedor_id` opcional) | EQ-333 |
| T2 | Gestão de acessos: casos de uso, rotas `/acessos` e remoção do vendedor desativando o login | 2 | T1 | `backend/app/application/auth/acessos.py`, `backend/app/adapters/outbound/auth/acessos.py`, `backend/app/adapters/inbound/http/acessos.py` (+ schemas), `backend/app/application/config/vendedores*.py` (só o gancho de desativar), `main.py` (incluir o router), `openapi.json` + cliente TS | EQ-334 |
| T3 | Conversas por papel: recorte, 404, assumir pelo login, vendedor do gerente, filtro do SSE | 2 | T1 | `backend/app/application/painel/casos_de_uso.py`, `backend/app/adapters/inbound/http/painel.py`, `backend/app/adapters/inbound/http/sse.py`, `backend/app/adapters/outbound/db/painel*.py`, `backend/app/application/handoff.py` (se o assumir pedir) | EQ-335 |
| T4 | Painel por papel: sessão, menu, guardas de rota e Inbox sem "Atendendo como" | 3 | T1, T3 | `frontend/src/lib/sessao/`, `frontend/src/components/layout/{nav-items,app-shell,...}`, `frontend/src/features/inbox/{inbox,conversa,use-inbox,vendedor-atual}.ts(x)` (`vendedor-atual` sai), `frontend/src/features/hoje/` (se precisar) | EQ-336 |
| T5 | Ajustes: bloco "Equipe e acessos" | 3 | T2 | `frontend/src/features/configuracoes/{acessos,use-acessos}.ts(x)` (novos), `frontend/src/features/configuracoes/{configuracoes,resumos,use-resumos}.ts(x)` (o bloco na grade) | EQ-337 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: nenhum (sem dependência nova).
- Migrations: T1.
- `openapi.json` + cliente TS: T1 na onda 1 e T2 na onda 2. A T3 não muda schemas.
- Frontend: só na onda 3, com arquivos separados entre T4 e T5.

## Riscos e decisões
- **Rota de loja nasce só do gerente** — motivo: o padrão fechado é o mais seguro. O teste de varredura obriga cada rota a declarar `loja_autorizada` (gerente) ou `loja_autorizada_equipe`, e lista as de equipe. Uma rota nova não fica aberta ao vendedor por engano.
- **Papel na sessão, não lido do banco a cada requisição** — motivo: toda mudança de papel ou de acesso derruba as sessões, como já faz a troca de senha. Evita uma consulta por requisição. Sessão antiga sem papel = gerente.
- **Gerente que assume ganha um vendedor com 0%** — motivo: a conversa, o "dono", o Quadro e a distribuição já giram em torno de `vendedores`. Um vendedor com 0% fica fora do rodízio (regra que já existe) e aparece em Vendedores, onde o gerente pode pôr percentual se também vende. Isso evita uma segunda forma de "dono".
- **404, não 403, para conversa alheia** — motivo: não revelar ao vendedor que a conversa existe.
- **SSE com uma consulta por evento** → cache por `lead_id` com validade curta (30 s), invalidado em `DonoMudou`. Só a sessão de vendedor paga a consulta; o gerente recebe tudo como hoje.
- **Admin geral** não muda: continua `loja_autorizada` com leitura. No bloco de acessos ele também pode agir (`ADMIN_ALTERA`), para ajudar a loja.
- **"Ajustes > Vendedores" do PRD** vira o bloco **Equipe e acessos** na grade de Ajustes. Os vendedores em si continuam sendo editados em Minha loja > Vendedores; o bloco lista os vendedores com o estado do acesso e os gerentes.
- **Migration renumerada para 0031** (a 045 entrou antes com a 0030) → ver "Dados e migrations".

## Fora do escopo técnico
- Mudanças de experiência da Lista (ordem, Nova, contador, avisos, celular): spec 047.
- Papéis configuráveis, auditoria e recuperação da senha por e-mail.
- Os scripts `criar_loja.py` e `redefinir_senha.py` mudam só no necessário: o login criado nasce `gerente`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-16 | Na implementação: CHECK do papel só de valores (rollback do CD), papel nulo = gerente; `fotos` (estoque) e `midias` (sem loja) fora da área de equipe; a lista `GET /apontamentos` também é de equipe, com recorte pelo `pode_ver_lead` (404 sem `conversa_id`), e o vendedor não edita nem retira apontamento; o vendedor não vê "Testar a IA"; migration renumerada para 0031 (a 045 entrou antes) |
