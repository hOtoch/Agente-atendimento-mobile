# Estoque, ERP (Mercado Phone) e importação de planilhas

> Código: `backend/app/application/{estoque,estoque_ao_vivo,estoque_erp,estoque_resiliente,pedido_erp,exportar_handoff_erp}.py`, `backend/app/application/importacao/`, `backend/app/application/config/{conexao_erp,vendedores_erp}.py`, `backend/app/adapters/outbound/{estoque,mercadophone,planilhas}/`, `backend/app/adapters/inbound/http/{importacao,conexao_erp,schemas_conexao_erp,vendedores_erp}.py`, `backend/app/infra/mercadophone.py`, `backend/scripts/{mercadophone_smoke,gerar_modelos_xlsx}.py`

## Visão geral (para quem não é técnico)

Quando o cliente pergunta "tem iPhone 15 Pro 256 GB azul?", o agente de IA **não inventa a resposta**: ele consulta o estoque da loja. Este módulo é o "almoxarifado digital" que responde a essa pergunta com quatro preocupações:

1. **De onde vem o estoque.** Há duas formas de a loja alimentar o sistema:
   - **Planilha Excel (.xlsx)**: a loja baixa um modelo vazio, preenche e envia pelo painel. O sistema confere linha a linha, aponta o erro com a célula exata (`estoque!F7`) e só grava se tudo estiver certo.
   - **ERP Mercado Phone** (o sistema de gestão que as lojas já usam): o sistema copia o estoque do ERP de tempos em tempos (padrão: a cada 15 minutos) para uma tabela própria. O agente **sempre lê essa cópia local**, nunca bate no ERP a cada pergunta (seria lento: ler tudo leva segundos).
2. **Estar atualizado.** Entre duas cópias, o aparelho pode ter sido vendido no balcão. Por isso, **antes de montar a proposta** o sistema pergunta ao ERP, ao vivo, só sobre aquele aparelho: "ainda tem? o preço mudou?". Se vendeu, o agente é avisado e oferece outro. Se o ERP estiver fora do ar, a conversa segue com o dado da cópia, marcado como "pode estar desatualizado".
3. **Não quebrar quando algo falha.** Um cache de 60 segundos e novas tentativas automáticas protegem a conversa de oscilações. Se a cópia do ERP vier vazia ou der erro, o estoque anterior é mantido: **nunca se troca um estoque bom por um estoque ruim**.
4. **Devolver o lead ao ERP.** Quando o cliente fecha e a conversa passa para um vendedor (handoff), o sistema pode (se a loja ligar a opção, desligada por padrão) criar o **cliente** e um **orçamento** no ERP com os valores que o código já calculou. O vendedor abre o ERP e o orçamento está lá.

Analogia: o ERP é o "caderno oficial" da loja; o `estoque_local` é uma **fotocópia** que o agente lê o tempo todo; a sincronização refaz a fotocópia periodicamente; e a conferência ao vivo é uma **ligação rápida ao balcão** ("ainda tem esse aqui?") feita só no momento em que o preço vai ser dito ao cliente.

Regra de ouro do projeto que vale aqui: **o código decide, o LLM conversa**. Nenhum valor é calculado neste módulo; preço, troca, parcela e desconto vêm da proposta calculada pelo domínio e só são reorganizados para o formato do ERP.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Porta de consulta de estoque (`EstoquePort`) e portas auxiliares | `application/estoque.py` |
| Adaptadores da porta: banco/planilha, memória, ERP simulado | `adapters/outbound/estoque/` |
| Cache + retry + timeout + fallback do estoque | `application/estoque_resiliente.py` |
| Conferência ao vivo do SKU no ERP antes da proposta | `application/estoque_ao_vivo.py`, `adapters/outbound/mercadophone/conferencia.py` |
| Sincronização do estoque ERP para `estoque_local` (cron + botão) | `application/estoque_erp.py`, `adapters/outbound/mercadophone/fonte.py` |
| Cliente MCP do Mercado Phone (JSON-RPC/SSE, allowlist, rate limit, máscara da chave) | `adapters/outbound/mercadophone/cliente.py` |
| Tradução do item do ERP para linha de estoque (e descartes) | `adapters/outbound/mercadophone/mapear.py` |
| Exportar handoff (cliente + orçamento) para o ERP | `application/pedido_erp.py`, `application/exportar_handoff_erp.py`, `adapters/outbound/mercadophone/pedido.py` |
| Importar vendedores do ERP | `application/config/vendedores_erp.py`, `adapters/outbound/mercadophone/vendedores.py` |
| Conexão ERP por loja (unidade, filtro, intervalo, flags) | `application/config/conexao_erp.py`, `domain/conexao_erp.py` |
| Importar planilhas xlsx (troca, taxas/regras, estoque) e gerar modelos | `application/importacao/`, `adapters/outbound/planilhas/` |
| Rotas HTTP do escopo | `adapters/inbound/http/{importacao,conexao_erp,vendedores_erp}.py` |
| Scripts de apoio | `scripts/mercadophone_smoke.py`, `scripts/gerar_modelos_xlsx.py` |

## Arquivos (tabela: arquivo → papel)

Todos os caminhos a partir de `backend/app/` (exceto scripts).

