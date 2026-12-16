# Tech-spec 049 — Telas do cadastro do ERP

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md) (negócio na [spec 042](../042-cadastro-erp-por-loja/prd.md))
- **Formato:** tarefa com subtarefas ([EQ-346](https://otochpower.atlassian.net/browse/EQ-346))
- **Branch:** `task/049-telas-cadastro-erp`

## Resumo da solução
O servidor da 042 já tem os casos de uso (`ClassificarCadastro`, `ResolverPendente`, `CorrigirItemImportado`,
`ConsultarCadastro`). Esta spec completa a camada de aplicação com o que a tela precisa (voltar da lista de ignorados,
confirmar em lote, listar importados, alertas para o banner e para a tela Lojas, e a correção da EQ-315: correção de
importado com assinatura e regra do modelo), expõe tudo numa API REST da loja (`/lojas/{id}/cadastro-erp/...`, dono e admin
alteram) e monta o painel: três páginas ligadas por abas (`/estoque-erp`, `/estoque-erp/regras`,
`/estoque-erp/importados`), a faixa de alerta no topo, o selo na tela Lojas, a linha em Ajustes > ERP e o item no menu.
Nada de regra de negócio no frontend: listas de marcas e capacidades, completude da sugestão e alertas vêm do servidor.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `RegrasCadastroErp.nomes_ignorados` (erp_id → descrição, para a lista "não é celular"); `VistosErp.importados` (erp_id → assinatura e chave do modelo, para a EQ-315); `sugestao_completa(sugestao)` | `backend/app/domain/cadastro_erp.py`, `cadastro_erp_traducao.py`, `cadastro_erp_validacao.py` |
| application | `VoltarParaFila`, `ConfirmarSugestoes`, `ListarImportados`, `AlertasCadastro` (uma loja e várias); `CorrigirItemImportado` com assinatura e regra do modelo (EQ-315); `ResolverPendente(NaoECelular)` guarda a descrição | `backend/app/application/cadastro_erp.py`, `cadastro_erp_memoria.py` |
| adapters / infra | Serialização dos campos novos (jsonb, sem migration); a sincronização grava `vistos.importados`; router e schemas HTTP; erros tipados → HTTP; campo `erp_atencao` em `GET /admin/lojas`; OpenAPI + cliente TS | `adapters/outbound/db/cadastro_erp.py`, `adapters/outbound/mercadophone/fonte.py`, `adapters/inbound/http/{cadastro_erp,schemas_cadastro_erp,admin,erros}.py`, `infra/{dependencias,cadastro_erp}.py`, `main.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` |
| frontend | Hook `useCadastroErp`; peças compartilhadas (cabeçalho com abas e "Sincronizar agora", formulário do aparelho, rótulos dos motivos); páginas Pendentes, Regras e Importados; faixa, selo, linha em Ajustes, item no menu | `frontend/src/features/estoque-erp/*`, `frontend/src/app/estoque-erp/**/page.tsx`, `components/layout/{aviso-situacao,nav-items}.ts(x)`, `features/lojas/lista-lojas.tsx`, `features/configuracoes/erp-config.tsx` |
| agente / prompt | nada | — |

## Contratos

### API (T2; todas com `loja_autorizada_admin_altera`; escritas em `ESCRITAS_DO_ADMIN`)
| Método e rota | Corpo | Resposta | Erros |
|---|---|---|---|
| `GET /lojas/{id}/cadastro-erp` | — | `ResumoCadastroSaida` | 409 `sem_conexao_erp` |
| `GET /lojas/{id}/cadastro-erp/alertas` | — | `AlertasCadastroSaida {alertas: list[str], pendentes: int}` (sem conexão: lista vazia e 0) | — |
| `POST /lojas/{id}/cadastro-erp/classificar` | `{campo: "tipo"\|"disponibilidade", texto: str, valor: bool}` | `ResultadoCadastroSaida {entraram, descartados, pendentes}` | 409 `sem_conexao_erp` |
| `POST /lojas/{id}/cadastro-erp/pendentes/{erp_id}/confirmar` | `{modelo, marca, capacidade_gb, condicao: "novo"\|"seminovo", cor?}` | `ResultadoCadastroSaida` | 409 `ja_resolvido`; 422 `confirmacao_incompleta` com `motivos` |
| `POST /lojas/{id}/cadastro-erp/pendentes/{erp_id}/nao-celular` | — | `ResultadoCadastroSaida` | 409 `ja_resolvido` |
| `POST /lojas/{id}/cadastro-erp/pendentes/confirmar-sugestoes` | `{erp_ids: list[int]}` | `{entraram: int, ignorados: list[int]}` (incompletos ou já resolvidos) | — |
| `POST /lojas/{id}/cadastro-erp/ignorados/{erp_id}/voltar` | — | `204` | 404 se não estava ignorado |
| `GET /lojas/{id}/cadastro-erp/importados?busca=` | — | `list[ImportadoSaida]` | — |
| `PUT /lojas/{id}/cadastro-erp/importados/{sku}` | `{modelo?, marca?, capacidade_gb?, cor?, condicao?}` (sem preço/quantidade; campo extra = 422) | `ImportadoSaida` | 404 `item_nao_importado` |

`ResumoCadastroSaida`:
```
{ ultima_sincronizacao_em, ultimo_status,
  regras: { tipos_celular[], tipos_fora[], disponiveis[], indisponiveis[],
            ignorados: [{erp_produto_id, descricao}] },
  vistos: { tipos: [TextoVisto], disponibilidades: [TextoVisto] } | null,   # TextoVisto {texto, quantidade, parecem_celular, exemplos[], situacao: "celular"|"fora"|"a_venda"|"fora_de_venda"|"nao_classificado"}
  pendentes: [{ erp_produto_id, sku, descricao, tipo, disponibilidade, preco, quantidade,
                motivos: [MotivoPendencia], parcial: CorrecaoSaida,
                sugestao: SugestaoSaida | null, status_sugestao, sugestao_completa: bool,
                criado_em }],
  alertas: [AlertaErp],
  marcas: [str],          # NOMES_MARCAS_CELULAR + marcas do estoque da loja
  capacidades_gb: [int],  # CAPACIDADES_CONHECIDAS
  modelos_conhecidos: [str] }  # modelos distintos do estoque da loja (para sugerir ao digitar)
```
`ImportadoSaida {sku, erp_produto_id, modelo, marca, capacidade_gb, cor, condicao, preco_pix, quantidade, bateria_pct, corrigido: bool}`.
`GET /admin/lojas`: `LojaAdminSchema` ganha `erp_atencao: bool` (algum `AlertaErp` na loja).
Corpo de erro no padrão de `erros.py` (`{"erros": [...], "codigo": ...}`); `confirmacao_incompleta` leva `motivos`.

### Aplicação (T1)
```python
class VoltarParaFila:   async def executar(self, loja_id, erp_produto_id: int) -> None   # NaoEstavaIgnorado
class ConfirmarSugestoes: async def executar(self, loja_id, erp_ids: Sequence[int]) -> ResultadoLote  # (entraram, ignorados)
class ListarImportados: async def executar(self, loja_id, busca: str | None) -> list[ImportadoView]
class AlertasCadastro:
    async def da_loja(self, loja_id) -> AlertasView            # alertas + pendentes; sem conexão -> vazio
    async def das_lojas(self, loja_ids) -> dict[UUID, bool]    # erp_atencao para a tela Lojas
```
- `ResolverPendente(NaoECelular)` grava `nomes_ignorados[id] = descrição do item` (sem IMEI: números de 8+ dígitos
  removidos); `VoltarParaFila` tira o id de `ignorados` e de `nomes_ignorados` (o item volta na próxima sincronização).
- `ConfirmarSugestoes` usa só sugestões `SUGERIDA` com `sugestao_completa` (modelo, marca, capacidade e condição; a cor é
  opcional) e chama a mesma lógica de `ResolverPendente`; o que falta ou já saiu da fila volta em `ignorados`. Um commit por item.
- **EQ-315:** a sincronização guarda em `vistos.importados` a assinatura e a `chave_modelo` de cada aparelho importado;
  `CorrigirItemImportado` usa esses dados para gravar a correção **com assinatura** e, se vier modelo e marca, atualizar
  `modelos[chave]` (vale para os próximos). Sem os dados (antes da primeira sincronização nova), grava sem assinatura, como hoje.
- `sugestao_completa` (domínio) decide se a sugestão permite "Confirmar"; o frontend só lê o booleano.
- `MotivoPendencia`, `AlertaErp` e a situação de cada `TextoVisto` vão como códigos; o texto em português fica no frontend
  (`rotulos.ts`), sem lógica.

### Frontend
- **Hook (T2):** `useCadastroErp(cliente, lojaId)` → `{resumo, carregando, erro, semConexao, recarregar, classificar(campo, texto, valor), confirmar(erpId, dados), naoCelular(erpId), confirmarSugestoes(ids), voltar(erpId)}` e `useImportados(cliente, lojaId, busca)` → `{itens, recarregar, corrigir(sku, dados)}`; `useAlertasCadastro(cliente, lojaId)`. Padrão de `useConexaoErp` (useState/useEffect, sem react-query). Cada ação recarrega o resumo.
- **Peças (T3), só props:** `CabecalhoEstoqueErp({abaAtiva, pendentes, ultimaSincronizacao, sincronizando, aoSincronizar})` (abas como links para as três rotas, com contador em Pendentes); `FormularioAparelho({inicial, marcas, capacidadesGb, modelosConhecidos, exigeTudo, aoSalvar, aoCancelar})` (modelo com sugestões ao digitar, marca e capacidade em `select`, estado em `grupo-opcoes`, cor opcional; `exigeTudo` obriga modelo, marca, capacidade e estado); `rotulos.ts` (`ROTULO_MOTIVO`, `ROTULO_ALERTA`, `ROTULO_SITUACAO`). Só componentes de `components/ui` e tokens.
- **Páginas (T4, T5, T6):** cada uma usa o hook e o cabeçalho; sem conexão, `EmptyState` "Conecte o ERP em Ajustes" com link `?ajuste=erp`. Celular: coluna única; formulário em `sheet` de tela cheia.
- **Atalhos e alertas (T7):** item "Estoque do ERP" em `nav-items.ts` (para quem tem loja; ícone do `lucide-react`); `AvisoSituacao` mostra a faixa de cadastro quando `useAlertasCadastro` traz alerta (texto por `ROTULO_ALERTA`, link `/estoque-erp`), recarregando na troca de rota como o `AvisoGarantia`; `lista-lojas.tsx` mostra `Selo tom="aviso"` "ERP pede atenção" quando `erp_atencao`; `ConexaoPronta` (`erp-config.tsx`) mostra "N aparelhos esperando revisão" com link quando `pendentes > 0`.

## Dados e migrations
Nenhuma migration. Os campos novos (`nomes_ignorados` nas regras; `importados` nos vistos) vão nos jsonb que já existem
(`cadastro_erp_regras.regras` e `.vistos`); a leitura aceita o jsonb antigo sem esses campos (vazio por padrão), com teste.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Aba Pendentes lista os itens com o que veio do ERP, motivo e sugestão | `tests/unit/adapters/test_cadastro_erp_api.py::test_resumo_traz_pendentes_com_sugestao`; `frontend/src/features/estoque-erp/__tests__/pendentes.test.tsx::mostra item, motivo e sugestão` | unit / componente |
| Confirmar tira da fila e aparece em importados sem recarregar | `test_cadastro_erp_api.py::test_confirmar_entra_no_estoque`; `pendentes.test.tsx::confirmar remove da lista` | unit / componente |
| Sugestão incompleta exige o campo que falta | `tests/unit/domain/test_cadastro_erp_validacao.py::test_sugestao_completa`; `formulario-aparelho.test.tsx::exige estado`; `test_cadastro_erp_api.py::test_confirmacao_incompleta_422` | unit / componente |
| Confirmar todas: só as completas entram | `tests/unit/application/test_cadastro_erp.py::test_confirmar_sugestoes_so_completas`; `pendentes.test.tsx::confirmar todas mostra a lista` | unit / componente |
| Classificar tipo no próprio pendente reavalia todos | `pendentes.test.tsx::classificar tipo no item`; `test_cadastro_erp_api.py::test_classificar` | componente / unit |
| Trocar classificação na aba Regras | `regras.test.tsx::troca classificação` | componente |
| Voltar para a fila | `test_cadastro_erp.py::test_voltar_para_fila`; `regras.test.tsx::voltar para a fila` | unit / componente |
| Corrigir importado; preço e quantidade não editáveis; vale para os próximos (EQ-315) | `test_cadastro_erp.py::test_corrigir_importado_com_assinatura_e_regra`; `test_cadastro_erp_api.py::test_put_importado_recusa_preco`; `importados.test.tsx::corrigir modelo` | unit / componente |
| Alertas: faixa e selo | `test_cadastro_erp_api.py::test_alertas`; `tests/unit/adapters/test_admin_lojas_api.py::test_erp_atencao`; `aviso-situacao.test.tsx::faixa do cadastro`; `lista-lojas.test.tsx::selo ERP` | unit / componente |
| Loja sem ERP vê o convite | `test_cadastro_erp_api.py::test_sem_conexao_409`; `pendentes.test.tsx::sem conexão` | unit / componente |
| Ajustes > ERP mostra "N esperando revisão" | `erp-config.test.tsx::linha de pendentes` | componente |
| Rotas protegidas e admin altera | `tests/unit/test_rotas_protegidas.py` (rotas novas em `ESCRITAS_DO_ADMIN`) | unit |
| jsonb antigo sem os campos novos continua lendo | `tests/contract/test_repositorio_cadastro_erp.py::test_le_jsonb_antigo` | contract |
| Textos curtos | `src/test/painel-sem-texto-longo.test.ts` (varredura global) | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Aplicação do cadastro para as telas: voltar da fila, confirmar em lote, importados, alertas, EQ-315 | 1 | — | `backend/app/domain/{cadastro_erp,cadastro_erp_traducao,cadastro_erp_validacao}.py`, `backend/app/application/{cadastro_erp,cadastro_erp_memoria}.py`, `backend/app/adapters/outbound/db/cadastro_erp.py`, `backend/app/adapters/outbound/mercadophone/fonte.py`, `backend/app/infra/cadastro_erp.py`, testes correspondentes | [EQ-347](https://otochpower.atlassian.net/browse/EQ-347) |
| T2 | API HTTP do cadastro + `erp_atencao` + OpenAPI/cliente TS + hooks do frontend | 2 | T1 | `backend/app/adapters/inbound/http/{cadastro_erp,schemas_cadastro_erp,admin,erros}.py`, `backend/app/infra/dependencias.py`, `backend/app/main.py`, `backend/tests/unit/test_rotas_protegidas.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}`, `frontend/src/features/estoque-erp/use-cadastro-erp.ts`, testes correspondentes | [EQ-348](https://otochpower.atlassian.net/browse/EQ-348) |
| T3 | Peças da tela: cabeçalho com abas, formulário do aparelho, rótulos | 2 | T1 | `frontend/src/features/estoque-erp/{cabecalho-estoque-erp,formulario-aparelho,rotulos}.ts(x)` + testes | [EQ-349](https://otochpower.atlassian.net/browse/EQ-349) |
| T4 | Página Pendentes | 3 | T2, T3 | `frontend/src/app/estoque-erp/page.tsx`, `frontend/src/features/estoque-erp/pendentes.tsx` + teste | [EQ-350](https://otochpower.atlassian.net/browse/EQ-350) |
| T5 | Página Regras | 3 | T2, T3 | `frontend/src/app/estoque-erp/regras/page.tsx`, `frontend/src/features/estoque-erp/regras.tsx` + teste | [EQ-351](https://otochpower.atlassian.net/browse/EQ-351) |
| T6 | Página Aparelhos importados | 3 | T2, T3 | `frontend/src/app/estoque-erp/importados/page.tsx`, `frontend/src/features/estoque-erp/importados.tsx` + teste | [EQ-352](https://otochpower.atlassian.net/browse/EQ-352) |
| T7 | Menu, faixa de alerta, selo na tela Lojas e linha em Ajustes > ERP | 3 | T2, T3 | `frontend/src/components/layout/{nav-items,aviso-situacao}.ts(x)`, `frontend/src/features/lojas/lista-lojas.tsx`, `frontend/src/features/configuracoes/erp-config.tsx` + testes | [EQ-353](https://otochpower.atlassian.net/browse/EQ-353) |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` +
cliente TS: T2 · `src/test/textos-curtos` (listas por pasta, ex. `configuracoes/erp-textos.test.ts`): T7 na onda 3.

## Riscos e decisões
- **Abas como rotas** (três páginas) em vez de abas numa página — motivo: páginas independentes permitem três operários em
  paralelo na onda 3 e links diretos (faixa, Ajustes) para a aba certa.
- **Sem migration**: campos novos nos jsonb existentes, com leitura tolerante ao formato antigo. Risco: jsonb maior a cada
  sincronização (`vistos.importados` com ~2,6 mil itens na unidade da demo ≈ 300 KB). Aceitável; se pesar, vira tabela.
- **"Voltar para a fila" não é imediato**: o servidor não guarda o item ignorado inteiro; volta na próxima sincronização.
  Registrado no PRD.
- **Faixa recarregada a cada troca de rota** (como o `AvisoGarantia`): um GET leve (`/alertas`), não o resumo inteiro.
- **Ordem com as outras specs**: esta branch nasce da `origin/main` depois do merge da PR aberta (#483, spec 045). As
  correções pós-deploy da 042 (IMEI no nome, modelo da IA por provedor, log) ficam numa spec própria, depois desta.

## Fora do escopo técnico
- Apagar regra de modelo aprendida; sugestão da IA sob demanda; papéis de usuário (spec 046).
- Paginação da fila e dos importados (≤ algumas centenas por loja; busca no servidor resolve).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-16 | Implementada (EQ-347 a EQ-353). Ajustes: `marcas` e `modelos_conhecidos` vêm dos aparelhos importados; PUT de importado com corpo vazio devolve 422; título de aba "Estoque do ERP" (layout da rota); revisão do PR #484: corrigir só o modelo ou só a marca de um importado completa o outro campo com o valor atual da linha, para a regra valer para os próximos |
