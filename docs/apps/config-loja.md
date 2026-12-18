# Configuração da loja

> Código: `backend/app/application/config/` (exceto `conexao_erp.py` e `vendedores_erp.py`, que estão em [estoque-erp.md](estoque-erp.md)), `backend/app/adapters/inbound/http/config.py`, `backend/app/adapters/inbound/http/schemas_config.py`. Persistência em `backend/app/adapters/outbound/db/config.py`.

## Visão geral (para quem não é técnico)

Antes de o agente de IA atender o primeiro cliente, a loja precisa "ensinar" ao sistema como ela trabalha. Esse conjunto de ajustes é a **configuração da loja**. Pense numa **ficha de admissão de um vendedor novo**: nome da loja, endereço e horários, quanto de desconto ele pode dar, quantas vezes pode parcelar, quais formas de pagamento a loja aceita, quanto a maquininha cobra de taxa, quanto a loja paga por um iPhone usado, o que tem em estoque e quem são os vendedores humanos que recebem os clientes quando a IA passa a bola.

Os blocos de configuração são:

| Bloco | O que a loja informa | Para que serve |
|---|---|---|
| **Perfil** | Nome de exibição, tom de voz (legado: não é mais perguntado no painel), endereço, horários (desde a spec 053 só leitura aqui: quem muda é o bloco **Horário da loja**), WhatsApp de contato, se responde também em áudio, garantia (do novo e do seminovo), se emite nota fiscal (e a observação), entrega por motoboy, nome e papel do atendente, programa de indicação e "outras informações" (texto livre) | A IA se apresenta e informa endereço/horários; o tom entra no prompt, **exceto** quando está vazio/só espaços ou quando a loja tem um perfil de atendimento vigente (a linha `Tom de voz:` sai e o bloco "Voz da loja" a substitui; ver [perfil-atendimento.md](perfil-atendimento.md)) |
| **Horário da loja** (spec 053) | Os 7 dias da semana (aberto ou fechado, hora de abrir e de fechar) e uma observação curta ("Feriados: fechado"). Tem painel próprio em Ajustes, não faz mais parte do formulário do perfil | A IA informa o horário certo, sabe se a loja está aberta, valida a retirada e o Desempenho mostra o que ela atendeu com a loja fechada |
| **Regras de preço** | Máximo de parcelas, se repassa a taxa ao cliente, desconto no Pix, **regra do débito** (preço normal, com a taxa da maquininha ou com X% de desconto), entrada + cartão, teto (em reais ou, desde o M35, em % do preço) e degrau do desconto, "oportunidade única" | O código calcula propostas e libera descontos (a IA nunca inventa valor) |
| **Pagamento** | Pix, débito e crédito ligados ou não; chave Pix (tipo, chave, favorecido); **moedas aceitas além do real** (dólar, guarani, peso) | A IA só oferece o que a loja aceita, entrega a chave Pix ao fechar e responde "aceita dólar?" sem converter valores |
| **Taxas** | Taxa da maquininha por parcela (1x a 21x e débito) e por bandeira | Calcula o valor da parcela e do repasse |
| **Tabela de troca** | Quanto a loja paga por cada aparelho usado e quanto desconta por defeito (tela, traseira, carcaça, bateria) | Avalia o usado do cliente |
| **Estoque local** | Aparelhos, cor, condição, preço no Pix, quantidade, bateria | Estoque "digitado/importado" (alternativa ao ERP) |
| **Mapeamento de SKU** | Tradução do código do ERP para modelo/capacidade/cor | Casa o item do ERP com o catálogo do agente |
| **Vendedores** | Nome, telefone, percentual de distribuição, ativo | Quem recebe os leads (soma dos ativos = 100%) |

Há ainda o **checklist de onboarding**: uma lista de 8 itens ("Perfil da loja", "Vendedores e distribuição", "Regras de preço", ...) que diz o que já está pronto e o que falta, para o lojista saber se pode ligar o atendimento.

**Regra de ouro: a configuração é lida a cada turno da conversa.** Se o lojista mudar o teto de desconto no painel e salvar, a próxima mensagem que o cliente mandar já é respondida com a regra nova. Não há cache nem "publicar configuração".

## Responsabilidades