| Arquivo | Papel |
|---|---|
| `application/estoque.py` | `EstoquePort` (`buscar`, `obter`, `capacidades`), `FonteEstoqueLocal`, `FonteMapeamentoSku`, `CapacidadesEstoque`, `EstoqueIndisponivel` (com atributo `retentavel`) |
| `application/estoque_resiliente.py` | Decorator `EstoqueResiliente`: cache TTL 60 s, 3 tentativas, timeout 3 s, backoff exponencial com jitter, fallback para cache vencido marcado `desatualizado`; `MetricasEstoque` |
| `application/estoque_ao_vivo.py` | Decorator `EstoqueConferidoAoVivo` (confere `obter` no ERP), porta `ConferenciaItemErp`, `ConferenciaAoVivo`/`SituacaoAoVivo` |
| `application/estoque_erp.py` | `SincronizarEstoqueErp` (testar/sincronizar/sincronizar_vencidas), portas `FonteEstoqueErp` e `LeituraUnidade`, `LeituraErp`, erros `ErpNaoConfigurado` e `ConexaoErpNaoConfigurada` |
| `application/pedido_erp.py` | Porta `PedidoPort`, `VinculosErpLead`, DTOs (`DadosHandoff`, `DadosOrcamento`, `ItemPedido`, `PagamentoPedido`, `RegistroErp`, `VinculoErp`), `FalhaPedidoErp` e a função pura `montar_dados_pedido` |
| `application/exportar_handoff_erp.py` | `ExportarHandoffParaErp` (implementa `AoSolicitarHandoff`): lê, chama o ERP com a sessão fechada, grava vínculos e evento `erp_handoff` |
| `application/importacao/importar.py` | Caso de uso `ImportarPlanilha` (validar/aplicar), `RelatorioImportacao`, mapeamento de erros de negócio para célula da planilha |
| `application/importacao/portas.py` | `LeitorPlanilha`, `GeradorModelo`, `Leitura[T]`, `LeituraPreco`, constante `LINHA` |
| `application/config/conexao_erp.py` | `ConfigurarConexaoErp` (obter/atualizar) e `EntradaConexaoErp` |
| `application/config/vendedores_erp.py` | `ImportarVendedoresErp`, porta `LeitorVendedoresErp`, hierarquia `ErroIntegracaoErp` (mensagens prontas para o painel) |
| `domain/conexao_erp.py` (fora do escopo, referenciado) | Entidade `ConexaoErp`, validações e `sincronizacao_vencida` |
| `adapters/outbound/estoque/banco.py` | `FonteEstoqueLocalSql`: `FonteEstoqueLocal` sobre `RepositorioEstoqueLocal` (tabela `estoque_local`) |
| `adapters/outbound/estoque/planilha.py` | `PlanilhaAdapter`: `EstoquePort` sobre qualquer `FonteEstoqueLocal` (é o adaptador usado em produção, apesar do nome) |
| `adapters/outbound/estoque/memoria.py` | `FonteEstoqueEmMemoria` e `FonteMapeamentoEmMemoria` (testes) |
| `adapters/outbound/estoque/erp_simulado.py` | `ErpSimuladoAdapter`: `EstoquePort` sobre a API HTTP do [ERP simulado](erp-mock.md) (paginação, mapeamento de SKU, itens malformados) |
| `adapters/outbound/mercadophone/cliente.py` | `ClienteMercadoPhone` (MCP), allowlist, erros tipados, máscara da chave, `paginar` |
| `adapters/outbound/mercadophone/mapear.py` | Mapeamento puro `list_inventory` -> `LinhaEstoqueLocal` / `Descarte` / `ForaDaLoja` |
| `adapters/outbound/mercadophone/fonte.py` | `FonteEstoqueMercadoPhone`, `InventarioMercadoPhone` (leitura única da unidade; filtro por loja depois) |
| `adapters/outbound/mercadophone/conferencia.py` | `ConferenciaItemMercadoPhone` (1 SKU ao vivo) |
| `adapters/outbound/mercadophone/pedido.py` | `PedidoMercadoPhone`: acha/cria cliente e cria/edita orçamento |
| `adapters/outbound/mercadophone/vendedores.py` | `LeitorVendedoresMercadoPhone` (`list_salespeople`) e `nome_legivel` |
| `adapters/outbound/planilhas/leitor.py` | `LeitorXlsx`: lê troca, taxas+regras e estoque com openpyxl, erros com referência de célula |
| `adapters/outbound/planilhas/celulas.py` | Conversão tolerante de células (`10,54`, `R$ 3.100`, `1TB`, sim/não) |
| `adapters/outbound/planilhas/modelos_xlsx.py` | `GeradorModeloXlsx`: gera os modelos vazios (troca, taxas, estoque) |
| `adapters/inbound/http/importacao.py` | `POST /lojas/{id}/importar/{tipo}` e `GET /modelos/{tipo}` |
| `adapters/inbound/http/conexao_erp.py` + `schemas_conexao_erp.py` | Rotas e schemas da conexão ERP, teste e sincronização manual |
| `adapters/inbound/http/vendedores_erp.py` | `POST /lojas/{id}/vendedores/importar-erp` |
| `infra/mercadophone.py` | `get_cliente_mercadophone()` (singleton via `lru_cache`), `MercadoPhoneNaoConfigurado` |
| `scripts/mercadophone_smoke.py` | Smoke somente leitura contra o ERP real |
| `scripts/gerar_modelos_xlsx.py` | Regera `docs/modelos/modelo-{troca,taxas,estoque}.xlsx` |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

Detalhes de colunas em [../database.md](../database.md). O que este módulo lê/escreve:

| Tabela | Campos relevantes aqui | Quem escreve |
|---|---|---|
| `estoque_local` | `sku` (único por loja, constraint `loja_sku`), `modelo`, `marca`, `capacidade_gb`, `cor`, `condicao` (`novo`/`seminovo`), `preco_pix`, `quantidade >= 0`, `bateria_pct` (0 a 100), `posicao`, **`erp_produto_id`** (só linhas vindas do ERP) | Importação de planilha, painel (`PUT /config/estoque`), sincronização do ERP, conferência ao vivo (`atualizar_linha`) |
| `conexao_erp` | `loja_id` (PK), `provedor` (só `mercadophone`), `system_unit_id > 0`, `filtro_loja`, `ativo`, `intervalo_min` (5 a 1440), `exportar_handoff`, `ultima_sincronizacao_em`, `ultimo_status` (`ok`/`erro`), `ultimo_relatorio` (JSONB) | Painel (config) e `SincronizarEstoqueErp` (status) |
| `mapeamento_sku` | `sku_externo -> modelo/capacidade/cor/condicao` | Painel; lido só pelo `ErpSimuladoAdapter` |
| `leads` | `erp_cliente_id`, `erp_orcamento_id` (vínculo do lead com o ERP) | `VinculosErpLeadSql` ao exportar o handoff |
| `vendedores` | `codigo_erp` (id do vendedor no ERP) | `ImportarVendedoresErp`; lido na exportação do handoff |
| `eventos` do lead | evento `erp_handoff` com o resultado da exportação | `ExportarHandoffParaErp._gravar` |

A chave de API do ERP **nunca** é gravada no banco nem exposta pelo painel: só existe em `MERCADOPHONE_API_KEY` no `.env` do servidor.

Relatório de sincronização (JSON em `conexao_erp.ultimo_relatorio`):

| Chave | Quando | Significado |
|---|---|---|
| `lidos` | sempre que leu | itens que o ERP devolveu para a unidade (todas as lojas) |
| `importados` | sempre que leu | linhas que entraram no estoque da loja |
| `outra_loja` | idem | itens de outra loja da mesma unidade (filtro) — não é descarte de qualidade |
| `descartados` / `por_motivo` | idem | total e contagem por `MotivoDescarte` (`nao_e_celular`, `indisponivel`, `sem_quantidade`, `sem_modelo`, `marca_nao_identificada`, `sem_capacidade`, `estado_nao_informado`, `sem_preco`, `item_malformado`, `sku_duplicado`) |
| `duracao_s` | sempre | tempo da rodada |
| `erro`, `retentavel`, `codigo` | só em erro | mensagem para o painel; se vale tentar de novo; código do erro do ERP |

## Interfaces (rotas: método/rota → handler → o que faz; ferramentas do agente; portas: Protocol → adaptadores; o que couber)

### Rotas HTTP

Todas as rotas `/lojas/{loja_id}/...` declaram `dependencies=[Depends(loja_autorizada)]`. Os routers são registrados em `backend/app/main.py` (linhas 37 a 40).

