# ERP simulado (erp-mock)

> Código: `services/erp-mock/` (FastAPI independente do backend, com `app/`, `tests/`, `Dockerfile`, `pyproject.toml`, `README.md`)

## Visão geral (para quem não é técnico)

Lojas reais guardam o estoque em um sistema de gestão (ERP). Cada ERP tem seu jeito: exige senha, entrega os produtos em
"páginas", escreve nomes de produto bagunçados (`IPH 12 128GB PRETO SN BAT 80`) e, às vezes, demora ou dá erro.
Para provar que o nosso sistema aguenta isso **sem depender de um ERP de verdade**, existe este "ERP de mentira": um
pequeno servidor que imita esse comportamento com um catálogo fixo de 42 produtos.

Serve para três coisas: (1) desenvolver e testar a leitura de estoque sem uma loja real; (2) treinar o "tradutor" de nomes
sujos para modelo, memória, cor e condição; (3) ensaiar falhas (lentidão e erro 500) para verificar que o agente não quebra
quando o ERP falha. É só para desenvolvimento: **nunca sobe em produção** (o override de produção não o inclui).

Fluxo: o backend (via o adaptador de estoque) pergunta "quais produtos você tem?"; o ERP simulado confere o token, espera
(se configurado), pode falhar (se configurado) e devolve a lista; o backend traduz os nomes sujos para o catálogo próprio.

## Responsabilidades

- Expor um contrato HTTP estável de estoque (listar com paginação e obter por SKU), protegido por token Bearer.
- Servir dados "sujos" realistas para exercitar o parser de descrição (`backend/app/domain/parser_sku.py`).
- Simular latência e falhas de forma configurável e, opcionalmente, determinística (seed).
- Ser testável sem dormir nem depender de sorteio (relógio e gerador aleatório injetáveis).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `services/erp-mock/app/main.py` | `create_app(settings, sleep, rng, produtos)`: monta o FastAPI, a dependência de auth e a de comportamento (latência e erro); define as rotas. `app = create_app()` ao final (instância usada pelo uvicorn). |
| `services/erp-mock/app/config.py` | `Settings` (pydantic-settings, prefixo `ERP_MOCK_`): `token`, `latencia_ms`, `erro_pct`, `seed`. |
| `services/erp-mock/app/repositorio.py` | Modelos `Produto` e `PaginaProdutos`, `carregar_produtos()` (lê o JSON) e `paginar()`. |
| `services/erp-mock/app/dados/produtos.json` | Catálogo fixo de 42 itens (ordem estável). |
| `services/erp-mock/Dockerfile` | `python:3.12-slim` + `uv` (copiado de `ghcr.io/astral-sh/uv:0.10`); `uv sync --frozen --no-dev`; uvicorn em `0.0.0.0:8090`. |
| `services/erp-mock/pyproject.toml`, `uv.lock`, `.python-version` | Dependências (fastapi, pydantic, pydantic-settings, uvicorn; dev: httpx, mypy strict, pytest, ruff). Python 3.12. |
| `services/erp-mock/README.md` | Contrato HTTP e lista de padrões de nome sujo. |
| `services/erp-mock/tests/` | `conftest.py` (fixtures `client`, `fazer_client`, `SleepFalso`), `test_auth.py`, `test_health.py`, `test_produtos.py`, `test_comportamento.py`. |

## Entidades e dados

O ERP simulado **não tem banco**: o catálogo é lido do JSON uma vez na criação do app e mantido em memória (somente leitura;
estoque e preço nunca mudam durante a execução). Nenhuma tabela do backend corresponde diretamente (ver [../database.md](../database.md)
para o estoque do sistema; o ERP é apenas uma fonte externa).

Modelo `Produto`:

| Campo | Tipo | Observação |
|---|---|---|
| `sku` | string | `APL-000001` a `APL-000042`, único. |
| `descricao` | string | Nome "sujo" estilo ERP; não há campos separados de modelo, memória ou cor. |
| `preco` | string | Decimal com 2 casas e ponto (ex.: `"2499.00"`); nunca float. |
| `estoque` | int | Pode ser 0 (7 itens do catálogo estão zerados). |
| `atualizado_em` | datetime ISO 8601 com fuso (`-03:00`). |

Catálogo (`produtos.json`): iPhone 11 ao 17 Pro Max, novos e seminovos, e **3 itens que não são celular** (`APL-000040` capa,
`APL-000041` carregador, `APL-000042` cabo) que o adaptador deve ignorar. Variações propositais de nome:

| Aspecto | Exemplos |
|---|---|
| Prefixo | `IPHONE`, `IPH`, `IP`, `APPLE IPHONE` |
| Variante | `PM` = Pro Max, `PRO MAX`, `PLUS`, `AIR`, `16E` sem espaço, `IPHONE AIR` sem número |
| Memória | solta (`128`, `256`) ou com sufixo (`128GB`, `1TB`) |
| Cor | abreviada (`TIT NAT`), por extenso, com ou sem acento, cor oficial da Apple |
| Condição | `SEMINOVO`, `SN`, `NOVO`, `LACRADO`; sem marcador = novo |
| Bateria (seminovos) | `BAT 87` |
| Armadilha | a capa cita "IPHONE" no meio do texto |

## Interfaces

Todas exigem `Authorization: Bearer <token>`, exceto `/health`. Falha de auth: `401`, cabeçalho `WWW-Authenticate: Bearer` e
corpo `{"detail": "token ausente ou invalido"}` (ausente, esquema diferente de Bearer, credencial vazia ou token errado). A
comparação do token usa `secrets.compare_digest`.

| Método/rota | Handler (`app/main.py`) | O que faz |
|---|---|---|
| `GET /health` | `health` | Sem auth, sem latência e sem erro simulado. `200 {"status": "ok"}`. Usado pelo healthcheck do compose e pelo `smoke.sh`. |
| `GET /produtos?pagina=1&tamanho=50` | `listar_produtos` | Lista paginada na ordem do arquivo. `pagina` >= 1; `tamanho` de 1 a 100 (fora disso `422`, sem ajuste silencioso). Página além do fim: `200` com `itens: []`. Resposta: `itens`, `pagina`, `tamanho`, `total`, `total_paginas` (= teto de `total / tamanho`). |
| `GET /produtos/{sku}` | `obter_produto` | Um produto, ou `404 {"detail": "produto nao encontrado"}`. |

As duas rotas de produtos ficam num `APIRouter` com a dependência `simular_comportamento`, que depende de `exigir_token`.
Ordem de execução: **auth (401) -> latência -> sorteio de erro (500) -> resposta**. Sem token não há espera nem erro.

Erro simulado: `500 {"detail": "erro interno simulado"}` quando `rng.random() * 100 < erro_pct` (sempre com 100, nunca com 0).
Latência: `await sleep(latencia_ms / 1000)` só se `latencia_ms > 0`.

Exemplo (de `README.md`):

```
GET /produtos?pagina=2&tamanho=2
Authorization: Bearer token-dev
-> 200 {"itens": [ {sku, descricao, preco, estoque, atualizado_em}, ... ], "pagina": 2, "tamanho": 2, "total": 42, "total_paginas": 21}
```

## Fluxos principais

### Requisição a `/produtos`

```mermaid
sequenceDiagram
    participant C as Cliente (adaptador do backend)
    participant A as exigir_token
    participant S as simular_comportamento
    participant R as rota /produtos
    C->>A: GET /produtos com Authorization
    alt token invalido ou ausente
        A-->>C: 401 WWW-Authenticate Bearer
    else token ok
        A->>S: segue
        opt latencia_ms maior que 0
            S->>S: await sleep(latencia_ms / 1000)
        end
        alt sorteio random*100 menor que erro_pct
            S-->>C: 500 erro interno simulado
        else
            S->>R: segue
            R-->>C: 200 pagina de produtos
        end
    end
```

