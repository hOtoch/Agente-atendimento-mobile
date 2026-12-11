# Tech-spec 025 — Chave do Mercado Phone por loja

- **Status:** aprovado em 2026-12-11
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M36 — Chave do Mercado Phone por loja`
- **Branch:** `milestone/m36-chave-erp-por-loja`

## Resumo da solução
A credencial do Mercado Phone sai do `.env` e passa a ser guardada **por loja**, numa tabela nova (`credencial_erp`, migration `0020`), criptografada com Fernet (`cryptography`). A chave mestra fica em `CHAVE_MESTRA_SEGREDOS` no `.env`.

- O domínio reconhece o que foi colado: link MCP, token `mpl_` ou chave `mpk_` (`interpretar_credencial`).
- O cliente MCP manda o token `mpl_` na query `key` (como hoje) e a chave `mpk_` no header `X-API-Key`, na URL sem a barra final (formato da documentação).
- O cliente por processo (`lru_cache`) vira uma **fábrica por loja**. Ela lê a credencial da loja a cada uso e reaproveita o cliente enquanto a credencial for a mesma (cache por loja + hash da credencial). Trocar a chave vale na próxima chamada, sem reiniciar nada.
- Sincronização, testar, conferência ao vivo, vendedores e pedido do handoff pedem o cliente **da loja**.
- **Testar** passa a listar as unidades da chave (`list_my_stores`) e não exige mais a conexão salva, só a chave.
- Chave recusada pelo Mercado Phone vira `ultimo_status = "chave_recusada"`, com o estoque mantido.
- `MERCADOPHONE_API_KEY` sai das settings. Só o comando `migrar_chave_erp.py` (uma vez, na VPS) lê essa variável, para copiar a chave para as lojas que já têm conexão.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `CredencialMercadoPhone` (tipo `token_link` ou `chave`, valor; `repr` mascarado), `interpretar_credencial(texto)`, `CredencialInvalida`; `UnidadeErp` (T2) | `backend/app/domain/credencial_erp.py` (novo), `backend/app/domain/conexao_erp.py` |
| application | Portas `CofreSegredos`, `RepositorioCredencialErp`, `FontesErpPorLoja`; casos `GerenciarCredencialErp` (salvar, remover, estado); `SincronizarEstoqueErp` passa a usar `FontesErpPorLoja` (testar com unidades, `chave_recusada`) | `application/config/credencial_erp.py` (novo), `application/estoque_erp.py` |
| adapters | `CofreFernet`; `RepositorioCredencialErpSql`; cliente MCP com credencial tipada; `FonteEstoqueMercadoPhone.listar_unidades()`; conferência e pedido com o cliente por loja; rotas da chave, testar com unidades | `adapters/outbound/cripto/fernet.py` (novo), `adapters/outbound/db/{credencial_erp.py (novo), models.py}`, `adapters/outbound/mercadophone/{cliente,fonte,conferencia,pedido}.py`, `adapters/inbound/http/{conexao_erp,schemas_conexao_erp}.py` |
| infra | `ClientesMercadoPhonePorLoja` (fábrica com cache), `FontesErpMercadoPhone`, composição e dependências por loja, settings (`CHAVE_MESTRA_SEGREDOS` entra, `MERCADOPHONE_API_KEY` sai) | `infra/mercadophone.py`, `infra/composicao.py`, `infra/dependencias.py`, `infra/settings.py` |
| scripts | `migrar_chave_erp.py` (novo); smoke com `--email` | `backend/scripts/{migrar_chave_erp,mercadophone_smoke}.py` |
| frontend | Campo da chave (só escrita), "Chave configurada", Trocar e Remover, unidade em lista a partir do Testar, aviso de chave recusada | `frontend/src/features/configuracoes/erp-config.tsx` (+ teste), `lib/api/*` gerado |
| agente / prompt | Nada muda | — |

## Contratos
Criados na onda 1 (T1 e T2), consumidos nas ondas 2 e 3.

```python
# domain/credencial_erp.py (T1); UnidadeErp fica em domain/conexao_erp.py (T2)
class TipoCredencial(StrEnum):
    TOKEN_LINK = "token_link"   # mpl_..., vai na query `key`
    CHAVE = "chave"             # mpk_..., vai no header X-API-Key

@dataclass(frozen=True, slots=True)
class CredencialMercadoPhone:
    tipo: TipoCredencial
    valor: str                  # nunca aparece em repr/str (mostra "mpl_****")
    def mascarada(self) -> str: ...

class CredencialInvalida(ValueError): ...  # mensagem para o painel

def interpretar_credencial(texto: str) -> CredencialMercadoPhone:
    """Aceita o link MCP (qualquer URL de platform.mercadophone.tech com ?key=mpl_...),
    `mpl_...` ou `mpk_...`, com espaços nas pontas. Corpo do token: [A-Za-z0-9_-], 8 a 256.
    Outro host, outro prefixo, vazio ou texto qualquer -> CredencialInvalida."""

@dataclass(frozen=True, slots=True)
class UnidadeErp:                        # domain/conexao_erp.py (T2)
    system_unit_id: int
    nome: str                   # "Unidade <id>" quando o ERP não manda nome

# application/config/credencial_erp.py (T1: portas e erros; T3: casos de uso)
class CofreSegredos(Protocol):
    def cifrar(self, texto: str) -> bytes: ...
    def decifrar(self, dado: bytes) -> str: ...    # CredencialIlegivel se não abre

class CofreIndisponivel(Exception): ...            # sem chave mestra no servidor
class CredencialIlegivel(Exception): ...           # chave mestra mudou ou dado corrompido

@dataclass(frozen=True, slots=True)
class EstadoCredencial:
    configurada: bool
    tipo: TipoCredencial | None
    atualizada_em: datetime | None

class RepositorioCredencialErp(Protocol):          # só flush; quem comita é o chamador
    async def obter(self, loja_id: UUID) -> CredencialMercadoPhone | None: ...  # decifra
    async def estado(self, loja_id: UUID) -> EstadoCredencial: ...              # sem decifrar
    async def salvar(self, loja_id: UUID, credencial: CredencialMercadoPhone) -> None: ...
    async def remover(self, loja_id: UUID) -> None: ...

# application/estoque_erp.py (T2 acrescenta só os contratos; T3 usa)
STATUS_CHAVE_RECUSADA = "chave_recusada"

class FontesErpPorLoja(Protocol):
    async def para_loja(self, loja_id: UUID) -> FonteEstoqueErp | None: ...  # None = sem chave

class FonteEstoqueErp(Protocol):                   # ganha listar_unidades (T2: porta e adaptador)
    async def listar_unidades(self) -> list[UnidadeErp]: ...
    # ler_unidade, ler, unidade_existe: sem mudança

class ErpChaveRecusada(EstoqueIndisponivel): ...   # o adaptador levanta com invalid_key / 401
```

Cliente MCP (T2):
```python
class ClienteMercadoPhone:
    def __init__(self, cliente: httpx.AsyncClient, url: str = URL_PADRAO,
                 chave: str | None = None, *, via_header: bool = False, ...): ...
# via_header=True: header X-API-Key, URL sem a barra final; chave nunca vai na query.
# A máscara cobre os dois casos (query e header).
ProvedorCliente = Callable[[UUID], Awaitable[ClienteMercadoPhone | None]]  # conferência e pedido
```

Endpoints (T3), todos com `loja_autorizada_admin_altera` (dono e admin geral):
- `GET /lojas/{loja_id}/config/erp`: `ConexaoErpSaida` ganha `chave_configurada: bool` e `chave_atualizada_em: datetime | null`. Nunca traz a chave.
- `PUT /lojas/{loja_id}/config/erp/chave`, corpo `{ "chave": str }` (1 a 2.000 caracteres), resposta `{ "configurada": true, "atualizada_em": ... }`. Erros:
  - 422 com `codigo: "credencial_invalida"` e a mensagem "Cole o link MCP ou a chave que o Mercado Phone mostrou";
  - 409 com `codigo: "cofre_indisponivel"`.
- `DELETE /lojas/{loja_id}/config/erp/chave`: 204 (idempotente). A conexão e o estoque ficam.
- `POST /lojas/{loja_id}/config/erp/testar`: **não exige mais a conexão salva**, só a chave. Resposta: `{ ok, mensagem, codigo, unidades: [{system_unit_id, nome}], unidade_salva_presente: bool | null }`. Valores de `codigo`:
  - `null`: ok;
  - `sem_chave`: 409;
  - `chave_recusada`: 200 com `ok=false`;
  - `erp_indisponivel`: 200 com `ok=false`;
  - `sem_unidades`: 200 com `ok=false`;
  - `unidade_ausente`: 200 com `ok=false` e a lista das unidades.
- `POST /lojas/{loja_id}/config/erp/sincronizar`: igual; sem chave, 409 `sem_chave`.
- `POST /lojas/{loja_id}/vendedores/importar-erp`: usa a chave da loja; sem chave, 409 `sem_chave` (a mensagem atual "não configurada no servidor" vira "Cole a chave do Mercado Phone em Ajustes").

Estado: `conexao_erp.ultimo_status` aceita um valor novo, `chave_recusada` (a coluna é varchar livre, sem CHECK).

## Dados e migrations
Migration `0020_credencial_erp.py` (T1) cria a tabela `credencial_erp`:

| Campo | Tipo | Nulo? | Observação |
|---|---|---|---|
| `loja_id` | uuid | não | PK; FK para `lojas` com CASCADE |
| `provedor` | varchar(32) | não | padrão `mercadophone`; CHECK igual ao de `conexao_erp` |
| `tipo` | varchar(16) | não | CHECK `token_link` ou `chave` |
| `valor_cifrado` | bytea | não | token Fernet |
| `atualizada_em` | timestamptz | não | `now()` |

- Fica separada de `conexao_erp` porque a chave chega **antes** da unidade (o dono cola, testa e só então escolhe a unidade), e a conexão exige `system_unit_id`. Assim a credencial também nunca entra na dataclass `ConexaoErp`.
- Downgrade: `DROP TABLE`.
- Nenhum dado existente muda. A chave das lojas atuais entra pelo comando de transição (T4), não pela migration: a migration não deve depender do `.env`.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Colar o link e salvar mostra "configurada", e a API nunca traz a chave | `tests/unit/adapters/test_conexao_erp_api.py::test_put_chave_e_get_nao_devolvem_a_chave` | unit |
| `mpk_`, `mpl_` e o link são aceitos; texto qualquer é recusado sem gravar | `tests/unit/domain/test_credencial_erp.py` (tabela de exemplos do PRD), `test_conexao_erp_api.py::test_put_chave_invalida_422_sem_gravar` | unit |
| A chave fica criptografada no banco | `tests/integration/test_credencial_erp_sql.py::test_coluna_nao_contem_o_texto_colado` | integration |
| Testar lista as unidades pelo nome | `tests/unit/application/test_estoque_erp.py::test_testar_lista_unidades`, `frontend/.../erp-config.test.tsx` (lista e escolha automática com uma só) | unit / componente |
| Duas lojas com chaves diferentes usam a própria chave | `tests/unit/infra/test_clientes_mercadophone_por_loja.py::test_cada_loja_usa_a_sua_chave`, `test_estoque_erp.py::test_vencidas_usam_fonte_da_loja` | unit |
| Chave revogada mantém o estoque, avisa e tenta de novo | `test_estoque_erp.py::test_chave_recusada_mantem_estoque_e_status`, `test_mercadophone_cliente.py::test_401_invalid_key_vira_erp_chave_recusada` | unit |
| Chave trocada vale sem reiniciar | `test_clientes_mercadophone_por_loja.py::test_troca_de_chave_gera_cliente_novo` | unit |
| Loja sem chave: a IA usa o estoque salvo | `tests/unit/adapters/test_mercadophone_conferencia.py::test_sem_chave_nao_conferido` | unit |
| Conferência, vendedores e pedido usam a chave da loja | `test_mercadophone_conferencia.py::test_usa_cliente_da_loja`, `test_mercadophone_pedido.py::test_usa_cliente_da_loja_da_conexao`, `test_conexao_erp_api.py::test_importar_vendedores_sem_chave_409` | unit |
| O comando de transição copia, é idempotente e não sobrescreve | `tests/integration/test_migrar_chave_erp.py` | integration |
| Nada depende de `MERCADOPHONE_API_KEY` | `tests/unit/infra/test_settings.py::test_sem_mercadophone_api_key` e uma varredura em `app/` (grep do nome) | unit |
| Smoke por `--email` sem imprimir a chave | `tests/unit/scripts/test_mercadophone_smoke.py::test_email_usa_chave_da_loja_e_nao_imprime` | unit |
| Admin troca, outro dono não | `test_conexao_erp_api.py` com `autenticacao_real` + a varredura `test_rotas_protegidas.py` | unit |
| Chave mascarada em log e erro (query e header) | `test_mercadophone_cliente.py::test_mascara_chave_no_header_e_na_query` | unit |
| Sem chave mestra: salvar recusa e nada é gravado em claro | `tests/unit/adapters/test_cofre_fernet.py`, `test_conexao_erp_api.py::test_put_chave_sem_cofre_409` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Guarda da chave: domínio da credencial, portas do cofre e do repositório, cofre Fernet, tabela `credencial_erp` e repositório | 1 | — | `domain/credencial_erp.py`, `application/config/credencial_erp.py` (portas e erros), `adapters/outbound/cripto/`, `adapters/outbound/db/{credencial_erp.py,models.py}`, `migrations/versions/0020_credencial_erp.py`, `infra/settings.py` (`chave_mestra_segredos`), `pyproject.toml`/`uv.lock` (`cryptography`), `.env.example`, testes correspondentes | #419 |
| T2 | Cliente MCP com credencial tipada e adaptadores por loja: contratos de `estoque_erp.py` (`FontesErpPorLoja`, `listar_unidades`, `ErpChaveRecusada`, `STATUS_CHAVE_RECUSADA`), `UnidadeErp`, header `X-API-Key` para `mpk_`, máscara, conferência e pedido com `ProvedorCliente`, ponte temporária na composição | 1 | — | `domain/conexao_erp.py` (`UnidadeErp`), `application/estoque_erp.py` (só contratos), `adapters/outbound/mercadophone/{cliente,fonte,conferencia,pedido}.py`, `infra/composicao.py` (só a ponte: provedor que ignora a loja e usa o cliente atual), fakes de `FonteEstoqueErp` nos testes, `tests/unit/adapters/test_mercadophone_*.py` | #420 |
| T3 | Chave por loja no servidor: fábrica com cache, casos da chave, sincronizar e testar por loja, rotas, composição, `MERCADOPHONE_API_KEY` fora das settings, OpenAPI e cliente TS | 2 | T1, T2 | `application/config/credencial_erp.py` (casos `GerenciarCredencialErp`), `application/estoque_erp.py` (resto), `application/config/vendedores_erp.py` (mensagem sem chave), `infra/{mercadophone,composicao,dependencias,settings}.py`, `adapters/inbound/http/{conexao_erp,schemas_conexao_erp,erros}.py`, `openapi.json`, `frontend/src/lib/api/*` (gerado), testes correspondentes | #421 |
| T4 | Comandos da equipe: `migrar_chave_erp.py` (lê `MERCADOPHONE_API_KEY` do ambiente ou do `.env`, uma vez) e smoke com `--email` (monta o cliente direto com o repositório, o cofre e o `ClienteMercadoPhone`, sem a fábrica) | 2 | T1, T2 | `backend/scripts/{migrar_chave_erp,mercadophone_smoke}.py`, `tests/unit/scripts/test_mercadophone_smoke.py`, `tests/integration/test_migrar_chave_erp.py` | #422 |
| T5 | Tela: campo da chave só de escrita, "Chave configurada", Trocar e Remover, unidade em lista a partir do Testar, aviso de chave recusada | 3 | T3 | `frontend/src/features/configuracoes/erp-config.tsx`, `erp-config.test.tsx` (peça nova no design system só se faltar; hoje `Select` e `Input` bastam) | #423 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: T1.
- migrations: T1.
- `openapi.json` + cliente TS: T3.
- `infra/settings.py`: T1 na onda 1, T3 na onda 2.
- `application/estoque_erp.py` e `infra/composicao.py`: T2 na onda 1 (contratos e ponte), T3 na onda 2.

T1 e T2 não dependem uma da outra: `UnidadeErp` e `ErpChaveRecusada` são da T2, e a credencial é da T1. A fábrica real (`infra/mercadophone.py`, que lê a credencial com o repositório da T1 e monta o cliente da T2) só nasce na T3. Até lá, a ponte da T2 na composição mantém tudo funcionando com a chave do `.env`.

## Riscos e decisões
- **A chave mestra entra no `.env` da VPS antes do merge.** O CD publica sozinho; sem a chave mestra, o ERP da Power desliga até ela entrar, e o comando de transição recusa rodar. Mitigação: o PR traz o passo a passo em `docs/deploy-vps.md`, nesta ordem:
  1. gerar `CHAVE_MESTRA_SEGREDOS` (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`) e pôr no `.env`;
  2. fazer o merge;
  3. rodar `migrar_chave_erp.py` na VPS;
  4. apagar `MERCADOPHONE_API_KEY` do `.env`.

  Entre o deploy e o passo 3, o ERP da Power fica sem sincronizar (o estoque é mantido). É questão de minutos, porque o passo 3 vem logo em seguida.
- **Perder a chave mestra = recolar todas as chaves.** Ela vai para o mesmo cofre/backup das outras chaves do `.env`, e isso fica escrito no doc. Não há rotação automática (fora do escopo).
- **Cache de clientes** é por `(loja_id, sha256(credencial))`, com no máximo 256 entradas (LRU). A sessão MCP (`Mcp-Session-Id`) é por cliente, então duas lojas com a mesma chave têm clientes separados, o que é aceitável. Um único `httpx.AsyncClient` é compartilhado por processo.
- **Uma consulta ao banco por uso do ERP** (ler e decifrar a credencial). O custo é desprezível diante da chamada ao ERP, e é o que garante que a troca valha já.
- **Formato `mpk_` no MCP** é suposição tirada da documentação (header `X-API-Key`, URL sem barra). Se o servidor recusar, a tela mostra "chave recusada", e o dono cola o **link**, que é o caminho de hoje e já foi validado com o token na query. A tela incentiva o link ("Cole o link MCP que aparece no Mercado Phone").
- **`_CHAVES_MASCARADAS` (set global)** cresce com cada credencial vista no processo. Continua a dívida de hoje (poucas lojas); não é corrigido aqui.
- **Chave somente leitura com `exportar_handoff` ligado**: o 403 do Mercado Phone vira `FalhaPedidoErp` com a mensagem "chave só de leitura" (T2), sem desfazer o handoff.
- Decisão: **tabela separada** em vez de coluna em `conexao_erp`. Motivo: a chave chega antes da unidade e não deve viajar dentro de `ConexaoErp`.
- Decisão: **Fernet** (`cryptography`) e não pgcrypto. Motivo: a chave mestra nunca vai ao banco nem às consultas SQL (logs do Postgres).

## Fora do escopo técnico
- Rotação da chave mestra e re-criptografia em lote.
- Remover o set global de máscara.
- Testar a chave `mpk_` contra o Mercado Phone real no CI (sem rede nos testes).
- Passo do ERP no onboarding.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Rascunho inicial |
| 2026-12-11 | Ondas reorganizadas na publicação: os contratos de `estoque_erp.py` e `UnidadeErp` passam para a T2, que vai para a onda 1 com a ponte na composição; T4 vai para a onda 2 (não precisa da fábrica). Motivo: a T3 consome as assinaturas da T2 e não pode rodar em paralelo com ela |
| 2026-12-11 | Implementada no M36 (#419–#423) |