| Método e rota | Handler | O que faz |
|---|---|---|
| `GET /lojas/{loja_id}/config/erp` | `obter_conexao_erp` | Devolve a conexão da loja. Sem conexão salva: `configurada=false` com padrões (`intervalo_min=15`, `system_unit_id=null`) |
| `PUT /lojas/{loja_id}/config/erp` | `atualizar_conexao_erp` | Salva a conexão (`ConexaoErpEntrada` com `extra="forbid"`: nenhum campo de segredo é aceito). Valida via `ConexaoErp` e commita |
| `POST /lojas/{loja_id}/config/erp/testar` | `testar_conexao_erp` | Confere se a unidade existe entre as da chave (`list_my_stores`). Não grava. Sem conexão salva: 409 |
| `POST /lojas/{loja_id}/config/erp/sincronizar` | `sincronizar_estoque_erp` | Sincroniza agora (mesmo com `ativo=false`). Falha do ERP **não** é erro HTTP: volta 200 com `ultimo_status="erro"` e o motivo |
| `POST /lojas/{loja_id}/vendedores/importar-erp` | `importar_vendedores_erp` | Cria/atualiza/desativa vendedores a partir do ERP; devolve `criados`, `atualizados`, `desativados`, `sem_alteracao` |
| `POST /lojas/{loja_id}/importar/{tipo}?modo=validar\|aplicar` | `importar` | Upload multipart (`arquivo`, máx. 10 MB). `tipo` = `troca`, `taxas` ou `estoque`. 200 com relatório se válido, 422 com relatório (lista de `{caminho, mensagem}`) se não |
| `GET /modelos/{tipo}` | `baixar_modelo` | **Público** (sem login): baixa `modelo-{tipo}.xlsx` em branco |

Mapeamento de erros para HTTP (`adapters/inbound/http/erros.py`, linhas 142 a 165):

| Exceção | Status | Mensagem para o painel |
|---|---|---|
| `ErpNaoConfigurado` (de `estoque_erp`, servidor sem chave) | 409 | "Integração com o ERP não configurada no servidor." |
| `ConexaoErpNaoConfigurada` | 409 | "Configure e salve a conexão com o ERP antes de usar." |
| `LojaSemConexaoErp` | 409 | "Loja sem conexão com o ERP." |
| `ErpNaoConfigurado` (de `vendedores_erp`, importado como `VendedoresErpNaoConfigurado`) | 409 | idem |
| `ErpRespostaVazia` | 409 | ERP devolveu zero vendedores e a loja já tem vendedores do ERP; nada alterado |
| `ErpIndisponivel` | 503 | "ERP indisponível no momento. Tente novamente em instantes." |
| `ErpCredencialInvalida` (de `vendedores_erp`) | 502 | "O ERP recusou o acesso..." |
| Qualquer outro `ErroIntegracaoErp` | 502 | `exc.mensagem` |

### Portas (Protocol) e adaptadores

| Porta (Protocol) | Definida em | Adaptadores / implementações |
|---|---|---|
| `EstoquePort` (`buscar`, `obter`, `capacidades`) | `application/estoque.py` | `PlanilhaAdapter` (lê `FonteEstoqueLocal`); `ErpSimuladoAdapter` (HTTP); decorators `EstoqueResiliente` e `EstoqueConferidoAoVivo` |
| `FonteEstoqueLocal` (`listar`) | `application/estoque.py` | `FonteEstoqueLocalSql` (banco), `FonteEstoqueEmMemoria` |
| `FonteMapeamentoSku` (`listar`) | `application/estoque.py` | `FonteMapeamentoEmMemoria` (testes); o repositório SQL de mapeamento em `adapters/outbound/db/config.py` |
| `FonteEstoqueErp` (`ler_unidade`, `ler`, `unidade_existe`) | `application/estoque_erp.py` | `FonteEstoqueMercadoPhone` |
| `LeituraUnidade` (`para_loja(filtro)`) | `application/estoque_erp.py` | `InventarioMercadoPhone` |
| `ConferenciaItemErp` (`conferir`) | `application/estoque_ao_vivo.py` | `ConferenciaItemMercadoPhone` |
| `PedidoPort` (`registrar_handoff`) | `application/pedido_erp.py` | `PedidoMercadoPhone`; `_PedidoErpDesligado` (em `infra/composicao.py:177`, falha tipada sem rede) |
| `VinculosErpLead` (`obter`, `gravar`) | `application/pedido_erp.py` | `VinculosErpLeadSql` (em `adapters/outbound/db`) |
| `LeitorVendedoresErp` (`listar`) | `application/config/vendedores_erp.py` | `LeitorVendedoresMercadoPhone`; `LeitorVendedoresErpNaoConfigurado` (nulo, sempre levanta `ErpNaoConfigurado`) |
| `LeitorPlanilha` | `application/importacao/portas.py` | `LeitorXlsx` |
| `GeradorModelo` | `application/importacao/portas.py` | `GeradorModeloXlsx` |

`CapacidadesEstoque` declara `suporta_reserva` e `suporta_webhook`; todos os adaptadores atuais declaram `False/False`.

### Quem o agente enxerga

O agente não conhece nada de ERP: as ferramentas `consultar_estoque` e `confirmar_item` (`application/agente/ferramentas.py`, linhas ~501 e ~613) usam apenas `ctx.estoque.buscar(...)` e `ctx.estoque.obter(...)`. Se o item vier com `desatualizado=True`, a ferramenta devolve `dados_desatualizados: true` na opção (linha ~314). A decisão do que dizer ao cliente continua sendo do prompt/ferramentas, mas o **preço e a existência** vêm do estoque.

### Ferramentas do Mercado Phone permitidas (allowlist)

`ClienteMercadoPhone.FERRAMENTAS_PERMITIDAS` (`cliente.py:31`): `list_my_stores`, `list_inventory`, `list_brands`, `list_salespeople`, `list_payment_methods`, `list_customers`, `create_customer`, `create_estimate`. O servidor MCP tem 81 ferramentas (inclusive `delete_*`); qualquer outra levanta `FerramentaNaoPermitida` **antes de tocar a rede**. As únicas de escrita são `create_customer` e `create_estimate`.

## Fluxos principais (com diagramas)

### 1. Como o agente monta o estoque (composição)

`montar_estoque_do_agente` (`infra/composicao.py:356`) empilha três camadas. A ordem importa: a conferência fica **por fora** da resiliência, senão o cache de 60 s entregaria o item sem conferir.

```mermaid
graph TD
    A["Ferramentas do agente<br/>consultar_estoque / confirmar_item"] --> B["EstoqueConferidoAoVivo<br/>(confere obter no ERP)"]
    B --> C["EstoqueResiliente<br/>(cache 60 s, retry, timeout)"]
    C --> D["PlanilhaAdapter"]
    D --> E["FonteEstoqueLocalSql"]
    E --> F[("estoque_local")]
    B -. "so em obter" .-> G["ConferenciaItemMercadoPhone"]
    G --> H["ClienteMercadoPhone (MCP)"]
    G -. "corrige/remove a linha" .-> F
```

### 2. Consulta de estoque (buscar e confirmar item)

`buscar` nunca vai ao ERP (lê o banco, com cache). `obter` (chamado em `confirmar_item`, antes da proposta) confere ao vivo.