### Como o backend consome o ERP simulado

```mermaid
sequenceDiagram
    participant Agente as Ferramenta de estoque
    participant Res as EstoqueResiliente (retry, timeout, fallback)
    participant Ad as ErpSimuladoAdapter
    participant ERP as erp-mock :8090
    participant P as parser_sku
    Agente->>Res: buscar(loja, modelo, capacidade, cor)
    Res->>Ad: buscar
    Ad->>ERP: GET /produtos?pagina=N&tamanho=100 (todas as paginas)
    ERP-->>Ad: itens sujos
    loop cada item
        alt SKU mapeado para a loja
            Ad->>Ad: usa MapeamentoSku (modelo, capacidade, cor, condicao)
        else sem mapeamento
            Ad->>P: interpretar_descricao
            P-->>Ad: sugestao (so confianca ALTA com capacidade vira item)
        end
    end
    Ad-->>Res: ItemEstoque filtrados
```

O adaptador é `backend/app/adapters/outbound/estoque/erp_simulado.py` (`ErpSimuladoAdapter`, implementa `EstoquePort`; sem
reserva nem webhook). Comportamentos relevantes: pagina de 100 em 100 até `total_paginas` (limite de 1000 páginas); timeout padrão 3 s;
`401` vira `ErpCredencialInvalida` (não retentável); outro status, rede ou JSON inválido viram `EstoqueIndisponivel`; itens sem
`sku`/`preco`/`estoque` válidos são ignorados e registrados em `itens_invalidos`; itens sem mapeamento e sem confiança alta
(capa, carregador, cabo) vão para `skus_nao_mapeados` (alimenta o checklist de onboarding). A resiliência (retry/cache/fallback) fica
em `EstoqueResiliente` ([estoque-erp.md](estoque-erp.md)). O parser heurístico está documentado em [dominio.md](dominio.md).

## Integração com outros módulos

```mermaid
graph LR
    COMPOSE["infra/docker-compose.yml"] -->|"build e sobe :8090"| MOCK["services/erp-mock"]
    SMOKE["infra/smoke.sh"] -->|"/health, /produtos"| MOCK
    CI["ci.yml job erp-mock"] -->|"lint, mypy, pytest"| MOCK
    ADAPT["backend ErpSimuladoAdapter"] -->|"HTTP Bearer"| MOCK
    TESTES["backend tests/integration/test_erp_simulado_real.py"] -->|"localhost:8090"| MOCK
    ADAPT --> PARSER["domain.parser_sku"]
```

Quem o usa: `infra/` (compose e smoke; ver [infra.md](infra.md)), o CI (job `erp-mock`) e os testes do backend (contrato com `respx` em
`backend/tests/contract/test_erp_simulado_contrato.py`, falso em `backend/tests/erp_falso.py`, e integração real em
`backend/tests/integration/test_erp_simulado_real.py`, marcada `erp`, que **pula** se o ERP estiver fora).

## Configuração

| Variável (env) | Default | Efeito |
|---|---|---|
| `ERP_MOCK_TOKEN` | `token-dev` | Token esperado em `Authorization: Bearer`. |
| `ERP_MOCK_LATENCIA_MS` | `0` | Espera em ms antes de responder em `/produtos*` (>= 0). |
| `ERP_MOCK_ERRO_PCT` | `0` | De 0 a 100 (validado, fora da faixa dá erro): probabilidade de `500` em `/produtos*`. |
| `ERP_MOCK_SEED` | vazio | Semente do sorteio de erros (execução reprodutível). |

No compose, `ERP_MOCK_TOKEN`, `ERP_MOCK_LATENCIA_MS` e `ERP_MOCK_ERRO_PCT` são repassados do `.env`; **`ERP_MOCK_SEED` não é repassado**
pelo compose (só funciona rodando o uvicorn direto). `.env.example` também traz `ERP_MOCK_URL=http://localhost:8090`.

