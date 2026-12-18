# Integração com o Mercado Phone (ERP)

O Mercado Phone é o ERP usado pelas lojas de celular. Esta integração faz quatro coisas:

1. **Lê o estoque e os preços** do ERP e mantém o estoque da loja no agente igual ao do balcão. Cada loja cadastra do seu jeito, então cada item é traduzido pelas **regras da loja**; o que ficou em dúvida vai para uma **fila de pendentes** em vez de ser descartado (spec 042, ver [apps/cadastro-erp.md](apps/cadastro-erp.md)).
2. **Lê os vendedores** do ERP para o cadastro da loja.
3. **Lê as taxas da maquininha** (formas de pagamento) e monta a tabela de taxas da loja, junto com o estoque (spec 038).
4. **Escreve no ERP só no handoff** (cliente e orçamento), e só se a loja ligar essa opção.

O ERP é acessado por um servidor MCP (JSON-RPC sobre HTTP). Tudo abaixo vale para a loja demo e para
uma loja real; os números citados vieram de uma medição só de leitura no ERP da loja do hackathon.

## Por que o backend fala com o MCP e a IA não

O servidor MCP do Mercado Phone expõe 81 ferramentas, inclusive de exclusão. Entregar isso ao modelo
quebraria a regra do projeto ("o código decide, o LLM conversa"): preço, estoque e escrita no ERP são
decisões de negócio, não de conversa.

- O agente só enxerga a porta `EstoquePort` (`buscar`, `obter`) e as ferramentas de atendimento. Ele
  nunca recebe as ferramentas do MCP nem a chave.
- Quem fala com o MCP é o adaptador em `backend/app/adapters/outbound/mercadophone/`. Uma **allowlist**
  de 8 ferramentas passa (`list_my_stores`, `list_inventory`, `list_brands`, `list_salespeople`,
  `list_payment_methods`, `list_customers`, `create_customer`, `create_estimate`); qualquer outra,
  `delete_*` inclusive, é recusada antes de tocar a rede.
- A chave vai na query `key` da URL (token `mpl_` do link MCP) ou, se for uma chave `mpk_`, no header
  `X-API-Key`. O cliente a **mascara** nos dois casos em `repr`, logs (inclusive os do `httpx`) e
  mensagens de erro. O painel só **recebe** a chave (campo de escrita) e nunca a mostra de volta.
- `429 rate_limited` é tratado com espera e repetição; falha persistente vira erro tipado e o
  estoque anterior é mantido.

## Como conectar, passo a passo

Desde a spec 025 (M36) **cada loja tem a sua chave**, guardada cifrada no banco (tabela `credencial_erp`,
ver [database.md](database.md)). Nada de chave do ERP no `.env` do servidor: o `.env` só leva a chave
mestra (`CHAVE_MESTRA_SEGREDOS`) que cifra as chaves das lojas. Trocar a chave vale na chamada seguinte,
sem reiniciar API nem worker.

1. **Gerar a chave no Mercado Phone** (o dono da loja): em `platform.mercadophone.tech/account`,
   **Nova chave**; marcar a loja certa e escolher **Somente leitura**; copiar o **link MCP** (ou a chave).
2. **Colar em Ajustes**: no painel, `/configuracoes`, bloco **Conexão com o ERP** (abre o passo a passo; passo 1), campo **Chave do
   Mercado Phone** (só de escrita, `type="password"`), botão **Salvar chave**. Aceita o link MCP
   (`https://platform.mercadophone.tech/...?key=mpl_...`), o token `mpl_...` ou a chave `mpk_...`; texto
   qualquer é recusado sem gravar. Salva a chave, o painel segue para o passo 2 (spec 041: passo a passo
   Chave, Testar, Unidade, Sincronizar); com a conexão pronta a tela mostra **Chave configurada** com **Trocar
   chave** (refaz o passo a passo) e **Remover chave** (a chave nunca volta para a tela).
3. **Testar conexão**: lista as unidades (lojas) que a chave enxerga. O dono **escolhe a unidade pelo
   nome** numa lista (com uma só, ela já vem escolhida) e salva a conexão. O teste não exige a conexão
   salva, só a chave. Não grava nada.
4. **Filtro da loja** (opcional): quando duas lojas nossas dividem a mesma unidade do ERP, o filtro
   separa o estoque pelo campo `obs` do item, usando o texto **antes de ` | `**. Exemplo: com o filtro
   `Loja A`, entram `Loja A` e `Loja A | vitrine`; `Loja B` fica de fora. Itens de outra loja não
   contam como descarte, aparecem à parte no relatório ("outra loja").