```mermaid
sequenceDiagram
    participant AG as Agente (ferramenta)
    participant CV as EstoqueConferidoAoVivo
    participant RS as EstoqueResiliente
    participant DB as estoque_local
    participant CF as ConferenciaItemMercadoPhone
    participant ERP as Mercado Phone (MCP)

    AG->>CV: buscar(loja, modelo, capacidade, cor)
    CV->>RS: buscar(...)
    alt cache valido (< 60 s)
        RS-->>CV: lista do cache
    else
        RS->>DB: listar + filtrar (ate 3 tentativas, timeout 3 s)
        DB-->>RS: itens
    end
    RS-->>AG: itens (quantidade > 0 disponiveis)

    AG->>CV: obter(loja, sku)
    CV->>RS: obter(loja, sku)
    RS-->>CV: item local
    CV->>CF: conferir(loja, item) com timeout 2 s
    CF->>DB: conexao ativa? (conexao_erp)
    alt sem conexao ativa ou sem chave
        CF-->>CV: NAO_CONFERIDO
        CV-->>AG: item local, sem mudanca
    else com conexao
        CF->>ERP: list_inventory(sku, system_unit_id, limit 300)
        alt ERP falhou, timeout ou excecao
            CV-->>AG: item local com desatualizado=true
        else nenhum item com SKU exato (e SKU nao sintetico MP-)
            CV->>DB: remove a linha local (atualizar_linha None + commit)
            CV-->>AG: item com quantidade 0 (esgotado)
        else item exato ofertavel
            opt preco, quantidade, cor ou bateria mudou
                CV->>DB: atualiza a linha (atualizar_linha + commit)
            end
            CV-->>AG: item como o ERP tem agora
        end
    end
```

Regras da conferência (`estoque_ao_vivo.py`, `conferencia.py`):

- `list_inventory` com `sku` faz **busca parcial** e só devolve itens com quantidade > 0; por isso o resultado é filtrado pelo **SKU exato** (comparação com espaços normalizados). Nenhum exato = vendido.
- SKU sintético (`MP-<id>`, inventado pelo mapeador quando o item do ERP não tem SKU) **não pode ser filtrado** no ERP: devolve `NAO_CONFERIDO` em vez de marcar como vendido.
- Item exato mas descartado pelo mapeador (sem preço, reservado, outra loja do filtro) = `INDISPONIVEL`.
- A marca vem da linha local (`marcaId -> item.modelo.marca`), então não há `list_brands` por conferência.
- Falhas de credencial (`retentavel=False`) são logadas como `warning` **uma vez por tipo/código** (set global `_ja_avisou`); falhas retentáveis só em `info`.
- **Cor unificada (M23):** antes de comparar o item local com o do ERP, as duas cores passam por `normalizar_cor` (`_cor_unificada`): "Desert" e "Desert Titanium" são a mesma cor. Cor crua do ERP equivalente à da loja **não** é regravada (o item mantém a cor da loja); cor que mudou de verdade vale a do ERP, já unificada, e é essa que vai para `atualizar_linha`. Cor vazia fica como veio.
- A gravação usa `RepositorioEstoqueLocal.atualizar_linha`, que toma o mesmo **advisory lock** do `substituir` (`pg_advisory_xact_lock` sobre `estoque_local:<loja_id>`) para não disputar com o cron.

### 3. Resiliência (`EstoqueResiliente`)

Parâmetros padrão: `cache_ttl_s=60`, `tentativas=3` (total de chamadas, 1 + 2 retries), `timeout_s=3.0`, `backoff_base_s=0.2`.

```mermaid
stateDiagram-v2
    [*] --> VerificaCache
    VerificaCache --> RetornaCache: entrada com menos de 60 s
    VerificaCache --> Tentativa: sem cache ou vencido
    Tentativa --> Sucesso: respondeu dentro de 3 s
    Tentativa --> ErroNaoRetentavel: EstoqueIndisponivel com retentavel=False
    Tentativa --> Espera: TimeoutError, OSError ou EstoqueIndisponivel retentavel
    Espera --> Tentativa: dorme 0.2 * 2^n + jitter
    Espera --> TemCacheVencido: tentativas esgotadas
    TemCacheVencido --> RetornaDesatualizado: existe entrada antiga
    TemCacheVencido --> LevantaIndisponivel: nunca houve cache
    Sucesso --> [*]: grava no cache
    RetornaCache --> [*]
    RetornaDesatualizado --> [*]: itens com desatualizado=true
    ErroNaoRetentavel --> [*]: propaga
    LevantaIndisponivel --> [*]: EstoqueIndisponivel
```

**O que existe de verdade:** cache com TTL, retry com backoff exponencial e jitter, timeout por chamada e fallback para o cache vencido. **Não existe circuit breaker** (apesar de ser a expressão comum para esse padrão): cada chamada refaz até 3 tentativas mesmo com o ERP caído. A chave do cache é `(loja_id, "buscar", modelo, capacidade, cor_normalizada)` ou `(loja_id, "obter", sku)`. `MetricasEstoque` (`acertos_cache`, `tentativas`, `fallbacks`) fica só em memória e não é exposta em lugar nenhum.

Na composição de produção a fonte debaixo da resiliência é o **banco local**, então o retry/cache protege contra lentidão do Postgres, não contra o ERP. A proteção contra o ERP está na sincronização (mantém o último estoque bom) e na conferência (timeout de 2 s e fallback).

### 4. Sincronização do estoque com o ERP

Dois gatilhos: o **cron do worker** (`sincronizar_erp_cron`, a cada 5 minutos, `infra/worker.py:84` e `:122`) e o botão **Sincronizar agora** (`POST .../config/erp/sincronizar`). O cron só considera conexões `ativo=true` cujo intervalo venceu (`domain/conexao_erp.py::sincronizacao_vencida`, com tolerância de 60 s para a deriva do cron). O botão sincroniza mesmo com `ativo=false`.

Detalhe importante: o cron agrupa as lojas **por unidade** e lê o inventário **uma vez por unidade**; cada loja aplica depois o seu filtro (`filtro_loja`) sobre a mesma leitura.

```mermaid
sequenceDiagram
    participant CR as Cron do worker (5 em 5 min)
    participant UC as SincronizarEstoqueErp
    participant CN as conexao_erp
    participant FT as FonteEstoqueMercadoPhone
    participant CL as ClienteMercadoPhone
    participant ERP as Mercado Phone
    participant DB as estoque_local

    CR->>UC: sincronizar_vencidas()
    UC->>CN: listar_ativas()
    UC->>UC: agrupa vencidas por system_unit_id
    loop cada unidade
        UC->>FT: ler_unidade(unidade)
        FT->>CL: paginar list_brands
        CL->>ERP: list_brands (page 1..n, limit 300)
        FT->>CL: paginar list_inventory
        CL->>ERP: list_inventory (page 1..n, limit 300)
        alt qualquer pagina falhou
            FT-->>UC: EstoqueIndisponivel
            UC->>UC: _falhar para cada loja da unidade
            UC->>CN: registrar status erro + relatorio
            Note over DB: estoque anterior intacto
        else leitura completa
            FT-->>UC: InventarioMercadoPhone
            loop cada loja da unidade
                UC->>UC: para_loja(filtro) -> LeituraErp (mapear_inventario)
                UC->>UC: remove SKU duplicado, monta relatorio
                alt lidos == 0 ou nenhuma linha ofertavel
                    UC->>CN: status erro, "estoque anterior mantido"
                else
                    UC->>DB: substituir(loja, linhas) com advisory lock
                    UC->>CN: status ok + relatorio
                    UC->>UC: commit (estoque e status juntos)
                end
            end
        end
    end
```

Garantias (`application/estoque_erp.py`):