Como rodar e testar:

| O quê | Comando |
|---|---|
| Subir pelo compose | `bash infra/dev.sh up` (no Windows, dentro do WSL; ver [infra.md](infra.md)) |
| Subir local | `cd services/erp-mock && uv sync && uv run uvicorn app.main:app --port 8090` |
| Testes e qualidade | `cd services/erp-mock && uv run pytest && uv run ruff check . && uv run mypy app tests` |
| Chamada manual | `curl -H "Authorization: Bearer token-dev" "http://localhost:8090/produtos?tamanho=1"` |

## Testes

Em `services/erp-mock/tests/` (context.md registra 35 testes):

| Arquivo | Cobre |
|---|---|
| `test_auth.py` | 401 sem token e com formatos inválidos (`Basic`, `Bearer ` vazio, sem esquema), cabeçalho `WWW-Authenticate`, token default `token-dev` e vindo do env. |
| `test_health.py` | `/health` sem auth e imune a erro e latência. |
| `test_produtos.py` | Tamanho do catálogo (38 a 45), SKUs únicos, itens com estoque 0 e itens não-celular, formato do produto (preço string com 2 casas), paginação (padrão, última parcial, cobertura sem repetição, além do fim, `tamanho` máximo 100, parâmetros inválidos = 422), obter por SKU e 404. |
| `test_comportamento.py` | Erro 100% sempre 500 e 0% nunca; determinismo com seed; auth antes do erro e da latência; latência usa o `sleep` injetado; faixa de `erro_pct`; leitura do env; RNG injetado. |

Os testes do ERP não dormem (usam `SleepFalso`) e não dependem de sorteio real.

## Pegadinhas e dívidas técnicas

- **`ErpSimuladoAdapter` não está ligado à composição do app**: o `grep` em `backend/app/infra` não encontra o adaptador nem leitura de `ERP_MOCK_URL`/`ERP_MOCK_TOKEN`. O backend de produção usa o ERP real (Mercado Phone, `criar_provedor_cliente_erp` em `backend/app/infra/composicao.py`, com a chave de cada loja) e a sincronização `sincronizar_erp_cron`. O ERP simulado hoje só é exercitado por testes (contrato com `respx` e integração real com URL e token fixos no teste) e por quem rodar o adaptador à mão. As variáveis `ERP_MOCK_URL`/`ERP_MOCK_TOKEN` do `.env.example` servem ao compose/smoke, não ao `app`.
- **`ERP_MOCK_SEED` não passa pelo compose** (ver Configuração).
- **Catálogo imutável**: preço e estoque nunca mudam em memória; não há endpoint de escrita, reserva ou webhook (por isso `capacidades` do adaptador diz `suporta_reserva=False, suporta_webhook=False`).
- **`app = create_app()` em tempo de import** lê `Settings()` e o JSON ao importar `app.main`; nos testes usa-se `create_app` com `Settings(token=...)` para não depender do env.
- **Não é produção**: o override `docker-compose.prod.yml` e o `deploy-remoto.sh` não sobem `erp-mock`; token default `token-dev` é público.
- **Contrato copiado em dois lugares**: o contrato descrito aqui está em `services/erp-mock/README.md`; o falso `backend/tests/erp_falso.py` o reimplementa com `respx`. Mudança no contrato exige atualizar os dois e o teste de integração.
- O teste `test_dados_tem_estoque_zero_e_itens_que_nao_sao_celular` classifica "não celular" pelo prefixo (`IPH`, `IP `, `APPLE IPHONE`); um item novo com outro prefixo quebraria a contagem de 2 a 3.

## Specs relacionadas

(nenhuma ainda — a partir de agora o agente doc-sync-onboarding acrescenta as specs de docs/specs/ que tocarem este módulo)