5. **Sincronizar agora**: lê o inventário inteiro e substitui o estoque da loja (ver
   [Sincronização](#sincronização)). O relatório mostra itens lidos, importados, de outra loja e
   descartados por motivo, e a duração.
6. **Ativar a sincronização automática**: com a conexão **ativa**, o worker sincroniza sozinho a cada
   `intervalo_min` minutos (padrão 15, de 5 a 1440).
7. **Importar vendedores** (opcional): botão **Importar do ERP** no passo de vendedores do onboarding.
8. **Exportar handoff para o ERP** (opcional, **desligado por padrão**): ver
   [O que é escrito no ERP](#o-que-é-escrito-no-erp-e-quando). Com a chave **somente leitura** (a
   recomendada) o ERP recusa a escrita (403): vira `FalhaPedidoErp` "chave só de leitura" e o handoff
   segue sem desfazer nada. Para exportar de verdade a chave precisa permitir escrita.
9. **Conferir pelo terminal** (equipe, só leitura, ver [Comandos](#comandos)):
   `cd backend && uv run python scripts/mercadophone_smoke.py --email dono@loja.com`.

**Loja sem chave** = ERP desligado só para ela: o cron a pula, a IA usa o estoque salvo (conferência ao
vivo devolve "não conferido"), o handoff não exporta e as rotas de testar/sincronizar/importar vendedores
respondem 409 `sem_chave` ("Cole a chave do Mercado Phone em Ajustes").

**Chave recusada** (revogada ou errada): a sincronização grava `ultimo_status = "chave_recusada"`, **mantém
o estoque** e o painel mostra o selo **Chave recusada** e "Gere uma nova chave e cole aqui". O cron tenta
de novo a cada rodada, então colar uma chave nova resolve na próxima sincronização.

**Códigos do Testar** (campo `codigo`; `null` = ok): `chave_recusada`, `erp_indisponivel`,
`sem_unidades` (a chave não tem loja liberada), `unidade_ausente` (a unidade salva não está na chave; a
lista vem junto) e, como HTTP 409, `sem_chave`. O `PUT .../chave` ainda devolve 422
`credencial_invalida` e 409 `cofre_indisponivel` (servidor sem chave mestra).

Rotas da API usadas pelo painel: `GET/PUT /lojas/{id}/config/erp`, `PUT/DELETE .../config/erp/chave`,
`POST .../config/erp/testar`, `POST .../config/erp/sincronizar` e `POST /lojas/{id}/vendedores/importar-erp` (botão **Importar do ERP**; exige a conexão da loja salva,
porque usa a unidade dela):

- vendedor ativo no ERP é identificado pelo código do ERP (o id dele): se não existe, é criado; se já
  existe, só o **nome** é atualizado;
- vendedor novo entra com **peso 0** e sem telefone: fica fora da distribuição de leads até alguém
  definir o telefone (WhatsApp) e a porcentagem no onboarding, e o checklist avisa. A importação nunca
  mexe em telefone nem em peso;
- vendedor que veio do ERP e sumiu dele (ou veio inativo) fica **inativo**, nunca é apagado;
- vendedor cadastrado à mão (sem código do ERP) **nunca é tocado**;
- **resposta vazia do ERP não desativa ninguém**: a importação falha com aviso e nada muda.

O código do ERP do vendedor é o que o handoff usa para criar o orçamento em nome dele.

## Catálogo das ferramentas do MCP

Levantado em 2026-12-15 com `tools/list` (só metadados, nenhuma ferramenta chamada além das de leitura
da allowlist) na chave da loja do hackathon. São **81 ferramentas**; só as 8 da allowlist são usadas.

| Grupo | Ferramentas |
|---|---|
| Lojas da chave | `list_my_stores`, `list_catalog_all_stores` |
| Cadastros de referência (leitura) | `list_colors`, `list_brands`, `list_storage_sizes`, `list_devices`, `list_product_types`, `list_categories`, `list_subcategories`, `list_product_conditions`, `list_availability`, `list_services`, `list_technicians`, `list_salespeople`, `list_warranty_terms`, `list_sales_channels`, `list_sale_types`, `list_delivery_types` |
| Cadastros de referência (escrita) | `create_color`, `create_brand`, `create_storage_size`, `create_category`, `create_subcategory`, `create_product_condition`, `create_device`, `create_product_type`, `create_sale_type` |
| Estoque | `list_inventory`, `list_inventory_all_stores`, `create_inventory_item`, `delete_inventory_item` |
| Vendas | `list_sales_history`, `list_sales`, `list_sales_all_stores`, `get_sale`, `create_sale` |
| Orçamentos | `list_estimates`, `list_estimates_all_stores`, `get_estimate`, `create_estimate`, `delete_estimate` |
| Clientes e fornecedores | `list_customers`, `list_customers_all_stores`, `get_customer`, `create_customer`, `delete_customer`, `list_suppliers`, `list_suppliers_all_stores`, `delete_supplier` |
| Ordens de serviço | `list_service_orders`, `list_service_orders_all_stores`, `get_service_order`, `get_service_order_receipt`, `list_service_order_statuses`, `list_service_order_types`, `create_service_order` |
| Financeiro e caixa | `list_finance`, `list_finance_all_stores`, `get_income_statement`, `get_cash_flow`, `create_finance_entry`, `settle_finance_entry`, `delete_finance_entry`, `list_finance_categories`, `create_finance_category`, `list_cash_registers`, `open_cash_register`, `update_cash_register`, `close_cash_register`, `register_cash_movement` |
| Formas de pagamento | `list_payment_methods`, `create_payment_method` |
| Notas fiscais | `list_invoices`, `list_invoices_all_stores`, `create_invoice`, `list_operation_natures` |
| Arquivos | `list_files`, `list_files_all_stores`, `create_file` |
| Metas de venda | `list_sales_goals`, `list_sales_goals_all_stores` |

O que o catálogo responde para as tarefas abertas:

- **Taxas da maquininha (EQ-144): existem** (puxadas na spec 038, ver a seção abaixo). `list_payment_methods` traz, por forma de pagamento, `id`,
  `name` e `taxas: [{parcela, percentual}]` (percentual descontado da venda naquele número de parcelas;
  lista vazia quando a loja não cadastrou). O handoff já usa essa ferramenta, mas ignora `taxas`. O
  schema não tem campo de bandeira. A loja do hackathon só tem `PIX` (duas) e `APARELHO`, todas sem
  taxa: o formato com taxas ainda precisa ser visto numa loja que as cadastrou.
- **Tabela de avaliação de usados (EQ-145): não existe.** Nenhuma ferramenta, descrição ou campo fala
  de avaliação, troca ou valor de recompra por modelo, capacidade, peça ou bateria. O que há de mais
  próximo:
  - `create_inventory_item` registra a **origem** do aparelho: `flagTipoFornecedor` 1 = fornecedor,
    2 = cliente (aparelho comprado de cliente, com `clienteId`);
  - cada item de `list_inventory` traz `valorCusto`, `valorVenda`, `estadoProdutoDescricao`,
    `gbDescricao`, `saudeBateria` e `flagTipoFornecedor`/`tipoFornecedorDescricao`;
  - `list_sales_history` traz valor, custo e lucro de cada item vendido.

  A API REST pública (`platform.mercadophone.tech/openapi.json`, "Mercado Phone API" 0.1.0, 67
  caminhos em `/api/v1/...`) cobre os mesmos recursos do MCP (mais `persons`, grupos de usuário e
  gestão de chaves) e também não tem avaliação de troca.

  Na amostra lida (300 itens da loja do hackathon) a origem veio vazia em todos, então não dá para
  separar o que entrou por troca. A tabela de troca continua vindo só do painel ou da planilha
  (`tabela_troca`); o que fazer no lugar é decisão do dono (ver EQ-145).

## Taxas da maquininha (spec 038)

**Visão leiga:** a loja já cadastrou no Mercado Phone o que cada forma de cartão cobra ("Crédito Visa",
"Débito"...). A cada sincronização do estoque, o sistema lê essas formas de pagamento com a **mesma
chave** e monta sozinho a tabela de taxas da loja (a que a IA usa para calcular a parcela). No painel, a
grade de taxas passa a mostrar **Taxas do ERP** (com a data da última atualização), só para leitura; o dono pode desligar a opção
**Usar as taxas do cartão do ERP** (Ajustes > Conexão com o ERP) para voltar a digitar ou subir planilha.
Desde a spec 061, a aba Taxas do onboarding também tem o botão **Puxar taxas do ERP agora**, que lê só as taxas na hora
(sem mexer no estoque) e, se a opção estava desligada, liga de novo.
Sem taxas no ERP, ou com o ERP fora do ar, a loja segue como antes.

**O que o sistema lê:** só `list_payment_methods` (já na allowlist), paginado, com `system_unit_id`.
Cada forma traz `name`, `snAtivo` (ausente = ativa) e `taxas: [{parcela, percentual}]`; o `percentual` é o
que a maquininha desconta da venda (o mesmo número que o dono digitaria na planilha, usado **sem
conversão**). O ERP **não tem campo de bandeira**: ela só pode estar no nome da forma ("Crédito Visa").
As regras para transformar isso na tabela (crédito, débito, bandeira, maior taxa entre repetidas, avisos)
estão em [apps/estoque-erp.md](apps/estoque-erp.md#11-taxas-da-maquininha-vindas-do-erp-spec-038).

**Quando roda:** logo **depois do estoque** de cada loja, no botão **Sincronizar agora** e no cron
(mesmo intervalo `intervalo_min` do estoque; não há cron novo). Uma falha não derruba a outra: ERP fora
ou chave recusada mantêm as taxas como estavam e gravam só um aviso; erro nas taxas não desfaz o estoque.
Uma chamada extra de leitura por sincronização.

**Como conferir:** o resultado da rodada (`aplicado`, `sem_taxas`, `desligado` ou `erro`, mais os avisos) vem
em `ultimo_relatorio.taxas` **só na resposta do "Sincronizar agora"**; ele não é gravado, então depois de
recarregar a tela só ficam a data da última leitura boa e o aviso da última tentativa
(`conexao_erp.taxas_sincronizadas_em`, `taxas_avisos`; ver [database.md](database.md)).

**Antes de ligar numa loja real (passo manual):** a loja do hackathon só tem `PIX` (duas) e `APARELHO`,
sem taxas, então o formato **com taxas** foi implementado pela documentação do MCP e testado com uma
resposta gravada nesse formato, nunca com uma real. Faça uma leitura só de `list_payment_methods` com a
chave da loja (Achei, Laviola) e confira os nomes das formas: o que não diz "crédito", "débito",
"cartão" ou uma bandeira é ignorado sem aviso. O `scripts/mercadophone_smoke.py` não muda nesta spec e
ainda não lê as formas de pagamento.

## Limites conhecidos e premissas a validar

- **A escrita ainda não foi validada no ERP real.** A leitura foi conferida no servidor da loja; o
  handoff foi testado só contra um servidor falso. Premissas que precisam ser conferidas antes de ligar
  `exportar_handoff` numa loja de verdade:
  - o id criado volta em `id`, em `data.id` ou em `item.id` (o código lê os três; se o ERP responder de
    outro jeito, o orçamento é criado mas o id não é guardado, e o evento avisa);
  - o desconto do item é em **reais** (não em porcentagem);
  - o valor do pagamento em crédito é o **total pago** (com juros), não o valor à vista.

  Como validar: ligar a exportação numa loja de teste, fazer um handoff e conferir o orçamento no
  Mercado Phone (cliente, vendedor, itens, pagamentos). Desligar a opção volta ao estado anterior.
- A sincronização é por consulta (a cada `intervalo_min`, no mínimo 5 min); não há webhook do ERP.
  Entre duas rodadas só a confirmação ao vivo protege contra venda de aparelho que já saiu.
- A leitura completa leva de 16 a 21 s numa unidade de 2,6 mil itens; unidades muito maiores levam
  proporcionalmente mais (as páginas são de 300).
- Só celulares entram. Acessórios, áudio, TV e peças do ERP são descartados (`nao_e_celular`). O que é "celular" e o que é "à venda" é regra **da loja** (padrão: tipo `celular` e disponibilidade "Disponível para venda"); tipo ou disponibilidade fora do padrão, estado ou capacidade que não dá para ler com certeza viram **pendente** (não entram no estoque até a loja confirmar). Uma loja que acabou de conectar e tem tudo pendente tem a primeira sincronização **rejeitada** ("N aguardam a confirmação da loja") até a equipe classificar; a fila e os "vistos" ficam guardados mesmo assim.
- **A conferência ao vivo só remove um SKU do estoque se o ERP disser indisponível ou sem quantidade**; item pendente ou sem preço fica como "não conferido" e o dado local vale.
- O filtro da loja depende de o ERP preencher o campo `obs` com o nome da loja antes de ` | `.
- **O formato `mpk_` (header `X-API-Key`, URL sem a barra final) é suposição da documentação do Mercado
  Phone e não foi validado no servidor real.** O caminho validado é o **link MCP** (token `mpl_` na query
  `key`); por isso a tela pede o link. Se o servidor recusar uma `mpk_`, aparece "chave recusada" e o dono
  cola o link.
- Perder a `CHAVE_MESTRA_SEGREDOS` torna ilegíveis todas as chaves guardadas: cada dono precisa colar a
  sua de novo (a loja afetada passa a "chave recusada"). Guarde a chave mestra no mesmo backup das outras
  chaves do `.env`. Não há rotação automática.
- **A tabela do ERP substitui a tabela da loja inteira** (e as parcelas que o ERP não cadastrou ficam em
  branco, com aviso): se a loja aceita mais parcelas do que o ERP tem, o checklist do onboarding continua
  pedindo a Mastercard até `max_parcelas` e a grade, travada, só se completa desligando a opção ou
  cadastrando as parcelas no ERP.
- Duas lojas na mesma unidade passam a ler o ERP **uma vez cada** (clientes separados, cada um com a sua
  sessão MCP), em vez de uma leitura só por unidade.

## Comandos

Tudo em `backend/` (o `.env` da raiz é lido automaticamente). O smoke e a migração leem o banco das
settings (`DATABASE_URL`) ou `--database-url`; rodam na VPS como os demais comandos da equipe.

| O quê | Comando |
|---|---|
| Smoke (só leitura) de uma loja: unidades, leitura e resumo de descartes | `uv run python scripts/mercadophone_smoke.py --email dono@loja.com` |
| Smoke com unidade e filtros | `uv run python scripts/mercadophone_smoke.py --email dono@loja.com --unidade <id> --filtro-loja "Loja A" --filtro-loja "Loja B"` |
| Smoke conferindo 3 itens ao vivo | `uv run python scripts/mercadophone_smoke.py --email dono@loja.com --filtro-loja "Loja A" --conferir 3` |
| Regras e fila de pendentes do cadastro do ERP de uma loja (**não fala com o ERP**; lê o que a última sincronização guardou) | `uv run python scripts/cadastro_erp.py --email dono@loja.com --ver` (também `--pendentes`, `--tipo-celular`/`--tipo-fora`, `--disponivel`/`--indisponivel`, `--confirmar ERP_ID`, `--confirmar-sugestoes [--sim]`, `--nao-celular ERP_ID`) |
| Copiar a chave do `.env` para as lojas que já têm ERP (transição, uma vez) | `uv run python scripts/migrar_chave_erp.py [--simular] [--database-url URL]` |
| Testes da integração (sem rede, com servidor falso) | `uv run pytest -k mercadophone` |

O smoke **nunca escreve no ERP**: usa só ferramentas `list_*` (um teste garante) e não grava nada no
banco. Desde a spec 042 ele imprime também `pendentes (esperam a loja)`, mas traduz com as **regras padrão**, não as que a loja já guardou (a conferência `--conferir` também usa as padrão). `--email` é obrigatório: ele acha a loja do dono, abre a chave que ela guardou (com a
`CHAVE_MESTRA_SEGREDOS`) e usa a unidade da conexão salva (sem conexão, a primeira de `list_my_stores`).
Não imprime a chave. Saída 0 ok; 1 falha do ERP (unidade inexistente, ERP fora, chave recusada); 2 uso ou
configuração (e-mail sem loja, loja sem chave, sem chave mestra ou chave que não abre).
Os testes usam um servidor MCP falso em memória com dados sintéticos e nunca a rede.

`migrar_chave_erp.py` lê `MERCADOPHONE_API_KEY` do ambiente ou do `.env` (as settings deixaram de ter o
campo), cifra com a `CHAVE_MESTRA_SEGREDOS` e grava a chave em **toda loja que tem `conexao_erp` e ainda
não tem chave própria**; quem já tem não é tocado (rodar de novo é seguro). `--simular` só conta. Imprime
"N novas, M já tinham a chave própria" com a chave mascarada. Saída 2 se faltar `MERCADOPHONE_API_KEY`,
se ela não for link/`mpl_`/`mpk_` ou se a chave mestra faltar ou for inválida (nada é gravado). Passo a
passo no deploy em [deploy-vps.md](deploy-vps.md#chave-do-mercado-phone-por-loja-m36-spec-025).

`cadastro_erp.py` roda na VPS como os demais comandos da equipe (usa o banco das settings ou `--database-url`). `--ver` mostra as regras da loja, os tipos e as disponibilidades que o ERP usa (com contagem e exemplos, marcando o que ainda não foi classificado), os pendentes por motivo e os alertas; `--tipo-celular ANDROID`, `--disponivel "DISPONIVEL."` e afins ensinam a regra e resolvem de uma vez toda a fila que dependia dela; `--confirmar-sugestoes` lista as sugestões completas da IA e, com `--sim`, confirma todas. Saída 0 ok; 2 uso errado, e-mail sem loja, loja sem conexão com o ERP ou item que não dá para resolver. Detalhes em [apps/cadastro-erp.md](apps/cadastro-erp.md).