- **Tudo ou nada na leitura**: se uma página falha, nada parcial é devolvido (`paginar` levanta) e o estoque anterior fica.
- **Leitura vazia ou sem nenhuma linha ofertável é rejeitada** (`_LeituraRejeitada`): protege contra unidade errada, filtro errado ou glitch do ERP. O relatório parcial ainda é gravado junto com o erro.
- **SKU duplicado**: mantém a primeira linha (a constraint `loja_sku` não aceita repetição) e conta como descarte `sku_duplicado`.
- **Falha**: `rollback` do que a tentativa tenha feito, depois grava só o status de erro e commita.
- **Substituição integral**: o estoque da loja é apagado e recriado (`substituir`), inclusive linhas que tinham sido cadastradas por planilha ou painel.
- `testar()` chama `unidade_existe` (`list_my_stores`, aceita `stores` ou `items`) e **não grava nada**.

### 5. Mapeamento do item do Mercado Phone (qualidade dos dados)

`mapear_item` (`adapters/outbound/mercadophone/mapear.py`) nunca levanta por dado sujo. Ordem de decisão:

```mermaid
graph TD
    A["Item cru de list_inventory"] --> B{"e um objeto?"}
    B -- nao --> D1["Descarte item_malformado"]
    B -- sim --> C{"filtro_loja definido e obs nao casa?"}
    C -- sim --> F["ForaDaLoja (nao conta como descarte)"]
    C -- nao --> E{"tem id inteiro?"}
    E -- nao --> D1
    E -- sim --> G["motivo_nao_ofertavel (dominio)"]
    G -- "tem motivo" --> D2["Descarte com motivo"]
    G -- "None" --> H["LinhaErp + erp_produto_id"]
```

Regras de `motivo_nao_ofertavel` (`domain/oferta.py`, na ordem de prioridade): não é celular, indisponível (`disponibilidade` diferente de "disponivel para venda"), sem quantidade, sem modelo, marca não identificada, sem capacidade, estado não informado, sem preço (ou preço abaixo do mínimo ofertável). O mapeamento do ERP:

| Campo do ERP | Vira | Observação |
|---|---|---|
| `valorVenda` | `preco_pix` | `valorVenda2/3` e `valorCusto` são ignorados |
| `aparelhoDescricao` | `modelo` | |
| `marcaId` + `list_brands` | marca | sem marca resolvida, nome que começa com "iphone" é inferido Apple; senão descarte |
| `gbDescricao` | `capacidade` | inválida -> `sem_capacidade` |
| `estadoProdutoDescricao` | `condicao` | LACRADO/NOVO -> novo; SEMINOVO / "SEMI NOVO" -> seminovo; outro -> `estado_nao_informado` |
| `corDescricao` | `cor` (Title Case) | vazia vira `"não informada"` |
| `saudeBateria` | `bateria_pct` | aceita fração (0.86) ou percentual (86); só seminovo |
| `tipoProdutoDescricao`, `snAcessorio`/`snPeca`/`snServico` | é celular? | só `celular` sem flags passa |
| `sku` | `sku` | sem SKU vira `MP-<id>` |
| `id` | `erp_produto_id` | necessário para criar orçamento depois |
| `obs` (antes de `|`) | filtro de loja | casa o começo com limite de palavra: filtro `Loja A` aceita `Loja A | vitrine`, não `Loja AB` |

### 6. Cliente MCP (`ClienteMercadoPhone`)

```mermaid
sequenceDiagram
    participant CH as Chamador
    participant CL as ClienteMercadoPhone
    participant ERP as Servidor MCP

    CH->>CL: chamar(ferramenta, args)
    CL->>CL: ferramenta na allowlist? (senao FerramentaNaoPermitida)
    opt primeira chamada (initialize, com Lock)
        CL->>ERP: POST initialize (key na query)
        ERP-->>CL: mcp-session-id
        CL->>ERP: notifications/initialized
    end
    CL->>ERP: POST tools/call (JSON-RPC 2.0)
    ERP-->>CL: JSON ou SSE (text/event-stream)
    alt HTTP 401/403 ou invalid_key/store_missing_api_token
        CL-->>CH: MercadoPhoneCredencialInvalida (retentavel=False)
    else HTTP 429 ou rate_limited
        CL->>CL: dorme retry-after (1 s padrao, max 60 s) e repete ate 3x
        CL-->>CH: MercadoPhoneLimiteExcedido (retentavel=True) se persistir
    else 5xx, timeout, rede, service_unavailable
        CL-->>CH: MercadoPhoneIndisponivel (retentavel=True)
    else validation_error, store_selection_required
        CL-->>CH: MercadoPhoneUsoIndevido (retentavel=False)
    else ok
        CL-->>CH: dict decodificado de content[0].text
    end
```

Pontos técnicos:

- Protocolo `2025-06-18`; a resposta pode vir como JSON puro ou SSE (`_decodificar_corpo` pega a mensagem cujo `id` bate com a requisição).
- `paginar` junta `items` de todas as páginas (`limit` máximo 300), para ao fim ou quando atinge `total`; teto de 1000 páginas.
- Resposta que é uma lista vira `{"items": lista, "total": n}`.
- **Chave**: vai na query `key`; é mascarada em `repr`/`str`, em mensagens de erro e, por um `logging.Filter`, nos loggers `httpx` e `httpcore` (que registrariam a URL inteira). O filtro registra a chave num `set` global de módulo.
- Hierarquia de erros: `ErroMercadoPhone` herda de `EstoqueIndisponivel` (por isso o caso de uso trata tudo como "ERP indisponível") mas com `retentavel=False` por padrão; só `MercadoPhoneIndisponivel` (e `MercadoPhoneLimiteExcedido`) são retentáveis.
- A fábrica `get_cliente_mercadophone()` (`infra/mercadophone.py`) é `lru_cache`: um cliente (e um `httpx.AsyncClient`) por processo. Sem chave levanta `MercadoPhoneNaoConfigurado`, que cada ponto de composição converte em "integração desligada".

### 7. Exportar o handoff para o ERP

Disparo: o gancho do handoff (`GanchosHandoff`, `infra/composicao.py:225`) roda **primeiro** o aviso ao vendedor e **depois** `ExportarHandoffParaErp`, porque a exportação precisa do vendedor já atribuído (para o `codigo_erp`). Só age se `conexao_erp.exportar_handoff = true` (escrita em sistema de terceiro, **desligada por padrão**).

```mermaid
sequenceDiagram
    participant HF as Handoff (gancho)
    participant EX as ExportarHandoffParaErp
    participant S1 as Sessao 1 (leitura)
    participant MD as montar_dados_pedido (pura)
    participant PM as PedidoMercadoPhone
    participant ERP as Mercado Phone
    participant S2 as Sessao 2 (gravacao)

    HF->>EX: handoff_solicitado(loja, lead, resumo)
    EX->>S1: conexao, lead, vinculo, vendedores, estoque (produtos)
    S1-->>EX: dados lidos (sessao fecha)
    EX->>MD: nome, telefone, estado.ultima_proposta, resumo, codigo_erp, produtos
    MD-->>EX: DadosHandoff + avisos
    EX->>PM: registrar_handoff(conexao, dados)  [sem sessao aberta]
    alt cliente ja vinculado
        PM->>PM: reaproveita cliente_id
    else
        PM->>ERP: list_customers(telefone, ultimos 8 digitos)
        alt telefone confere
            ERP-->>PM: id do cliente existente
        else
            PM->>ERP: create_customer(nome, telefone?)
        end
    end
    opt dados.orcamento nao e None
        PM->>ERP: list_payment_methods
        PM->>ERP: create_estimate (id se editar)
    end
    PM-->>EX: RegistroErp ou FalhaPedidoErp
    EX->>S2: vinculos.gravar(cliente_id, orcamento_id) + evento erp_handoff
```

