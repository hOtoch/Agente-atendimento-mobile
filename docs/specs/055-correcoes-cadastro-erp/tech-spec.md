# Tech-spec 055 — Correções do cadastro do ERP vistas em produção

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-424](https://otochpower.atlassian.net/browse/EQ-424)), uma onda só
- **Branch:** `task/055-correcoes-cadastro-erp`

## Resumo da solução
- **Tradução** (`cadastro_erp_traducao.py`): nome do ERP com IMEI, número de série ou número longo nunca vale como modelo
  certo, nem pelo caminho do "cadastro estruturado". Ganha o motivo novo `MODELO_COM_IMEI`. A marca no começo do nome sai
  quando é igual à marca resolvida (só para o texto do ERP, não para correção nem para regra aprendida).
- **Validação da sugestão** (`cadastro_erp_validacao.py`): a mesma retirada da marca no modelo sugerido pela IA.
- **Sugestão da IA** (`sugerir_cadastro.py` + repositórios): `CADASTRO_ERP_MODELO` vazio usa `LLM_MODEL`; `ErroLLM` vai
  para o log (loja, item, status, motivo); a fila de sugestão pula itens com `erro` já tentados hoje e as lojas no teto do
  dia (EQ-318).
- **Painel**: "Estoque do ERP" vira "Estoque" no menu, no título da tela e no título da aba; rótulo do motivo novo.
- Sem migration: o motivo é texto no jsonb do pendente; o item já importado com IMEI volta a ser pendente na próxima
  sincronização porque a tradução muda.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `MotivoPendencia.MODELO_COM_IMEI`; `tem_identificador(texto)` (IMEI, "SN", serial, número de 8+ dígitos); `sem_marca_no_inicio(nome, marca)`; `_modelo_e_marca` recusa texto com identificador; `validar_sugestao` tira a marca do começo | `backend/app/domain/{cadastro_erp,cadastro_erp_traducao,cadastro_erp_validacao}.py` |
| application | `SugerirPendentes`: log do `ErroLLM`; passa `hoje` e o teto para a fila; porta `RepositorioCadastroErp.pendentes_para_sugerir(limite, *, hoje, teto)` | `backend/app/application/{sugerir_cadastro,cadastro_erp_portas,cadastro_erp_memoria}.py` |
| adapters / infra | SQL da fila com os dois filtros novos; `settings.cadastro_erp_modelo = ""`; `criar_llm_cadastro` cai em `llm_model`; `.env.example` | `backend/app/adapters/outbound/db/cadastro_erp.py`, `backend/app/infra/{settings,llm}.py`, `.env.example` |
| frontend | rótulo `modelo_com_imei`; "Estoque" no menu, no `<h1>` do cabeçalho e no `metadata.title` | `frontend/src/features/estoque-erp/{rotulos.ts,cabecalho-estoque-erp.tsx}`, `frontend/src/app/estoque-erp/layout.tsx`, `frontend/src/components/layout/nav-items.ts` |

## Contratos
```python
# domain/cadastro_erp.py
class MotivoPendencia(StrEnum):
    ...  # os 6 de hoje, nesta ordem
    MODELO_COM_IMEI = "modelo_com_imei"   # no fim: a ordem dos motivos na tela segue o enum

# domain/cadastro_erp_traducao.py
def tem_identificador(texto: str) -> bool:
    """IMEI, "SN"/serial ou numero de 8+ digitos no texto (normalizado)."""

def sem_marca_no_inicio(nome: str, marca: str) -> str:
    """Tira `marca` do comeco de `nome` (sem caixa/acento, palavra inteira); nunca devolve vazio:
    se sobrar nada, devolve `nome` como veio. "Samsung A17"/"Samsung" -> "A17"; "Moto G9"/"Motorola" -> igual."""

# application/cadastro_erp_portas.py
class RepositorioCadastroErp(Protocol):
    async def pendentes_para_sugerir(
        self, limite: int, *, hoje: date, teto: int
    ) -> list[tuple[UUID, PendenteGuardado]]:
        """Sem sugestao, ou `teto`, ou `erro` com `sugerido_em` antes de `hoje` (Brasilia); exclui as lojas com
        `sugestoes_dia == hoje` e `sugestoes_qtd >= teto`. Mais antigos primeiro."""
```
- Regra da tradução, em `_modelo_e_marca`: correção da loja e regra aprendida continuam primeiro. Depois, se o texto do ERP
  `tem_identificador`, o modelo é incerto e o motivo `MODELO_COM_IMEI` entra (o iPhone conhecido também passa por aqui:
  `ModeloAparelho.de` não limpa o texto). Senão, os caminhos de hoje; o nome aceito passa por `sem_marca_no_inicio` com a
  marca resolvida. `MODELO_COM_IMEI` vem junto com `MODELO_INCERTO` (a tela e o "confirmar" tratam igual).
- Log do erro: `logger.warning("sugestao do cadastro falhou", extra={"loja_id", "erp_produto_id", "status", "modelo", "motivo": str(erro)})`,
  no padrão de log de `application/estoque_erp.py`. Sem a chave nem o texto do item no log.
- OpenAPI: o enum `MotivoPendencia` do schema ganha `modelo_com_imei` (exportar e regerar o cliente TS).

## Dados e migrations
Sem migration. `motivos` é lista de texto no jsonb de `cadastro_erp_pendentes`; pendente antigo não tem o código novo e lê
como antes. O aparelho 4331237 sai de `estoque_local` na próxima sincronização (a tradução passa a dar `Pendente`), entra na
fila e recebe sugestão na rodada seguinte.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Item 4331237 da Laviola (IMEI no nome, estruturado) fica pendente com `MODELO_COM_IMEI` | `tests/unit/domain/test_cadastro_erp_traducao.py::test_laviola_g6_plus_com_imei_no_nome_fica_pendente` (regressão 2026-12-17) | unit |
| "SN:"/"IMEI:" no nome → mesmo motivo | `test_nome_com_sn_ou_imei_vazio_fica_pendente` | unit |
| "Samsung A17", "Motorola G9 Plus", "Realme C55" perdem a marca; "iPhone 13", "Galaxy A10" não | `test_marca_no_inicio_do_nome_sai` (parametrizado), `test_sem_marca_no_inicio` | unit |
| Sugestão "Motorola G6 Plus" vira "G6 Plus" | `tests/unit/domain/test_cadastro_erp_validacao.py::test_sugestao_sem_marca_no_inicio` | unit |
| Correção "Samsung A10" fica como digitada | `test_correcao_da_loja_mantem_a_marca_no_nome` | unit |
| Sem `CADASTRO_ERP_MODELO` usa `LLM_MODEL`; com ela, a variável | `tests/unit/infra/test_llm_fabrica.py::test_llm_do_cadastro_sem_a_variavel_usa_o_modelo_da_conversa` e `::test_llm_do_cadastro_com_a_variavel_usa_o_modelo_dela` | unit |
| Falha loga loja/item/motivo; não repete no mesmo dia; repete no seguinte | `tests/unit/application/test_sugerir_cadastro.py::test_erro_da_ia_vai_para_o_log_com_loja_item_e_motivo`, `::test_erro_da_ia_fica_erro_so_volta_no_dia_seguinte`; contrato `tests/contract/contrato_repositorio_cadastro_erp.py::test_erro_de_hoje_nao_volta_e_o_de_ontem_volta` | unit + contract (memória e SQL) |
| Loja no teto não ocupa a rodada | `tests/contract/contrato_repositorio_cadastro_erp.py::test_loja_no_teto_nao_ocupa_a_rodada_das_outras` e `test_sugerir_cadastro.py::test_loja_no_teto_nao_ocupa_a_rodada_das_outras` | contract (memória e SQL) |
| Menu, título e aba "Estoque" | `nav-items.test.ts`, `app-shell.test.tsx`, `cabecalho-estoque-erp.test.tsx`, `app/titulos.test.ts` | componente |
| Rótulo do motivo novo | `rotulos.test.ts` (cobertura dos códigos) | componente |
| Laviola em produção: G6 Plus em Pendentes, marcas fora do nome | conferência depois do deploy (só leitura no banco) | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Tradução: IMEI no nome vira pendente e marca sai do começo do nome (ERP e sugestão) | 1 | — | `backend/app/domain/{cadastro_erp,cadastro_erp_traducao,cadastro_erp_validacao}.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}`, `frontend/src/features/estoque-erp/rotulos.ts` + testes | EQ-425 |
| T2 | Sugestão da IA: modelo da conversa por padrão, log da falha, erro só no dia seguinte e loja no teto fora da rodada (EQ-318) | 1 | — | `backend/app/application/{sugerir_cadastro,cadastro_erp_portas,cadastro_erp_memoria}.py`, `backend/app/adapters/outbound/db/cadastro_erp.py`, `backend/app/infra/{settings,llm}.py`, `.env.example` + testes | EQ-426 |
| T3 | Painel: "Estoque do ERP" vira "Estoque" | 1 | — | `frontend/src/components/layout/nav-items.ts`, `frontend/src/features/estoque-erp/cabecalho-estoque-erp.tsx`, `frontend/src/app/estoque-erp/layout.tsx` + `nav-items.test.ts`, `app-shell.test.tsx`, `cabecalho-estoque-erp.test.tsx`, `importados.test.tsx`, `app/titulos.test.ts` | EQ-427 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T1.

## Riscos e decisões
- **O G6 Plus some do estoque da IA até alguém confirmar** → aceito pelo dono (PRD); a sugestão chega na rodada seguinte à
  sincronização e a tela mostra o item.
- **Tirar a marca muda o nome de aparelhos já no estoque** ("Samsung A51" → "A51") → a busca do agente (`resolver_modelo`)
  já casa com e sem a marca na frente; leads com o nome antigo na ficha continuam casando pelo mesmo motivo.
- **`LLM_MODEL` é mais caro que um modelo "mini"** → o teto diário (200/loja) continua; a variável continua para baratear.
- **Erro só no dia seguinte** usa `sugerido_em` (já gravado) no fuso de Brasília; nada de coluna nova.
- `tem_identificador` não usa o `tem_imei` do ERP (campo IMEI preenchido é normal em celular); só o texto do nome importa.

## Fora do escopo técnico
- Renomear rota, pasta `estoque-erp` ou identificadores do código.
- Reescrever regras de modelo já aprendidas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Aprovada pelo dono; publicada no Jira (EQ-424, subtarefas EQ-425 a EQ-427) |
| 2026-12-17 | Implementada (EQ-425 a EQ-427), sem desvios de comportamento |
| 2026-12-17 | Revisão do PR #493 (rodada 1): nomes dos testes no mapa critério → teste corrigidos para os reais |