- Receber as configurações pelo painel (REST), **validar campo a campo** (com mensagem em português por célula) e só então gravar. Nada inválido chega ao banco nem ao domínio.
- Converter entradas "primitivas" (números, textos) em objetos do domínio (`RegrasPreco`, `PoliticaDesconto`, `TabelaTaxas`, `TabelaTroca`, `ChavePix` ...) que já garantem suas invariantes.
- Servir de **leitor único de configuração** para o agente, o follow-up e as ferramentas (`obter_perfil`, `obter_preco`, `obter_pagamento`, `obter_taxas`, `obter_troca`, `obter_estoque`).
- Calcular o **checklist de onboarding**.
- **Não** decide regra de negócio (preço, desconto, troca): isso é do domínio ([dominio.md](dominio.md)). Aqui só se valida e se persiste.

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/config/modelos.py` | Agregados e tipos da aplicação: `PerfilLoja`, `ConfigPreco`, `ConfigPagamento`, `PagamentoLoja`, `Moeda` (M23: `dolar`, `guarani`, `peso`), `LinhaEstoqueLocal`, `LinhaMapeamentoSku`, `ItemChecklist`, `VendedorLoja`; erros `ErroCampo`, `ErrosDeValidacao`, `LojaNaoEncontrada`; constante `CONDICOES` |
| `backend/app/application/config/entradas.py` | Comandos de entrada (dataclasses frozen, valores primitivos ainda não validados): `EntradaPreco`, `EntradaPagamento`, `EntradaTaxa`, `EntradaLinhaTroca`, `EntradaLinhaEstoque`, `EntradaLinhaMapeamento`, `EntradaVendedor` |
| `backend/app/application/config/validacao.py` | Funções puras que **validam e montam** os objetos de domínio coletando todos os erros (`validar_perfil`, `montar_config_pagamento`, `montar_config_preco`, `montar_taxas`, `montar_tabela_troca`, `montar_estoque`, `montar_mapeamento`, `validar_vendedores`). Também usadas pela importação de planilhas |
| `backend/app/application/config/casos_de_uso.py` | `CasosDeUsoConfig`: orquestra "loja existe? → valida → grava" para cada bloco e calcula o checklist |
| `backend/app/application/horario_loja.py` | Spec 053: `ConfigurarHorarioLoja` (`obter` e `atualizar`), porta `RepositorioHorarioLoja` (`obter`, `salvar`), `HorarioDaLoja` e `EntradaHorarioLoja`; erros de domínio viram `ErrosDeValidacao` (422 por campo) |
| `backend/app/adapters/inbound/http/{horario_loja,schemas_horario_loja}.py` | Spec 053: router `/lojas/{loja_id}/config/horario-loja` (guarda `loja_autorizada_admin_altera`) e os schemas `DiaHorarioLojaSchema`, `HorarioLojaEntradaSchema`, `HorarioLojaSchema` |
| `backend/app/application/config/portas.py` | Portas (`Protocol`): `RepositorioLojas` (`criar`, `existe`; a leitura do nome, feita para o chat público, foi removida por falta de uso), `RepositorioConfigLoja`, `RepositorioEstoqueLocal`, `RepositorioMapeamentoSku`, `LeitorVendedores`/`RepositorioVendedores`, `RepositorioConexaoErp`, `IntegracaoEstoque` (+ `SemIntegracaoEstoque`) |
| `backend/app/application/config/memoria.py` | Implementações em memória das portas para testes unitários, mais `MemoriaIntegracaoEstoque` e uma fábrica de `CasosDeUsoConfig` em memória |
| `backend/app/adapters/inbound/http/config.py` | Router FastAPI (`/lojas/{loja_id}/config/*` e `/lojas/{loja_id}/onboarding/checklist`), conversões domínio -> schema |
| `backend/app/adapters/inbound/http/schemas_config.py` | Schemas Pydantic de entrada/saída (tipagem frouxa de propósito; as regras ficam nos casos de uso) |
| `backend/app/adapters/outbound/db/config.py` | Adaptadores SQL: `RepositorioLojasSql`, `RepositorioConfigLojaSql`, `RepositorioHorarioLojaSql` (spec 053: só o horário do `perfil_loja`), `RepositorioEstoqueLocalSql`, `RepositorioMapeamentoSkuSql`, `RepositorioVendedoresSql` |
| `backend/app/infra/composicao.py` (`montar_casos_config`, ~linha 102) | Liga os casos de uso aos repositórios SQL |
| `backend/app/infra/dependencias.py` (`get_casos_config`) | Injeta `CasosDeUsoConfig` nas rotas |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

Cada bloco vira uma tabela (detalhes de colunas, índices e constraints em [../database.md](../database.md)):

| Bloco | Tabela | Forma | Observações |
|---|---|---|---|
| Perfil | `perfil_loja` | 1 linha por loja (PK = `loja_id`) | `horarios` é JSONB (`{"seg-sex": "9h-18h"}`); `whatsapp_contato` é `String(32)`; `nota_fiscal` é booleano de 3 estados (nulo = não informou); M23 acrescentou `nota_fiscal_observacao`, `garantia_novo`, `garantia_seminovo` e `outras_informacoes` |
| Regras de preço | `regras_preco` | 1 linha por loja | CHECK `max_parcelas` entre 1 e 21; CHECK do tipo de desconto Pix; M23: `regra_debito` (CHECK nos 3 valores, padrão `com_taxa`) e `desconto_debito_pct` (CHECK 0 a menos de 100); M27: `sem_juros_ate` (padrão 1, CHECK `>= 1`) |
| Pagamento | `pagamento_loja` | 1 linha por loja; **sem linha = padrão** (Pix, débito e crédito aceitos, sem chave, só real) | Os 3 campos da chave Pix andam juntos (CHECK); `moedas` (M23) é um array com as moedas além do real |
| Taxas | `taxas` | N linhas por loja, única por (`loja_id`, `chave`, `bandeira`) | `chave` = `'1'..'21'` ou `'debito'`; `taxa_pct` NULL = "igual" (usa a Mastercard) |
| Troca | `tabela_troca` | N linhas por loja, ordenadas por `posicao` | "SEM" = coluna `desconto_x` NULL + `desconto_x_sem` true |
| Opção da troca | `troca_loja` (M38) | 1 linha por loja (PK = `loja_id`); **sem linha = desmarcada** | `mostrar_valor_troca` (boolean, padrão `false`): a IA pode dizer quanto vale o aparelho da troca |
| Estoque local | `estoque_local` | N linhas por loja, ordenadas por `posicao` | `erp_produto_id` só nas linhas sincronizadas do ERP |
| Mapeamento SKU | `mapeamento_sku` | N linhas por loja | |
| Vendedores | `vendedores` | N linhas por loja | Nunca se apaga: só `ativo=false` (leads e conversas referenciam o vendedor) |

Estratégia de gravação: **substituição total** nos blocos de lista (taxas, troca, estoque, mapeamento): o `PUT` apaga as linhas da loja e reinsere o que veio. Em vendedores, a substituição mantém ids, cria os novos e desativa os ausentes.

### Objetos de domínio produzidos

```mermaid
graph TD
    EP["EntradaPreco"] -->|montar_config_preco| CP["ConfigPreco"]
    CP --> RP["RegrasPreco<br/>max_parcelas, repassa_taxa,<br/>desconto_pix, aceita_entrada_mais_cartao,<br/>regra_debito, desconto_debito_pct,<br/>sem_juros_ate"]
    CP --> PD["PoliticaDesconto<br/>teto, degrau, teto_pct"]
    CP --> RO["RegraOportunidadeUnica<br/>ativa, dias_minimos, valor, conta_no_teto"]
    EPG["EntradaPagamento"] -->|montar_config_pagamento| CPG["ConfigPagamento<br/>aceita_pix/debito/credito + ChavePix + moedas"]
    CPG --> PL["PagamentoLoja<br/>(formas, chave Pix, moedas)"]
    CP -->|aceita_entrada_mais_cartao| PL
    PL --> FA["FormasAceitas + ChavePix"]
    ET["EntradaTaxa[]"] -->|montar_taxas| TT["TabelaTaxas"]
    ELT["EntradaLinhaTroca[]"] -->|montar_tabela_troca| TTR["TabelaTroca<br/>linhas_apple + linhas_outras_marcas"]
    ELE["EntradaLinhaEstoque[]"] -->|montar_estoque| LE["LinhaEstoqueLocal[]"]
    ELM["EntradaLinhaMapeamento[]"] -->|montar_mapeamento| LM["LinhaMapeamentoSku[]"]
```

`entrada + cartão` é guardado **uma única vez**, em `regras_preco.aceita_entrada_mais_cartao`. A visão de pagamento (`PagamentoLoja.formas.entrada_mais_credito`) é derivada: só vale se o crédito também estiver ligado (`FormasAceitas.de`, `backend/app/domain/formas_pagamento.py`).

## Interfaces (rotas: método/rota → handler → o que faz)

Todas as rotas vivem em um único `APIRouter(tags=["config"], dependencies=[Depends(loja_autorizada)])` (`backend/app/adapters/inbound/http/config.py:44`). Isto exige sessão válida **e** que o `loja_id` da URL seja o da sessão (ver [auth.md](auth.md)). Todo `PUT` faz `commit` da sessão depois do caso de uso; o `GET` nunca grava.

| Método e rota | Handler | Caso de uso | O que faz |
|---|---|---|---|
| `GET /lojas/{loja_id}/config/perfil` | `obter_perfil` | `obter_perfil` | Perfil, ou `null` se ainda não preenchido |
| `PUT /lojas/{loja_id}/config/perfil` | `atualizar_perfil` | `atualizar_perfil_sem_horario` | Valida e grava o perfil **preservando** `horarios` e `horario_observacao` já salvos: o `horarios` do corpo é ignorado (spec 053) |
| `GET /lojas/{loja_id}/config/horario-loja` | `obter_horario_loja` (`horario_loja.py`) | `ConfigurarHorarioLoja.obter` | A grade da loja: `cadastrado`, 7 `dias` (`aberto`, `inicio`, `fim` em `HH:MM`), `observacao` e `texto_antigo`. Ver a seção "Horário da loja em grade" |
| `PUT /lojas/{loja_id}/config/horario-loja` | `atualizar_horario_loja` (`horario_loja.py`) | `ConfigurarHorarioLoja.atualizar` | Valida os 7 dias e grava `horarios` (canônico) e `horario_observacao`. 200 com o mesmo corpo do `GET`; 422 por campo (`dias[3].fim`, `dias`, `observacao`); 404 loja |
| `GET /lojas/{loja_id}/config/preco` | `obter_preco` | `obter_preco` | Regras de preço, ou `null` |
| `PUT /lojas/{loja_id}/config/preco` | `atualizar_preco` | `atualizar_preco` | Valida e grava regras, política de desconto e oportunidade única |
| `POST /lojas/{loja_id}/config/preco/exemplo` | `exemplo_preco` | `exemplo_preco` | **Não grava nada** (spec 019, M31). Recebe o formulário de preço como está na tela + `preco_exemplo` e devolve o "Como o cliente vai ver" (ver abaixo). 422 com os erros de campo (inclusive `preco_exemplo`) |
| `GET /lojas/{loja_id}/config/pagamento` | `obter_pagamento` | `obter_pagamento` | Formas aceitas + chave Pix (padrão se nada gravado) |
| `PUT /lojas/{loja_id}/config/pagamento` | `atualizar_pagamento` | `atualizar_pagamento` | Grava formas e chave Pix; devolve a visão completa |
| `GET /lojas/{loja_id}/config/taxas` | `obter_taxas` | `obter_taxas` + `estado_taxas` | Tabela de taxas, ordenada por chave e bandeira, mais `origem` (`erp` ou `planilha`), `sincronizadas_em` e `avisos` (spec 038) e `erp_conectado` (spec 061: conexão salva e chave colada; decide se o painel mostra o botão de puxar; o `PUT` aceita e ignora o campo; ver [estoque-erp.md](estoque-erp.md#11-taxas-da-maquininha-vindas-do-erp-spec-038)) |
| `PUT /lojas/{loja_id}/config/taxas` | `atualizar_taxas` | `atualizar_taxas` | Substitui a tabela inteira. **409 `taxas_do_erp`** (`TaxasVemDoErp`) enquanto a tabela vier do ERP: nada é validado nem gravado |
| `GET /lojas/{loja_id}/config/troca` | `obter_troca` | `obter_troca` | Tabela de troca (Apple primeiro, depois outras marcas) e `mostrar_valor_troca` (sempre `true`/`false`) |
| `PUT /lojas/{loja_id}/config/troca` | `atualizar_troca` | `atualizar_troca` | Substitui a tabela inteira; `mostrar_valor_troca` ausente ou `null` **mantém** a opção gravada (spec 028) |
| `GET /lojas/{loja_id}/config/estoque` | `obter_estoque` | `obter_estoque_da_loja` | Estoque local e a `origem` (`erp` quando a loja tem conexão com o ERP salva, senão `loja`; spec 058). Schema de saída `EstoqueSaidaSchema` |
| `PUT /lojas/{loja_id}/config/estoque` | `atualizar_estoque` | `atualizar_estoque` | Substitui o estoque local inteiro. **409 `estoque_do_erp`** (`EstoqueVemDoErp`) com conexão ERP salva: nada é validado nem gravado (spec 058) |
| `GET /lojas/{loja_id}/config/mapeamento-sku` | `obter_mapeamento` | `obter_mapeamento` | Mapeamento de SKU |
| `PUT /lojas/{loja_id}/config/mapeamento-sku` | `atualizar_mapeamento` | `atualizar_mapeamento` | Substitui o mapeamento inteiro |
| `GET /lojas/{loja_id}/config/vendedores` | `obter_vendedores` | `obter_vendedores` | Vendedores (inclusive inativos) |
| `PUT /lojas/{loja_id}/config/vendedores` | `atualizar_vendedores` | `atualizar_vendedores` | Substitui a lista: mantém ids, cria novos, desativa ausentes. Desde a spec 046, quem foi desativado perde o login de papel `vendedor` ligado a ele (e as sessões): `CasosDeUsoConfig.ao_desativar_vendedores`, ligado por `get_casos_config` ([auth.md](auth.md)) |
| `GET /lojas/{loja_id}/onboarding/checklist` | `checklist` | `checklist` | Os 8 itens de onboarding |

Rotas de configuração que **não** estão aqui (pertencem a outros módulos, mas usam a mesma tag/autorização): `/config/followup` ([atendimento-handoff.md](atendimento-handoff.md); desde o M21 também guarda `retorno_ia_minutos`, o prazo do retorno automático da IA, e, desde o M42, as opções `retorno_apos_fala_vendedor`, `retorno_cliente_calado` e `retorno_calado_minutos`), `/config/horario-ia` ([horario-ia.md](horario-ia.md), spec 034: em que horas a IA atende), conexão com ERP e vendedores do ERP ([estoque-erp.md](estoque-erp.md)), importação de planilhas ([estoque-erp.md](estoque-erp.md)).

### Schemas (`schemas_config.py`)

Dinheiro e percentuais trafegam como `Decimal` (JSON: string `"3100.00"`; na entrada aceita número ou string; `allow_inf_nan=False`).

| Schema | Campos |
|---|---|
| `PerfilSchema` | `nome_exibicao` (obrigatório), `tom_de_voz`, `endereco`, `horarios` (dict texto->texto), `whatsapp_contato`, `responder_em_audio` (padrão `true`), `garantia` (texto antigo), `entrega_motoboy`, `entrega_observacao`, `nome_atendente`, `papel_atendente`, `comandos_cliente_ativos` (padrão `true`), `programa_indicacao` e, desde o M23, `nota_fiscal` (`true`/`false`/`null`), `nota_fiscal_observacao`, `garantia_novo`, `garantia_seminovo`, `outras_informacoes` (todos opcionais) |
| `HorarioLojaSchema` (spec 053) | `dias` (7 `DiaHorarioLojaSchema`: `aberto`, `inicio`, `fim`; hora sem segundos), `observacao` (até 200) e, só na saída, `cadastrado` e `texto_antigo`. A entrada é `HorarioLojaEntradaSchema` (os dois primeiros campos) |
| `PrecoSchema` | `max_parcelas`, `repassa_taxa`, `desconto_pix_tipo` (`nenhum`/`percentual`/`valor`), `desconto_pix_valor`, `aceita_entrada_mais_cartao`, `desconto_teto`, `desconto_teto_pct` (M35, número ou `null`: teto em % do preço; `null` = vale `desconto_teto` em reais), `desconto_degrau`, `oportunidade_ativa`, `oportunidade_dias_minimos`, `oportunidade_valor`, `oportunidade_conta_no_teto` (padrão `false`), `regra_debito` (`normal`/`com_taxa`/`desconto`, padrão `com_taxa`) `desconto_debito_pct` (padrão 0; só com `desconto`) e `sem_juros_ate` (M27, inteiro, padrão 1: crédito sem taxa até N parcelas; 1 = sem parcelamento sem juros) |
| `PagamentoIn` | `aceita_pix`, `aceita_debito`, `aceita_credito` (padrão `true`), `chave_pix_tipo` (`cpf`, `cnpj`, `email`, `telefone`, `aleatoria`), `chave_pix`, `chave_pix_favorecido`, `moedas` (lista de `dolar`/`guarani`/`peso`; padrão vazia = só real) |
| `PagamentoSchema` (saída) | tudo de `PagamentoIn` + `aceita_entrada_mais_credito` (**somente leitura**, derivada das regras de preço) |
| `TaxasSchema` / `TaxaSchema` | `taxas[]` com `chave` (int 1..21 ou `"debito"`), `bandeira`, `taxa_pct` (`null` = igual à Mastercard). Spec 038, **somente leitura** (o `PUT` os ignora): `origem` (`erp`/`planilha`, padrão `planilha`), `sincronizadas_em` (datetime ou `null`) e `avisos` (lista de textos) |
| `TrocaSchema` / `LinhaTrocaSchema` | `marca` (padrão `Apple`), `modelo`, `capacidade_gb`, `valor_sem_detalhes`, para cada peça (`tela`, `traseira`, `carcaca`, `bateria`) um par `desconto_x` + `desconto_x_sem`, e `limite_bateria_pct` Mais `mostrar_valor_troca` (`bool \| None`, padrão `None`) no `TrocaSchema`, nos dois sentidos (spec 028) |
| `EstoqueSchema` / `LinhaEstoqueSchema` | `sku`, `marca`, `modelo`, `capacidade_gb`, `cor`, `condicao`, `preco_pix`, `quantidade`, `bateria_pct` |
| `MapeamentoSchema` / `LinhaMapeamentoSchema` | `sku_externo`, `marca`, `modelo`, `capacidade_gb`, `cor`, `condicao` |
| `VendedoresIn` / `VendedorIn` | `id` (ausente = novo), `nome`, `telefone`, `peso_percentual`, `ativo` |
| `VendedoresSchema` / `VendedorSchema` | idem + `codigo_erp` (id no Mercado Phone; ausente = criado à mão) |
| `ExemploPrecoIn` | tudo de `PrecoSchema` + `preco_exemplo` (padrão `3000`; precisa ser > 0) |
| `ExemploPrecoSchema` (saída) | `preco`, `pix`, `debito` (`null` se a loja não aceita débito ou falta taxa do débito), `parcela_maxima` e `sem_juros` (`ParcelaExemploSchema`: `parcelas`, `valor_parcela`; ou `null`) e `depende_de_taxas` |
| `ChecklistSchema` / `ItemChecklistSchema` | `itens[]` com `chave`, `rotulo_ptbr`, `completo`, `detalhe` |
| `LojaIn` / `LojaOut` | **Sem uso**: o `POST /lojas` não existe mais (ver pegadinhas) |

## Fluxos principais (com diagramas)

### Exemplo de preço sem salvar (`POST /config/preco/exemplo`)

O painel mostra, ao lado do formulário de preço, o cartão **"Como o cliente vai ver"**: o mesmo preço de exemplo nas formas de pagamento da loja, **com as regras que estão na tela, ainda não salvas**. É a calculadora do domínio, nunca uma conta no front.

- `CasosDeUsoConfig.exemplo_preco(loja_id, entrada, preco_exemplo)` valida a entrada com `montar_config_preco` (os mesmos erros do `PUT`) e confere `preco_exemplo` (finito, > 0 e de ao menos R$ 0,01). **Erros das regras e do preço saem juntos num único 422.** Em seguida lê as **taxas e a forma de pagamento já salvas** (`obter_taxas`, `obter_config_pagamento`; só `aceita_debito` é usado) e chama `exemplo_preco` do domínio. O router não faz `commit`.
- `domain/pagamento.py: exemplo_preco(preco, regras, taxas, *, aceita_debito) -> ExemploPreco`: Pix via `calcular_pagamento(..., PixDinheiro())`; débito só se a loja aceita (`TaxaNaoCadastrada` vira `None` + `depende_de_taxas`); `parcela_maxima` por `parcela_ate` (**maior taxa entre as bandeiras**, sem desconto nem troca, como a IA); `sem_juros` só com `repassa_taxa` e `sem_juros_ate >= 2` (N parcelas de preço/N). Nunca levanta `TaxaNaoCadastrada`: `depende_de_taxas` é verdadeiro quando repassa a taxa e falta taxa para o crédito (e `max_parcelas > 1`) ou para o débito com taxa.
- A rota está em `ESCRITAS_DO_ADMIN` de `test_rotas_protegidas.py` (é `POST`, mas só calcula: o admin geral pode chamá-la, como as demais rotas de config). O front chama com debounce de 400 ms ([frontend.md](frontend.md)).

### Salvar uma configuração (exemplo: regras de preço)

```mermaid
sequenceDiagram
    autonumber
    participant P as Painel (frontend)
    participant R as Router config.py
    participant A as loja_autorizada
    participant C as CasosDeUsoConfig
    participant V as validacao.py
    participant D as Dominio (RegrasPreco...)
    participant DB as RepositorioConfigLojaSql
    P->>R: PUT /lojas/{id}/config/preco
    R->>A: cookie de sessao + loja da URL
    A-->>R: ok (senao 401/403)
    R->>R: PrecoSchema (Pydantic: tipos)
    R->>C: atualizar_preco(loja_id, EntradaPreco)
    C->>DB: lojas.existe(loja_id)
    alt loja nao existe
        C-->>P: LojaNaoEncontrada -> 404
    end
    C->>V: montar_config_preco(entrada)
    V->>D: constroi RegrasPreco, PoliticaDesconto, RegraOportunidadeUnica
    alt algum campo invalido
        V-->>P: ErrosDeValidacao -> 422 {"erros":[{"caminho","mensagem"}]}
    end
    C->>DB: salvar_config_preco (flush)
    R->>DB: sessao.commit()
    R-->>P: 200 PrecoSchema (o que foi gravado)
```

### Horário da loja em grade (spec 053)

**Visão leiga:** o horário da loja deixou de ser um texto que cada dono escrevia do seu jeito e virou uma **agenda de 7 dias**. A loja marca, dia a dia, se abre e em que horas; escreve, se quiser, uma observação ("Feriados: fechado"). Com isso a IA informa o horário certo, a retirada e o retorno da IA respeitam o expediente, e o Desempenho mostra o que a IA atendeu enquanto a loja estava fechada. Quem já tinha um texto legível ("Segunda a sexta: 9h às 19h; Domingo e feriados: Fechado") **foi convertido sozinho** pela migration; quem tinha algo que o sistema não entende vê um aviso e refaz a grade.

**Onde fica salvo:** na mesma tabela do perfil, `perfil_loja`. `horarios` (JSONB) continua `dia -> texto`, mas agora só no formato canônico `{"seg": "09:00-18:00", "sab": "09:00-13:00"}` (dia fechado fica de fora); a coluna nova `horario_observacao` (texto, padrão vazio) guarda a observação. Quem já lia o mapa (`HorarioFuncionamento.de_mapa` em `domain/retirada.py`: retirada, "loja aberta agora", retorno da IA) não mudou. Detalhes do banco em [../database.md](../database.md#38-perfil_loja).

```mermaid
sequenceDiagram
    participant UI as Painel (Ajustes ou Onboarding)
    participant R as http/horario_loja.py
    participant C as ConfigurarHorarioLoja
    participant D as domain/horario_loja.GradeLoja
    participant DB as perfil_loja
    UI->>R: PUT /config/horario-loja {dias x7, observacao}
    R->>C: atualizar(loja_id, EntradaHorarioLoja)
    C->>D: GradeLoja(faixas, observacao) valida
    alt grade inválida
        D-->>C: HorarioLojaInvalido(campo, mensagem)
        C-->>UI: 422 {erros:[{caminho:"dias[3].fim"}]}
    else válida
        C->>DB: horarios = para_mapa(), horario_observacao
        C-->>UI: 200 (mesma grade do GET)
    end
    UI->>R: PUT /config/perfil (sem mexer no horario)
    R->>C: atualizar_perfil_sem_horario preserva horarios e observação
```

**`GET`:** com grade canônica devolve `cadastrado = true` e os dias salvos. Sem grade (loja nova, sem perfil, ou texto que não é canônico) devolve `cadastrado = false` e uma grade de **exemplo** para a tela editar (segunda a sexta 09:00 às 18:00, sábado 09:00 às 13:00, domingo fechado); se havia um texto livre salvo, ele vai em `texto_antigo` (formatado como `chave: valor; chave: valor`) para a loja refazer.

**`PUT`:** corpo `{"dias": [7 itens], "observacao": ""}`. Dia fechado vai sem horário. Erros (422, uma entrada por campo): `dias` (não são 7 dias ou nenhum aberto), `dias[N].inicio` / `dias[N].fim` ("Informe a hora." quando falta; "deve ser depois do início"), `observacao` (mais de 200 caracteres). Loja inexistente: 404. Se a loja ainda não tem linha em `perfil_loja`, o `PUT` **cria** a linha com o nome da loja como `nome_exibicao` (o perfil completo é preenchido depois). Guarda: `loja_autorizada_admin_altera` (o admin geral pode alterar; a tela só esconde o botão), por isso a rota entra em `ESCRITAS_DO_ADMIN` de `test_rotas_protegidas.py`.

**O `PUT /config/perfil` não mexe mais no horário.** O painel de dados da loja chama `atualizar_perfil_sem_horario`, que relê o perfil salvo e devolve o `horarios` e a `horario_observacao` dele por cima do que veio no corpo. O `atualizar_perfil` original continua gravando tudo (seed e eval dependem disso).

**Conversão do texto antigo:** a migration `0033_horario_loja` chama `converter_texto_livre` ([dominio.md](dominio.md), seção 42) em cada `perfil_loja` com `horarios` não vazio e não canônico; se a conversão entender tudo, grava o canônico e a observação; se não, **não toca** na linha. O `downgrade` só remove a coluna (a conversão não é desfeita: o canônico funciona em todo lugar).

### Como o agente lê a configuração a cada turno

```mermaid
sequenceDiagram
    participant W as Worker (processar_conversa)
    participant C as CasosDeUsoConfig
    participant DB as Postgres
    W->>C: obter_perfil(loja_id)
    C->>DB: lojas.existe + perfil_loja
    W->>C: obter_preco(loja_id)
    W->>C: obter_estoque(loja_id) (marcas do estoque)
    W->>C: obter_pagamento(loja_id) (formas aceitas)
    W->>W: montar_sistema(perfil, preco, marcas, formas)  -> prompt
    Note over W,C: Ferramentas tambem leem obter_taxas, obter_troca,<br/>obter_pagamento (chave Pix) quando precisam
```

Referências no código: `backend/app/application/agente/processar_conversa.py:227-231`, `backend/app/application/agente/ferramentas.py` (linhas ~284, 729, 844, 922, 978, 1177), `backend/app/application/agente/proposta.py:125-129`, `backend/app/application/followup.py:241-242`. A chave Pix **não** entra no prompt de sistema: só a ferramenta `fechar_acordo` a lê (`obter_pagamento(...).chave_pix`). Ver [agente.md](agente.md).

### Checklist de onboarding

`CasosDeUsoConfig.checklist` lê tudo (perfil, preço, pagamento, taxas, troca, estoque, pesos dos vendedores ativos, integração) e devolve 8 itens, nesta ordem:

| Chave | Rótulo | Completo quando |
|---|---|---|
| `perfil` | Perfil da loja | Existe perfil e `nome_exibicao`, `endereco` e `whatsapp_contato` não estão vazios |
| `vendedores` | Vendedores e distribuição | Há ao menos um vendedor ativo e a soma dos pesos ativos é exatamente 100 |
| `regras_preco` | Regras de preço | Existe configuração de preço |
| `pagamento` | Formas de pagamento | Há alguma forma aceita; se o Pix está aceito, a chave Pix está cadastrada |
| `taxas` | Taxas da maquininha | Há regras de preço **e** a Mastercard está preenchida de 1x até `max_parcelas` (débito não conta) |
| `tabela_troca` | Tabela de troca | Há ao menos uma linha |
| `estoque` | Estoque | Sem conexão com o ERP: ao menos um item no estoque local. **Com conexão ERP salva (spec 058):** completo com 1+ aparelho (detalhe "N aparelho(s) vindos do ERP."); com 0, **pendente** com o detalhe "confirme os aparelhos pendentes na tela Estoque" |
| `mapeamento_sku` | Mapeamento de SKU | Nenhum SKU externo pendente |

**Quem consome o checklist:** `GET /lojas/{loja_id}/onboarding/checklist` (este router; o painel novo já não o usa) e, desde o M16, o `CasosOnboarding` (porta `ChecklistLoja`), que mapeia estas 8 chaves nas abas `loja`, `vendedores`, `preco`, `pagamento`, `taxas`, `troca` e `estoque` (desde a spec 058 esta exige só `estoque`; o item `mapeamento_sku` continua no checklist e na rota antiga, mas não conta para a aba) em `domain/onboarding.py::_POR_CHECKLIST`. Renomear uma chave aqui exige ajustar o domínio. As respostas de "Sobre o seu negócio", e o envio vivem em [onboarding.md](onboarding.md), não neste módulo.

### Validação: o que cada bloco exige

Os erros são **coletados** (não para no primeiro) e levam um `caminho` estilo `tabela_troca[3].desconto_tela`, que o painel usa para marcar a célula. Lançados como `ErrosDeValidacao` e convertidos em **422** (`backend/app/adapters/inbound/http/erros.py`).

| Bloco | Regras (arquivo `validacao.py`) |
|---|---|
| Perfil | `nome_exibicao` não vazio; `whatsapp_contato`, se preenchido, com 10 a 15 dígitos (só conta dígitos); textos opcionais com limite de caracteres (`LIMITES_TEXTO_PERFIL`: `garantia` 500, `entrega_observacao` 300, `nome_atendente` e `papel_atendente` 60, `programa_indicacao` 500 e, no M23, `nota_fiscal_observacao` 200, `garantia_novo` e `garantia_seminovo` 300, `outras_informacoes` 1000; erro "Use no máximo N caracteres."). Texto opcional em branco vira `None` (`normalizar_perfil`) |
| Preço | `max_parcelas` inteiro entre `PARCELAS_MIN` (1) e `PARCELAS_MAX` (21); `desconto_pix_tipo` em `nenhum`/`percentual`/`valor`; percentual de 0 a 100; valor >= 0; `desconto_teto` >= 0; `desconto_teto_pct` (M35), se informado, finito e `0 < pct <= 100` ("Desconto máximo em % deve ser maior que 0 e até 100.", 422 no campo `desconto_teto_pct`; nulo passa); `desconto_degrau` > 0 e >= R$ 0,01 depois do arredondamento; `oportunidade_dias_minimos` >= 0; `oportunidade_valor` >= 0; nada de NaN/Infinito; **regra do débito** (M23, `_montar_regra_debito`): `regra_debito` em `normal`/`com_taxa`/`desconto`; com `desconto`, o percentual arredondado a 2 casas (`ROUND_HALF_UP`) fica entre 0 e 100, ambos exclusivos; com as outras regras o percentual precisa ser 0 (senão erro "O desconto do débito só vale com a regra 'desconto'."); **parcelas sem juros** (M27): `sem_juros_ate` inteiro de 1 em diante ("Parcelas sem juros deve ser de 1 em diante.") e no máximo `max_parcelas` ("Parcelas sem juros não pode passar do máximo de parcelas.", 422 no campo `sem_juros_ate`) |
| Pagamento | Os 3 campos da chave Pix em branco = sem chave; qualquer um preenchido valida os 3 via `montar_chave_pix` (`backend/app/domain/chave_pix.py`: tipo válido, chave normalizada e validada por tipo incluindo dígitos verificadores, favorecido até 100 caracteres). Erros mapeados para `chave_pix_tipo`, `chave_pix`, `chave_pix_favorecido`. `moedas` (M23): cada item precisa ser `dolar`, `guarani` ou `peso` (caixa e espaços são ignorados) e não pode repetir; erro no caminho `moedas[i]`; a ordem dada é mantida |
| Taxas | `chave` 1..21 ou `"debito"` (aceita string numérica); bandeira reconhecida por `Bandeira.parse` (aliases como "Master", "MC"); `taxa_pct` entre 0 e 100 ou `null`; sem repetição de (chave, bandeira) |
| Troca | marca e modelo preenchidos; capacidade inteira positiva; `valor_sem_detalhes` >= 0; cada desconto: ou valor (>= 0 e **<= valor base**) ou "SEM", nunca os dois nem nenhum; `limite_bateria_pct` de 0 a 100; sem linha repetida (marca, modelo, capacidade). Marca "Apple" vai para `linhas_apple`, o resto para `linhas_outras_marcas` |
| Estoque | SKU obrigatório e único; marca/modelo/capacidade/cor; condição `novo` ou `seminovo`; `preco_pix` >= 0; `quantidade` inteira >= 0; `bateria_pct` 0..100 ou nulo |
| Mapeamento | `sku_externo` obrigatório e único; mesmos campos de produto e condição |
| Vendedores | Nome obrigatório; telefone (se houver) com 10 a 15 dígitos; `id` precisa existir **nesta loja** e não repetir; peso de 0 a 100; soma dos ativos = 100 (erro no caminho `vendedores`) |

Como `PerfilSchema`/`PrecoSchema` etc. são tipados frouxamente de propósito, os tipos básicos (campo faltando, texto onde era número) são rejeitados antes pelo Pydantic e o handler de `RequestValidationError` traduz para o mesmo formato 422 (`erros.py`), sem devolver o valor enviado.

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    Painel["Frontend<br/>(Configuracoes / Onboarding)"] -->|REST PUT/GET| Router["http/config.py"]
    Router --> Casos["CasosDeUsoConfig"]
    Painel -->|"REST PUT/GET horario-loja (spec 053)"| RouterH["http/horario_loja.py"]
    RouterH --> CasosH["ConfigurarHorarioLoja"]
    CasosH --> DomH["domain/horario_loja<br/>GradeLoja"]
    CasosH -->|RepositorioHorarioLojaSql| Repos
    Casos --> Val["validacao.py"]
    Val --> Dom["domain/<br/>pagamento, desconto, troca,<br/>chave_pix, estoque, valores"]
    Casos -->|portas| Repos["db/config.py<br/>(Postgres)"]
    Agente["agente (processar_conversa,<br/>ferramentas, proposta)"] -->|obter_* a cada turno| Casos
    Followup["followup.py"] -->|obter_perfil, obter_preco| Casos
    RetornoIA["retorno_ia.py (M21)"] -->|obter_perfil: horarios| Casos
    Metricas["metricas.py (spec 053)"] -.->|"LeitorHorarioLojaSql: lê a grade"| Repos
    Import["application/importacao"] -->|validacao.montar_*| Val
    Seed["infra/seed.py"] --> Casos
    Scripts["scripts/criar_loja.py"] -->|criar_loja| Casos
    ERP["estoque-erp"] -.->|"IntegracaoEstoque (nao ligada: ver pegadinhas)"| Casos
```

- O **domínio** ([dominio.md](dominio.md)) define as regras e invariantes; este módulo só valida a entrada e monta os objetos.
- A **importação de planilhas** reutiliza `validacao.montar_*` para dar erros por célula (`troca!D7`) sem duplicar regra ([estoque-erp.md](estoque-erp.md)).
- O **agente** ([agente.md](agente.md)) é o principal consumidor.
- O **auth** ([auth.md](auth.md)) protege as rotas e `CriarLojaComLogin` recebe `CasosDeUsoConfig.criar_loja` como callback.

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

Este módulo **é** a configuração da loja; não tem variáveis de ambiente próprias. Os limites vêm de constantes do domínio: `PARCELAS_MIN = 1`, `PARCELAS_MAX = 21` (`backend/app/domain/pagamento.py:23-24`), refletidas também em CHECK no banco. O banco usado é o de `DATABASE_URL` (ver [nucleo-backend.md](nucleo-backend.md)).

Valores padrão quando a loja nunca salvou nada:

| Bloco | Sem registro |
|---|---|
| Perfil, Preço | `obter_*` devolve `None`; o agente usa `_PERFIL_PADRAO` (perfil) e prompt sem regras de preço |
| Pagamento | `ConfigPagamento()`: Pix, débito e crédito aceitos, sem chave Pix |
| Taxas, Troca, Estoque, Mapeamento | Listas vazias |
| Opção da troca (`mostrar_valor_troca`) | `False` (desmarcada): `obter_tabela_troca` devolve `TabelaTroca(mostrar_valor_troca=False)` |

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/config/test_casos_de_uso.py` | Casos de uso em memória: validação por bloco, checklist, loja inexistente |
| `backend/tests/unit/config/test_pagamento.py` | Formas aceitas e chave Pix |
| `backend/tests/unit/config/test_vendedores.py`, `test_vendedores_percentuais.py` | Substituição de vendedores, desativação, soma 100% |
| `backend/tests/integration/test_config_repositorios.py` | Repositórios SQL (ida e volta, substituição total, SEM em troca) |
| `backend/tests/integration/test_config_api.py` | Rotas REST com Postgres: 200/404/422 |
| `backend/tests/unit/config/test_desconto_teto_pct.py` | M35: `desconto_teto_pct` na validação (padrão nulo, faixa `0 < pct <= 100`, NaN) e na montagem da `PoliticaDesconto`; `test_config_api.py`, `test_config_repositorios.py` e `test_migration_0019.py` cobrem a API (ida e volta, 422), o repositório e a migration |
| `backend/tests/unit/config/test_cadastro_011.py` | Campos novos do perfil (padrão `None`, limites, em branco vira `None`), moedas (padrão só real, ordem, desconhecida e repetida) e regra do débito (padrão `com_taxa`, ida e volta, percentual só com `desconto`, 0 a 100 exclusivo) e, no M27, `sem_juros_ate` (padrão 1, ida e volta, de 1 ao máximo de parcelas; `test_config_api.py` e `test_config_repositorios.py` cobrem o 422 e a gravação; `test_migration_0018.py` a migration) |
| `backend/tests/integration/test_pagamento_loja.py` | Pagamento de ponta a ponta (migration 0008) |
| `backend/tests/integration/test_vendedores_api.py` | Rotas de vendedores |
| `backend/tests/unit/test_exemplo_preco.py` | `exemplo_preco` do domínio: Pix com desconto, parcela máxima sem repasse, repasse sem taxas (não levanta), repasse com taxas (maior taxa), `sem_juros_ate`, loja sem débito e loja que não parcela; `backend/tests/integration/test_config_api.py` cobre a rota (cálculo sem gravar, padrão 3.000, forma de pagamento da loja, 422 por campo) |
| `backend/tests/unit/config/test_casos_de_uso.py` (`test_atualizar_perfil_sem_horario_*`), `backend/tests/integration/test_horario_loja_api.py`, `test_migration_0033.py` | Spec 053: o `PUT /config/perfil` preserva o horário (e em loja sem perfil nasce sem horário); rota do horário (salva e relê, loja sem perfil devolve exemplo, texto ilegível fica intacto e vira `texto_antigo`, `PUT` sobre o texto antigo, 422 por campo, observação longa, 404); migration (converte o legível, deixa o ilegível e o canônico, sobe e desce sem perder o perfil) |
| `backend/tests/unit/test_rotas_protegidas.py` | Varredura: toda rota `/lojas/{loja_id}/...` (inclusive as de config) devolve 401 sem sessão e 403 com sessão de outra loja |
| `backend/tests/integration/test_isolamento_lojas.py` | Uma loja não enxerga a configuração da outra |

Rodar: `cd backend && uv run pytest tests/unit/config` (rápido) ou `uv run pytest -k config` (precisa do Postgres de teste na 5433).

## Pegadinhas e dívidas técnicas

- **O checklist nunca vê o ERP pela porta `IntegracaoEstoque`.** `montar_casos_config` (`backend/app/infra/composicao.py`) e o seed injetam `SemIntegracaoEstoque()`, cujo `erp_configurado` é sempre `False` e `skus_externos_sem_mapeamento` é sempre `[]`, então o item `mapeamento_sku` aparece sempre completo. Desde a spec 058 o item `estoque` **não** usa mais `erp_configurado`: a regra "loja com ERP" é `estoque_vem_do_erp` (existe `conexao_erp` salva, ativa ou não), lida pelo `conexoes_erp` que a composição de produção injeta. A porta `IntegracaoEstoque` ficou só para o `skus_externos_sem_mapeamento`, sem adaptador real.
- **`LojaIn`/`LojaOut` e `CasosDeUsoConfig.criar_loja` sobraram.** Não há `POST /lojas` (o teste `test_post_lojas_nao_existe_mais` garante). A criação de loja é feita só pelo script `scripts/criar_loja.py`, que usa `criar_loja` via `CriarLojaComLogin` ([auth.md](auth.md)).
- **Cada `obter_*` faz uma ida extra ao banco** (`_loja()` -> `lojas.existe`) antes de ler a configuração. O agente chama 4 a 6 leitores por turno, então são 4 a 6 `SELECT` só para confirmar que a loja existe.
- **Tamanhos de coluna sem validação equivalente.** `nome_exibicao` é `String(200)` e `whatsapp_contato` é `String(32)` no banco, mas `validar_perfil` não limita o tamanho (só exige 10 a 15 dígitos). Um valor longo estoura no banco (erro 500) em vez de 422.
- **Substituição total não é atômica por bloco com concorrência.** `salvar_taxas`/`salvar_tabela_troca` fazem `DELETE` + `INSERT` na mesma transação; dois `PUT` simultâneos da mesma loja podem se atropelar (último a comitar vence). Não há controle de versão/ETag.
- **`atualizar_vendedores` só valida soma = 100 sobre os ativos da entrada.** Vendedores ausentes da lista são desativados *depois* da validação; vendedores vindos do ERP nascem com peso 0 (`criar_do_erp`), então a soma só fecha depois de o lojista ajustar os pesos.
- **Linhas "iguais" de taxa.** `taxa_pct = null` significa "usa a Mastercard". O checklist exige a Mastercard preenchida de 1x a `max_parcelas`, mas **não** exige débito nem as outras bandeiras.
- **O estoque local aceita `PUT` mesmo com ERP ligado.** A sincronização do ERP escreve nas mesmas linhas (`erp_produto_id`); um `PUT` manual substitui tudo, inclusive as linhas sincronizadas ([estoque-erp.md](estoque-erp.md)). **Superado pela spec 058:** com conexão ERP salva o `PUT /config/estoque` e a planilha de estoque são recusados (ver a pegadinha da trava do estoque abaixo).
- **Populate_existing nos repositórios.** Os `obter_*` SQL usam `populate_existing=True` para ignorar o cache da sessão (o worker pode reler dado que outra sessão acabou de gravar). Ao criar um novo leitor SQL de configuração, repita o padrão, senão "mudou no painel, vale na próxima mensagem" pode falhar em sessões longas.
- **A chave Pix é devolvida no `GET /config/pagamento`** para qualquer sessão da loja (é o necessário para o painel editar). O que não pode acontecer é ela aparecer no prompt de sistema.
- **Cada `PUT` substitui o bloco inteiro, e campo ausente assume o padrão do schema** (M23): um cliente da API que não conhece os campos novos (`nota_fiscal`, garantias novas, `outras_informacoes`, `moedas`, `regra_debito`) os apaga ao salvar. O painel manda todos os campos sempre. A regra do débito vive no `PUT /config/preco` (não no de pagamento), e o painel a esconde quando o débito está desligado, mas preserva o valor no envio.
- **`sem_juros_ate` só vale com `repassa_taxa` (M27).** Sem repasse, a loja já parcela sem juros e a tela desabilita o campo, enviando 1. O padrão 1 não é "1x sem juros": é "sem parcelamento sem juros" (o 1x segue com a taxa). O domínio e a validação cobrem `sem_juros_ate <= max_parcelas`; o banco só garante `>= 1` ([database.md](../database.md)). O efeito na conversa está em `consultar_preco` (`cartao.sem_juros_ate`, `frase_sem_juros`; ver [agente.md](agente.md)) e em `calcular_pagamento` ([dominio.md](dominio.md)).
- **A regra `desconto` do débito exige percentual, as outras exigem 0** (M23): `RegrasPreco.__post_init__` (domínio) levanta `DescontoDebitoInvalido`, a validação devolve 422 por campo e o repositório devolve 0 mesmo que o banco tenha um percentual com outra regra. Mudar de `desconto` para `com_taxa` pelo painel manda `desconto_debito_pct = 0`.
- **`outras_informacoes` é texto livre lido pelo LLM**: o bloco do prompt manda ignorar preço, desconto, promoção e prazo escritos ali (os valores só saem das ferramentas), mas nada impede o dono de escrever; a defesa final é o filtro de saída de valores que não vieram de ferramenta ([agente.md](agente.md)).
- **O limite de tamanho do perfil é validado nos campos de texto, não em todos**: a pegadinha de `nome_exibicao` (200) e `whatsapp_contato` (32) acima continua valendo; os textos opcionais (garantias, observações, outras informações) já têm limite e dão 422.
- **O exemplo de preço usa as taxas e o `aceita_debito` já salvos, não os da tela (spec 019).** Só as regras de preço vêm do formulário não salvo; editar taxas ou desligar o débito noutra etapa só aparece no exemplo depois de salvar (a tela de Pagamento é outra etapa). Sem taxas cadastradas e com repasse, o exemplo traz `parcela_maxima = null` e `depende_de_taxas = true` (o painel mostra o link para Taxas). O exemplo ignora bandeira, desconto e troca: é a "maior parcela" que a IA falaria, não a de um caso específico.
- **Teto em % e teto em reais convivem (M35, spec 024).** `PrecoSchema.desconto_teto` continua obrigatório (>= 0) mesmo com `desconto_teto_pct` preenchido: o painel esconde o campo em reais, mas ainda o envia (o valor que estava na tela). Quem lê só `desconto_teto` (a checagem `desconto_acima_do_teto` da qualidade da IA) ignora o %. Um `PUT` que não manda `desconto_teto_pct` apaga o % (campo ausente assume `null`), igual aos outros campos opcionais.
- **Importar a planilha de taxas sem a linha "Desconto máximo (%)" zera o % (M35).** O leitor trata a linha como opcional (`desconto_teto_pct = None` quando falta) e a importação grava o bloco inteiro: lojas com o % definido no painel o perdem ao importar um modelo antigo. O modelo baixável (`GET /modelos/taxas`) já traz a linha.
- **A opção "mostrar o valor do usado" não é uma linha da grade (spec 028).** Ela vive em `troca_loja` (uma linha por loja) e o `PUT /config/troca` troca só as linhas quando o campo vem vazio: a grade do painel só manda a caixa se o dono mexeu nela, e `CasosDeUsoConfig.atualizar_troca(mostrar_valor_troca=None)` lê o valor gravado e o regrava. **A importação da planilha de troca não lê nem zera a opção** (chama `atualizar_troca` sem o argumento). Lojas existentes nascem desmarcadas (sem linha): só passam a mostrar o valor do usado quando o dono marcar. O GET devolve `mostrar_valor_troca` sempre preenchido, mas o schema aceita `null` na leitura do cliente TS (`bool | null`).
- **A garantia é obrigatória só no onboarding (spec 029).** A API `PUT /config/perfil` continua aceitando `garantia`, `garantia_novo` e `garantia_seminovo` vazios e o item `perfil` do checklist não a cobra: quem a exige é a aba `loja` do onboarding (`domain/garantia.garantia_cadastrada`: texto geral, ou novo **e** seminovo) e a `validacao_saida` da IA, que lê os três campos do perfil a cada turno. `CasosDeUsoConfig.obter_perfil` virou a fonte também do onboarding (`ChecklistLoja.obter_perfil`).
- **A grade de taxas pode estar travada pelo ERP (spec 038).** `PUT /config/taxas` devolve 409 `taxas_do_erp` enquanto `conexao_erp.usar_taxas_erp and taxas_do_erp`; `estado_taxas` lê `conexao_erp` por `CasosDeUsoConfig.conexoes_erp`, que é **opcional** (`None` nos casos em memória sem ERP e na maioria dos testes: então a origem é sempre `planilha` e a trava nunca atua). A composição de produção (`montar_casos_config`) sempre o injeta. O checklist `taxas` continua exigindo a Mastercard de 1x a `max_parcelas`, mesmo com a tabela vinda do ERP (ver [estoque-erp.md](estoque-erp.md)).
- **`GET /config/perfil` ainda devolve `horarios`, mas o `PUT` o ignora (spec 053).** O `PerfilSchema` manteve o campo (o cliente da API e os testes antigos continuam lendo), só que o caso de uso o substitui pelo salvo. Um cliente que dependia de gravar `horarios` pelo perfil agora precisa chamar `PUT /config/horario-loja`. A `horario_observacao` não está no `PerfilSchema`: só a rota nova a expõe.
- **Texto antigo ilegível fica no banco até a loja refazer a grade (spec 053).** `ConfigurarHorarioLoja.obter` o devolve em `texto_antigo`; enquanto isso a IA e o FAQ falam o texto como foi escrito (`texto_do_horario` não canônico) retirada e "aberta agora" o tratam como loja **sem horário cadastrado** quando nenhum dia está no formato `HH:MM-HH:MM` (aberta sempre); com um mapa misto só os dias legíveis valem (`HorarioFuncionamento.de_mapa`). O ganho fora do horário do Desempenho só conta com a grade canônica inteira (`GradeLoja.de_mapa`, a mesma regra da tela): mapa misto ou com chaves livres mostra o convite.
- **O horário da loja e o horário da IA são coisas diferentes (spec 053).** O da loja é o expediente do lojista (`perfil_loja.horarios`); o da IA (`horario_ia`, [horario-ia.md](horario-ia.md)) é quando a IA fala. A spec manteve os dois separados de propósito: ligar um ao outro ficou fora do escopo.
- **O estoque trava com a conexão ERP salva, e o mapeamento deixou de contar (spec 058).** `CasosDeUsoConfig.estoque_vem_do_erp` é `conexoes_erp.obter(loja) is not None`: vale com a conexão **inativa** ou ainda **sem sincronizar** (a primeira sincronização apagaria tudo de qualquer jeito, então a loja que conecta perde a edição manual na hora). `atualizar_estoque` levanta `EstoqueVemDoErp` antes de validar (409 `estoque_do_erp`, `mensagem` no topo e erro no campo `estoque`) e `ImportarPlanilha._estoque` devolve o mesmo texto como erro do relatório (não é 409, e nada é gravado). Como `conexoes_erp` é **opcional**, os casos em memória sem ele nunca travam. `obter_estoque` continua devolvendo só as linhas (o agente lê a cada turno); a origem vem de `obter_estoque_da_loja`, que a rota usa. `origem` existe só no schema de saída `EstoqueSaidaSchema` (o `PUT` recebe `EstoqueSchema` sem o campo, porque o cliente TS gerado o exigiria). O ERP simulado de desenvolvimento também tem `conexao_erp`, então cai no modo ERP; a loja demo sem conexão continua no modo loja. As rotas `config/mapeamento-sku` continuam, mas o painel não as chama mais.
- **`erp_conectado` só diz se o botão aparece (spec 061).** É `PuxarTaxasErp.disponivel` (conexão salva e chave colada), calculado a cada `GET`/`PUT /config/taxas`; os testes com `PuxarTaxasErp` falso ou sem conexão devolvem `false`. A rota que puxa de fato (`POST /config/taxas/puxar-erp`) mora no router do ERP, não neste.

## Specs relacionadas

- [002-identidade-equaitor](../specs/002-identidade-equaitor/prd.md) — leitura do nome da loja na porta `RepositorioLojas` (e adaptadores SQL/memória), consumida pelo `GET /webchat/{loja_id}`; rota removida no M17 e porta removida depois, por falta de uso ([tech-spec](../specs/002-identidade-equaitor/tech-spec.md)).
- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — o checklist alimenta as abas do onboarding guiado; as telas de configuração ganharam cartões com opções prontas (#144, #150, #152) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md) — o perfil de atendimento vigente substitui o `tom_de_voz` no prompt; a configuração em si não mudou ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [006-tom-so-no-atendimento](../specs/006-tom-so-no-atendimento/prd.md) — o painel deixa de perguntar `tom_de_voz` (campo legado, preservado no `PUT`); tom vazio não entra no prompt ([tech-spec](../specs/006-tom-so-no-atendimento/tech-spec.md)).
- [009-nao-perder-lead](../specs/009-nao-perder-lead/prd.md) — o `RetornarIA` lê `obter_perfil` (horários da loja) para redigir a frase de retorno; o prazo `retorno_ia_minutos` mora em `/config/followup` ([tech-spec](../specs/009-nao-perder-lead/tech-spec.md)).
- [011-catalogo-cadastro](../specs/011-catalogo-cadastro/prd.md) — campos novos do perfil (nota fiscal, garantia por tipo, outras informações), moedas aceitas e regra do débito: migration 0015, `Moeda`, validação e rotas de perfil, pagamento e preço (#251) ([tech-spec](../specs/011-catalogo-cadastro/tech-spec.md)).
- [015-troca-sem-repeticao](../specs/015-troca-sem-repeticao/prd.md) — `regras_preco.sem_juros_ate` (migration 0018), campo `sem_juros_ate` em `PrecoSchema`/`EntradaPreco`/`montar_config_preco` e a tela de Preço (#298, M27) ([tech-spec](../specs/015-troca-sem-repeticao/tech-spec.md)).
- [019-onboarding-capitulos](../specs/019-onboarding-capitulos/prd.md) — rota `POST /config/preco/exemplo`, `CasosDeUsoConfig.exemplo_preco` e `domain/pagamento.exemplo_preco` para o cartão "Como o cliente vai ver" (milestone M31, issue #353) ([tech-spec](../specs/019-onboarding-capitulos/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md) — `regras_preco.desconto_teto_pct` (migration 0019), campo `desconto_teto_pct` em `PrecoSchema`/`EntradaPreco`/`montar_config_preco`, leitura na planilha de taxas e repositório SQL (#406) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
- [028-negociacao-troca-nome](../specs/028-negociacao-troca-nome/prd.md) — `troca_loja.mostrar_valor_troca` (migration 0021), `TabelaTroca.mostrar_valor_troca`, `TrocaSchema` e `atualizar_troca` com a opção, caixa no passo Troca do painel (#442, #447, M38) ([tech-spec](../specs/028-negociacao-troca-nome/tech-spec.md)).
- [029-conversa-certa](../specs/029-conversa-certa/prd.md) — a garantia do perfil (`garantia`, `garantia_novo`, `garantia_seminovo`) passa a ser lida pelo onboarding (pendência da aba `loja`) e pela checagem de saída da IA; nenhum campo novo (SCRUM-151) ([tech-spec](../specs/029-conversa-certa/tech-spec.md)).
- [032-retorno-ia-opcoes](../specs/032-retorno-ia-opcoes/prd.md) — as opções do retorno da IA ficam em `/config/followup` (não neste módulo; ver [atendimento-handoff.md](atendimento-handoff.md)); o `RetornarIA` segue lendo `obter_perfil` para os horários ([tech-spec](../specs/032-retorno-ia-opcoes/tech-spec.md)).
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md) — a rota `/config/horario-ia` mora em [horario-ia.md](horario-ia.md) (não neste módulo), com a mesma tag e a autorização `loja_autorizada_admin_altera`.
- [038-taxas-erp](../specs/038-taxas-erp/prd.md) — `TaxasSchema` ganha `origem`, `sincronizadas_em` e `avisos`; `CasosDeUsoConfig` ganha `estado_taxas`, `taxas_vem_do_erp`, `conexoes_erp` (opcional) e a exceção `TaxasVemDoErp` (409 `taxas_do_erp` em `PUT /config/taxas`); `EntradaConexaoErp.usar_taxas_erp`. O sincronizador e o restante estão em [estoque-erp.md](estoque-erp.md) ([tech-spec](../specs/038-taxas-erp/tech-spec.md)).
- [046-logins-papeis](../specs/046-logins-papeis/prd.md) — gancho `ao_desativar_vendedores` em `CasosDeUsoConfig.atualizar_vendedores`: remover um vendedor desativa o login dele; `GET`/`PUT /config/vendedores` seguem só do gerente ([tech-spec](../specs/046-logins-papeis/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md) — grade do horário da loja: coluna `perfil_loja.horario_observacao` e conversão do texto antigo (migration 0033), `ConfigurarHorarioLoja` e a rota `/config/horario-loja`, `atualizar_perfil_sem_horario` no `PUT /config/perfil` (seção "Horário da loja em grade") ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [058-estoque-e-fotos-com-erp](../specs/058-estoque-e-fotos-com-erp/prd.md) — `EstoqueVemDoErp` (409 `estoque_do_erp`), `estoque_vem_do_erp`, `obter_estoque_da_loja`/`EstoqueDaLoja`, `origem` no `GET /config/estoque`, item `estoque` do checklist pela conexão salva e mapeamento fora da aba `estoque` ([tech-spec](../specs/058-estoque-e-fotos-com-erp/tech-spec.md)).
- [061-taxas-do-erp-e-sem-reuniao](../specs/061-taxas-do-erp-e-sem-reuniao/prd.md) — `TaxasSchema.erp_conectado`; `taxas_out` público (reaproveitado pela rota `puxar-erp`) ([tech-spec](../specs/061-taxas-do-erp-e-sem-reuniao/tech-spec.md)).