Regras (`pedido_erp.py`, `pedido.py`, `exportar_handoff_erp.py`):

- **Nada é recalculado.** `montar_dados_pedido` lê `estado.ultima_proposta` (preço do aparelho, desconto total, `forma_escolhida`, troca avaliada) e reorganiza.
- **Pagamentos** por tipo da ficha: Pix (`valor_a_vista`), débito (`total_pago`), crédito (`total_pago` em `parcelas`), entrada + crédito (entrada em Pix + `total_pago - entrada` no crédito). Troca **avaliada** vira pagamento `APARELHO` com o valor da troca.
- **Orçamento só com proposta**, vendedor com `codigo_erp` numérico e SKU com `erp_produto_id`. Se faltar algo, vai **só o cliente** e o motivo vira aviso (`orçamento não criado: ...`).
- **Observação** do orçamento: motivo do handoff, aparelho, troca, proposta, pagamento, observações, pendências e a frase `"Pré-avaliação, valor final confirmado na loja."`.
- **Telefone**: só dígitos, e só em canal WhatsApp; webchat e Instagram criam cliente sem telefone. Nome vazio vira `"Cliente <canal> <4 últimos dígitos>"`.
- **Cliente existente**: busca pelos 8 últimos dígitos e confere com `mesmo_telefone` (ignora DDI 55 e formatação).
- **Forma de pagamento** é escolhida pelo **nome no cadastro do ERP** (sem acento, caixa alta): `PIX`, `DEBITO`, `CREDITO` (ou `CARTAO` sem `DEBITO`), `APARELHO`; só formas com `snAtivo == 1`; empate fica com o menor id. Forma não encontrada vira aviso e o pagamento fica fora do orçamento.
- **Editar em vez de duplicar**: se o lead já tem `erp_orcamento_id`, envia `id` no `create_estimate`.
- **Falha é contida**: vira `ResultadoExportacao(ok=False)`, log e evento `erp_handoff` no painel; o handoff e o aviso ao vendedor já aconteceram e nada é desfeito. O `cliente_id` que chegou a ser criado antes da falha é gravado no lead.
- **Nunca há transação aberta durante HTTP**: leitura e gravação usam sessões próprias e curtas (`AbrirExportacao`).

### 8. Importação de vendedores do ERP

`ImportarVendedoresErp.executar` (`application/config/vendedores_erp.py`):

- Identifica por `codigo_erp = str(id)`. Vendedor ativo e novo: cria com **peso 0** (fica fora da distribuição até a loja definir o peso). Existente com nome ou status diferente: atualiza **só nome e ativo**. Telefone e peso são do painel e a importação nunca mexe.
- Quem tem `codigo_erp` e sumiu do ERP (ou veio inativo) fica **inativo**, nunca apagado. Vendedor criado à mão (sem `codigo_erp`) nunca é desativado nem fundido por nome.
- Resposta vazia do ERP com vendedores locais do ERP -> `ErpRespostaVazia` (nada muda), porque desativaria todos.
- Nomes em CAIXA ALTA viram título (`nome_legivel`, partículas "de/da/do/das/dos/e" em minúsculas).
- Mensagens de erro são fixas: o texto da exceção original **nunca** chega ao painel.

### 9. Importação de planilhas xlsx

```mermaid
sequenceDiagram
    participant PN as Painel
    participant API as POST /importar/{tipo}
    participant IM as ImportarPlanilha
    participant LE as LeitorXlsx
    participant VA as application.config.validacao
    participant CU as CasosDeUsoConfig

    PN->>API: arquivo + modo (validar ou aplicar)
    API->>API: le ate 10 MB + 1 byte (acima: 422)
    API->>IM: executar(loja, tipo, bytes, modo)
    IM->>IM: loja existe? (senao LojaNaoEncontrada)
    IM->>LE: ler_troca / ler_taxas / ler_estoque
    LE-->>IM: entradas + origens (celulas) + erros de leitura
    IM->>VA: montar_tabela_troca / montar_taxas / montar_estoque / montar_config_preco
    VA-->>IM: erros de negocio (caminho lista[i].campo)
    IM->>IM: troca caminho pela celula de origem (ex.: estoque!F7)
    alt ha erros
        IM-->>API: RelatorioImportacao(ok=False, erros, resumo)
        API-->>PN: 422 com o relatorio
    else modo validar
        IM-->>API: ok=True, resumo (nao grava)
    else modo aplicar
        IM->>CU: atualizar_troca / atualizar_estoque / atualizar_preco + atualizar_taxas
        IM->>IM: commit unico (rollback se a gravacao falhar)
        IM-->>API: ok=True + resumo
    end
```

Detalhes:

- **Duas fases** no painel: `validar` nunca grava; `aplicar` valida tudo de novo antes de gravar e usa **uma transação** (`commit` no final; em exceção `rollback` e propaga).
- **Os três tipos**: `troca` (abas "Tabela de troca" e opcional "Outras marcas", com coluna Marca), `taxas` (abas de regras de preço e de taxas; grava preço **e** taxas), `estoque` (aba "Estoque"). A aba é achada por trecho do título normalizado; as colunas, por palavras-chave do cabeçalho normalizado (sem acento, minúsculo), então a ordem das colunas não importa.
- **Desconto máximo em % (M35, spec 024)**: a aba de regras da planilha de taxas aceita uma linha opcional "Desconto máximo (%)" (`leitor.py::_classificar_regra`: rótulo com `%` e `máximo` ou `teto`, antes da checagem do teto em reais; sem a linha o valor é nulo, sem erro). O modelo baixável (`modelos_xlsx.py`, `PERGUNTAS_REGRAS`) traz a linha e a aba "Como preencher" explica que ela vale no lugar do máximo em reais; o `docs/modelos/modelo-taxas.xlsx` foi regerado. Importar um modelo **sem** a linha zera o % da loja (o bloco de preço é gravado inteiro).
- **Resumos**: troca -> `linhas`, `apple`, `outras_marcas`; estoque -> `linhas`, `unidades`; taxas -> `taxas`, `regras` (bool).
- **Leitura tolerante** (`celulas.py`): decimais `10,54`, `R$ 3.100`, `3.100,50`, `5%`; capacidade `128`, `256GB`, `1TB` (1024 GB); sim/não (`s`, `n`, `true`, `1`...); desconto `SEM` (a loja não avalia aquele defeito: vai para avaliação na loja); `igual` numa bandeira usa a taxa da Mastercard. Linhas totalmente vazias são ignoradas. Arquivo inválido: `arquivo: O arquivo não é uma planilha .xlsx válida.`; abre com `data_only=True` (lê o valor, não a fórmula).
- **Erros** sempre com `caminho` = referência de célula (`troca!D7`) ou nome do campo, para o painel mostrar o problema exato.
- **Modelos**: `GET /modelos/{tipo}` gera o xlsx em memória (`modelos_xlsx.py`) com cabeçalho formatado, aba "Como preencher" e linhas pré-listadas (troca: um iPhone por modelo e capacidades típicas; taxas: parcelas 1 a 21 e Débito, bandeiras Mastercard, Visa, Elo, Hipercard e Amex). `scripts/gerar_modelos_xlsx.py` grava cópias em `docs/modelos/`.
- O estoque importado por planilha **substitui** o estoque da loja inteiro (`RepositorioEstoqueLocal.substituir`) e não preenche `erp_produto_id`.

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    subgraph Entradas
        PN["Painel (frontend)"]
        WK["Worker (cron 5 min)"]
        AG["Agente (ferramentas)"]
        HF["Handoff"]
    end
    subgraph Este_modulo["Estoque e ERP"]
        RT["Rotas: importacao, conexao_erp, vendedores_erp"]
        IP["ImportarPlanilha"]
        SY["SincronizarEstoqueErp"]
        ES["EstoqueConferidoAoVivo + EstoqueResiliente + PlanilhaAdapter"]
        EH["ExportarHandoffParaErp"]
        MP["Adaptadores Mercado Phone + ClienteMercadoPhone"]
    end
    PN --> RT
    RT --> IP
    RT --> SY
    WK --> SY
    AG --> ES
    HF --> EH
    IP --> CFG["application/config (CasosDeUsoConfig, validacao)"]
    CFG --> DB[("estoque_local, conexao_erp, vendedores, leads")]
    ES --> DB
    SY --> DB
    EH --> DB
    SY --> MP
    ES --> MP
    EH --> MP
    MP --> ERP["Mercado Phone (MCP)"]
    EH -. "evento erp_handoff" .-> PNL["Painel (eventos do lead)"]
```

| Quem | Usa deste módulo | Onde |
|---|---|---|
| Agente (`application/agente/ferramentas.py`) | `EstoquePort.buscar/obter` e o flag `desatualizado` | linhas ~314, ~501, ~613 |
| `infra/composicao.py` | `montar_estoque_do_agente`, `montar_sincronizar_estoque_erp`, `criar_sincronizador_erp`, `montar_exportar_handoff_erp`, `criar_pedido_erp`, `cliente_erp_ou_none` | linhas ~177 a 260, 340 a 375, 548 a 610 |
| `infra/worker.py` | `sincronizar_erp_cron` (cron `sincronizar_estoque_erp`, a cada 5 min, timeout 600 s, `unique=True`) | linhas 84 e 122 |
| `infra/dependencias.py` | `get_fonte_estoque_erp`, `get_sincronizar_estoque_erp`, `get_importador`, `get_gerador_modelo`, `get_configurar_conexao_erp`, `get_importar_vendedores_erp` | |
| Handoff ([atendimento-handoff.md](atendimento-handoff.md)) | `ExportarHandoffParaErp` como `AoSolicitarHandoff` (depois do aviso ao vendedor) | `infra/composicao.py:225` |
| Config da loja ([config-loja.md](config-loja.md)) | `CasosDeUsoConfig.atualizar_estoque/troca/preco/taxas`, `validacao.*`, repositórios de estoque, conexão e vendedores | |
| Domínio ([dominio.md](dominio.md)) | `ItemEstoque`, `filtrar`, `MapeamentoSku`, `parser_sku`, `oferta.motivo_nao_ofertavel`, `ConexaoErp` | `domain/estoque.py`, `domain/oferta.py`, `domain/conexao_erp.py` |
| ERP simulado ([erp-mock.md](erp-mock.md)) | Contrato HTTP consumido por `ErpSimuladoAdapter` | `adapters/outbound/estoque/erp_simulado.py` |

Documentação operacional do ERP real (passo a passo de conexão, medições de latência, o que é escrito no ERP): [../mercadophone.md](../mercadophone.md). Painel no dia a dia: [../painel.md](../painel.md).

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

### Variáveis de ambiente (`backend/app/infra/settings.py`, linhas 56 e 58)

| Variável | Padrão | Efeito |
|---|---|---|
| `MERCADOPHONE_MCP_URL` | `https://platform.mercadophone.tech/mcp/platform/` | Servidor MCP (não é segredo) |
| `MERCADOPHONE_API_KEY` | vazio | Chave do ERP. **Sem ela a integração inteira fica desligada**: cron não faz nada (um log na primeira vez), conferência ao vivo devolve `NAO_CONFERIDO`, exportação do handoff vira `FalhaPedidoErp` tipada sem rede, rotas de teste/sincronização devolvem 409 |

### Config da loja (tabela `conexao_erp`, painel Configurações, seção "Conexão com o ERP")

| Campo | Padrão | Regra |
|---|---|---|
| `system_unit_id` | obrigatório | > 0; unidade do Mercado Phone |
| `filtro_loja` | vazio | Quando duas lojas dividem a mesma unidade; texto antes de `|` no campo `obs` do item; espaços nas pontas são removidos, vazio vira `None` |
| `ativo` | `false` | Liga o cron e a conferência ao vivo (o botão "Sincronizar agora" ignora) |
| `intervalo_min` | 15 | 5 a 1440 minutos |
| `exportar_handoff` | `false` | Liga a criação de cliente e orçamento no ERP no handoff |
| `provedor` | `mercadophone` | único valor aceito (validado no domínio e por CHECK no banco) |

### Constantes no código (não configuráveis por env)

| Constante | Valor | Onde |
|---|---|---|
| Cache do estoque | 60 s | `EstoqueResiliente.cache_ttl_s` |
| Tentativas / timeout / backoff | 3 / 3,0 s / 0,2 s x 2^n + jitter | `EstoqueResiliente` |
| Timeout da conferência ao vivo | 2,0 s | `estoque_ao_vivo.TIMEOUT_PADRAO_S` |
| Timeout HTTP do cliente MCP | 15 s | `ClienteMercadoPhone.timeout_s` |
| Repetições por rate limit | 3, esperas de 1 s (padrão) até 60 s | `cliente.py` |
| Tamanho máximo da página MCP | 300 | `LIMITE_MAXIMO_PAGINA` |
| Tamanho máximo do upload de planilha | 10 MB | `importacao.py::TAMANHO_MAXIMO` |
| Tolerância do vencimento do cron | 60 s | `TOLERANCIA_CRON_S` |

## Testes (onde estão e o que cobrem)

Em `backend/tests/` (as regras do projeto: nada chama API paga; o ERP real nunca é chamado nos testes automáticos, só o ERP simulado local, e o teste é pulado se estiver fora).

| Arquivo | Cobre |
|---|---|
| `unit/application/test_estoque_resiliente.py` | cache, TTL, retry, backoff, timeout, fallback `desatualizado`, erro não retentável |
| `unit/application/test_estoque_ao_vivo.py` | vendido/preço mudou/ERP fora/timeout/credencial recusada/sem conexão |
| `unit/application/test_sincronizar_estoque_erp.py` | sincronização, rejeição de leitura vazia, duplicados, falha mantém estoque, vencidas por unidade |
| `unit/application/test_exportar_handoff_erp.py` | exportação, avisos, falha contida, edição de orçamento |
| `unit/application/test_conexao_erp.py`, `unit/domain/test_conexao_erp.py` | validação e `sincronizacao_vencida` |
| `unit/config/test_importar_vendedores_erp.py` | regras de criação/atualização/desativação de vendedores |
| `unit/adapters/test_mercadophone_{cliente,mapear,fonte,conferencia,pedido,vendedores}.py` | cliente MCP (SSE, rate limit, máscara da chave, allowlist), mapeamento, paginação, conferência, pedido, vendedores |
| `unit/adapters/test_erp_simulado.py` | `ErpSimuladoAdapter` com ERP falso (`tests/erp_falso.py`, respx) |
| `unit/importacao/test_{importar,leitor,modelos}.py` | importação, leitura de células e planilhas, modelos gerados |
| `unit/infra/test_mercadophone_fabrica.py`, `test_worker_erp.py` | fábrica do cliente e cron do worker |
| `unit/scripts/test_mercadophone_smoke.py` | smoke só usa `list_*` |
| `contract/estoque_contrato.py` + `test_{erp_simulado,planilha,resiliente}_contrato.py` | **mesma suíte** para todos os adaptadores de `EstoquePort` |
| `integration/test_conexao_erp_{sql,api}.py`, `test_sincronizacao_erp{,_api}.py`, `test_estoque_ao_vivo_sql.py`, `test_estoque_local_erp_id.py`, `test_exportar_handoff_erp_sql.py`, `test_vendedores_erp_{sql,api}.py`, `test_importacao{,_api}.py` | Postgres de teste (porta 5433), rotas HTTP e repositórios |
| `integration/test_erp_simulado_real.py` | `ErpSimuladoAdapter` contra o [ERP simulado](erp-mock.md) real em `localhost:8090` (pula se estiver fora) |
| `tests/mercadophone_falso.py` | servidor MCP falso usado pelos testes |

Comandos: `cd backend && uv run pytest -m "not integration" -n auto` (rápidos) ou `uv run pytest` (precisa do Postgres de teste).

### Scripts

| Script | Uso |
|---|---|
| `scripts/mercadophone_smoke.py` | `cd backend && uv run python scripts/mercadophone_smoke.py [--unidade N] [--filtro-loja "Loja A"]... [--conferir N]`. **Só leitura**: lista as unidades da chave (`list_my_stores`), lê o inventário uma vez e, por filtro, imprime lidos/importados/outra loja/descartes por motivo e duração; com `--conferir N` confere ao vivo os N primeiros itens. Não grava no banco, não imprime a chave; sem chave sai com código 2. Usa dados reais do ERP da loja: rode só com a chave no `.env` |
| `scripts/gerar_modelos_xlsx.py` | `cd backend && PYTHONPATH=. uv run python scripts/gerar_modelos_xlsx.py`. Regera `docs/modelos/modelo-{troca,taxas,estoque}.xlsx` (sobrescreve) |

## Pegadinhas e dívidas técnicas

- **Não existe circuit breaker.** O brief e a conversa falam em "retry/circuit/cache", mas só há cache TTL + retry com backoff + timeout + fallback. Com o ERP simulado fora, cada busca gasta até 3 tentativas x 3 s mais esperas. Em produção isso é mitigado porque o `EstoqueResiliente` envolve o banco local, não o ERP.
- **`ErpSimuladoAdapter` não está ligado na composição de produção.** `montar_estoque_do_agente` usa `PlanilhaAdapter(FonteEstoqueLocalSql)`. O adaptador do ERP simulado só aparece em testes (contrato e integração). O nome `PlanilhaAdapter` engana: ele lê o `estoque_local` seja qual for a origem (planilha, painel ou sincronização do ERP).
- **Nomes de exceção duplicados.** `ErpNaoConfigurado` existe em `application/estoque_erp.py` (herda de `Exception`) e em `application/config/vendedores_erp.py` (herda de `ErroIntegracaoErp`); `erros.py` importa a segunda com alias `VendedoresErpNaoConfigurado` e cadastra handlers separados. `ErpCredencialInvalida` também existe duas vezes (`estoque/erp_simulado.py`, subclasse de `EstoqueIndisponivel`, e `vendedores_erp.py`). Fácil importar o errado.
- **Planilha e ERP se sobrescrevem.** `substituir` apaga todo o `estoque_local` da loja. Uma loja com conexão ERP **ativa** perde o estoque importado por planilha na próxima rodada do cron (até 15 min), e uma importação de planilha apaga o `erp_produto_id` das linhas, o que faz o handoff exportar **só o cliente** (aviso "SKU sem produto do ERP") até a próxima sincronização.
- **A conferência ao vivo grava no banco no meio da conversa** (`atualizar_linha` + `commit` da sessão do agente). Um SKU "vendido" é **removido** do `estoque_local`; só reaparece na próxima sincronização. Se o ERP devolver item sem preço por engano, o aparelho some até o cron.
- **Respostas de escrita do ERP não foram validadas no servidor real.** `pedido.py` documenta que `create_customer`/`create_estimate` foram conferidos só no `tools/list`; o id criado é lido de forma tolerante (`id` no topo, em `data` ou `item`). Dinheiro vai como `float` com 2 casas na borda do protocolo JSON (única exceção à regra de `Decimal`).
- **Estado global em módulo**: `_CHAVES_MASCARADAS` (cliente) e `_ja_avisou` (conferência) são `set` globais que nunca esvaziam; `get_cliente_mercadophone` é `lru_cache` (uma chave por processo, trocar `.env` exige reiniciar API e worker). O cliente MCP guarda `_session_id` e `_proximo_id` sem proteção além do lock do `initialize`.
- **Cache do `EstoqueResiliente` sem limite nem invalidação.** O dict cresce por combinação de (loja, modelo, capacidade, cor) e o fallback devolve entrada **mesmo muito antiga** marcada `desatualizado`. Como o cache fica no objeto montado por turno (`montar_estoque_do_agente` cria um `EstoqueResiliente` novo a cada montagem), na prática o cache de 60 s só ajuda dentro de um mesmo turno, e `MetricasEstoque` não é lida por ninguém.
- **`GET /modelos/{tipo}` é público** (sem `loja_autorizada`) de propósito: é o modelo em branco. O resto do roteador de importação exige a sessão da loja.
- **`linha_de_item`** (`estoque_ao_vivo.py`) é exportada mas não é usada em código de produção (só aparece como definição); candidato a remoção.
- **Divergência de leitura do relatório**: `outra_loja` não entra em `descartados`, por desenho. Quem somar `importados + descartados` não chega a `lidos` quando há filtro de loja.
- **Ordem do gancho do handoff é frágil**: a exportação depende de a atribuição do vendedor já ter acontecido. A ordem é garantida só pela lista em `montar_gancho_handoff`/`criar_gancho_handoff`; inverter quebra o `codigo_erp` (o orçamento sai só com cliente).

## Specs relacionadas

- [011-catalogo-cadastro](../specs/011-catalogo-cadastro/prd.md) — a conferência ao vivo (`EstoqueConferidoAoVivo`) unifica a cor antes de comparar e não regrava a cor crua do ERP (#252) ([tech-spec](../specs/011-catalogo-cadastro/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md) — linha opcional "Desconto máximo (%)" na planilha de taxas (`leitor.py`, `modelos_xlsx.py`) e `modelo-taxas.xlsx` regerado (#406) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
