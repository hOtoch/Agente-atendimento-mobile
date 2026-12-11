# Tech-spec 023 — Preço por aparelho, condição e data; cor só quando muda o valor; lista de cores

- **Status:** aprovado em 2026-12-10 (aprovação automática autorizada pelo dono)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M34 — Preço sem enrolação e lista de cores`
- **Branch:** `milestone/m34-preco-cor-condicao`

## Resumo da solução
A decisão "o preço sai?" passa a ser **uma função pura do domínio** (`decidir_preco`). Ela recebe os itens em estoque do modelo e o que o cliente já disse, e devolve um de 4 resultados: falta um dado (capacidade ou data), dois preços (novo e seminovo), pedir a cor ou o preço exato. Com isso saem a liberação no 2º pedido (`PEDIDOS_PARA_LIBERAR`) e a faixa "a partir de". A lista de cores (todas, uma por linha, com a primeira letra maiúscula) e a escolha da cor mais barata também viram funções do domínio. `consultar_preco` e `consultar_estoque` só aplicam essas decisões e devolvem `texto_pronto`. Um gancho novo do turno detecta desconto ou desinteresse depois de um preço e oferece a cor mais barata uma vez. `liberar_desconto` respeita a mesma ordem.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `decidir_preco` e os tipos do resultado. `lista_de_cores`, `formatar_lista_cores`, `cor_mais_barata`. `mostra_desinteresse` | `backend/app/domain/preco_aparelho.py`, `backend/app/domain/cores.py`, `backend/app/domain/desinteresse.py` (novo) |
| application | Estado novo (`vezes_cor_pedida`, `preco_mostrado`, `oferta_cor_barata_feita`), `consultar_preco` reescrita, `consultar_estoque` com a lista completa, gancho `cor_mais_barata`, ordem em `liberar_desconto` | `estado.py`, `ferramentas/preco.py`, `ferramentas/estoque.py`, `ferramentas/negociacao.py`, `turno/pedidos_preco.py`, `turno/preco_pedido.py`, `turno/cor_mais_barata.py` (novo), `turno/__init__.py` |
| agente / prompt | Tirar "no máximo 3" das cores, a faixa e a regra dos 2 pedidos. A lista de cores e a oferta de cor vão como `texto_pronto` | `templates/sistema_base.md` |
| frontend / infra | — | — |

## Contratos
```python
# backend/app/domain/preco_aparelho.py  (T1)
@dataclass(frozen=True, slots=True)
class FaltaDado:            # nenhum valor sai
    dado: Literal["capacidade", "data"]

@dataclass(frozen=True, slots=True)
class DoisPrecos:           # condicao nao dita e as duas existem; novo primeiro
    novo: ItemEstoque       # item de referencia (cor mais cara do novo)
    seminovo: ItemEstoque   # idem do seminovo

@dataclass(frozen=True, slots=True)
class PedirCor:             # cores com precos diferentes e cor nao escolhida
    cores: tuple[str, ...]  # todas, sem repetir, na ordem de lista_de_cores
    insistencia: bool       # True quando ja foi pedida antes (texto de insistencia)

@dataclass(frozen=True, slots=True)
class PrecoExato:
    item: ItemEstoque       # o item cujo preco_pix vale (cor escolhida, unica, mesmo preco ou a mais cara)
    cor_assumida: bool      # True quando o cliente nao escolheu e saiu a mais cara

DecisaoPreco = FaltaDado | DoisPrecos | PedirCor | PrecoExato

def decidir_preco(
    itens: Sequence[ItemEstoque],          # do modelo, ja filtrados por orcamento; nao vazio
    *,
    capacidade: Capacidade | None,
    condicao: Condicao | None,
    cor: str | None,                       # cor escolhida (comparada por chave_cor)
    data_respondida: bool,                 # data na ficha OU "nao sei" registrado
    cor_sem_preferencia: bool,             # "tanto faz" para cor
    vezes_cor_pedida: int,                 # quantas vezes consultar_preco ja devolveu PedirCor
) -> DecisaoPreco: ...
# Ordem: capacidade (se ha mais de uma e nao foi dita) -> data -> condicao (DoisPrecos) -> cor.
# Cor: precos iguais entre as cores do aparelho+condicao (ou uma cor so) -> PrecoExato.
# Diferentes e sem cor escolhida:
#   vezes == 0                              -> PedirCor(insistencia=False)   (mesmo com "tanto faz")
#   vezes == 1 e sem "tanto faz"            -> PedirCor(insistencia=True)
#   vezes >= 2, ou vezes >= 1 com "tanto faz" -> PrecoExato(cor mais cara, cor_assumida=True)
# DoisPrecos: item de referencia de cada condicao = o de maior preco_pix (cor mais cara).

# backend/app/domain/cores.py  (T2)
def lista_de_cores(itens: Sequence[ItemEstoque]) -> tuple[str, ...]
    # cores informadas, sem repetir (chave_cor), nome ao cliente (cor_ao_cliente), primeira letra maiuscula
    # ("rosa" -> "Rosa", "Desert Titanium" fica igual); ordem: mais unidades primeiro
def formatar_lista_cores(cores: Sequence[str]) -> str          # "- Preto\n- Azul\n- Rosa"
def cor_mais_barata(itens: Sequence[ItemEstoque], referencia: ItemEstoque) -> ItemEstoque | None
    # mesmo modelo+capacidade+condicao, cor diferente e preco_pix MENOR que o da referencia; a mais barata; None se nao ha

# backend/app/domain/desinteresse.py  (T2)
def mostra_desinteresse(texto: str) -> bool
    # "caro", "salgado", "puxado", "vou pensar", "nao compensa", "fora do orcamento", "ta muito"... sem acento/caixa
```
- **Estado** (T1, `estado.py`, com leitura tolerante de dados antigos):
  - `vezes_cor_pedida: int = 0` (somado por `consultar_preco` a cada `PedirCor`; zera quando muda modelo, capacidade ou condição)
  - `preco_mostrado: dict | None = None` (`{"sku": str, "preco_pix": str}`, gravado por `consultar_preco` no `PrecoExato`)
  - `oferta_cor_barata_feita: list[str] = []` (chaves `modelo|capacidade|condicao` já ofertadas)
- `CampoPreferencia.DATA_COMPRA` (T1, `preferencia.py`): "ainda não sei" para a data conta como respondida.
- Saídas de `consultar_preco` (T3): `status` ∈ `bloqueado` (falta capacidade ou data, com `proxima_pergunta`), `dois_precos`, `pedir_cor`, `preco`. Sai o `faixa`. Todas, menos `bloqueado`, trazem `texto_pronto`.

## Dados e migrations
Nenhuma tabela. O estado da conversa é JSON: campos novos com padrão na leitura (`dados.get(...)`). `pedidos_de_preco` e `capacidade_ignorada` continuam sendo lidos (compatibilidade), mas não liberam mais o preço.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Sem data: nenhum valor, nem no 3º pedido | `tests/unit/domain/test_preco_aparelho.py::test_sem_data_nunca_libera` + `tests/unit/agente/ferramentas/test_consultar_preco_trava.py::test_sem_data_bloqueia_no_terceiro_pedido` | unit |
| Sem capacidade: sem valor nem "a partir de" | `test_preco_aparelho.py::test_sem_capacidade_pede_capacidade`, `test_consultar_preco.py::test_sem_faixa` | unit |
| Condição não dita: dois preços, novo primeiro | `test_preco_aparelho.py::test_dois_precos_novo_primeiro`, `test_consultar_preco.py::test_texto_dois_precos_novo_primeiro` | unit |
| Cores no mesmo preço: valor sem cor | `test_preco_aparelho.py::test_cores_mesmo_preco_libera` (regressão rodada 4: "depende da cor" com cores no mesmo preço) | unit |
| Cores com preços diferentes: lista + aviso, sem valor | `test_preco_aparelho.py::test_cores_precos_diferentes_pede_cor`, `test_consultar_preco.py::test_pedir_cor_sem_valor` | unit |
| Insistência e depois "tanto faz" → cor mais cara | `test_preco_aparelho.py::test_tanto_faz_apos_insistir_mais_cara` | unit |
| Desconto/desinteresse → cor mais barata, uma vez | `tests/unit/agente/turno/test_cor_mais_barata.py`, `tests/unit/domain/test_desinteresse.py`, `test_negociacao.py::test_desconto_oferece_cor_barata_antes` | unit |
| Lista com todas as cores, "- " e maiúscula | `tests/unit/domain/test_cores.py::test_lista_*`, `tests/unit/agente/ferramentas/test_estoque_cores.py::test_lista_todas_as_cores` | unit |
| Cor inexistente: diz que não tem e lista todas | `test_consultar_estoque.py::test_cor_inexistente_lista_todas` (regressão rodada 4: Influente pediu rosa/lilás sem alternativas) | unit |
| Regressões da rodada 4 | Docstrings citam 2026-12-09 e o caso; roteiro fake (`evals.roteiro --modo fake`) verde | unit / eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio: `decidir_preco` e campos novos do estado | 1 | — | `domain/preco_aparelho.py`, `domain/preferencia.py`, `application/agente/estado.py` e os testes deles | #388 |
| T2 | Domínio: lista de cores, cor mais barata e desinteresse | 1 | — | `domain/cores.py`, `domain/desinteresse.py` (novo) e os testes deles | #389 |
| T3 | `consultar_preco` com a nova trava (sem faixa, dois preços, pedir cor) + prompt + roteiro fake | 2 | T1, T2 | `ferramentas/preco.py`, `ferramentas/usado.py` (só se usar `liberar_preco_aparelho`), `turno/pedidos_preco.py`, `turno/preco_pedido.py`, `turno/repeticao.py`, `templates/sistema_base.md`, `backend/evals/**` e testes | #390 |
| T4 | `consultar_estoque`: todas as cores em lista pronta | 2 | T2 | `ferramentas/estoque.py` e testes | #391 |
| T5 | Cor mais barata ao pedir desconto ou mostrar desinteresse | 2 | T1, T2 | `turno/cor_mais_barata.py` (novo), `turno/__init__.py`, `ferramentas/negociacao.py` e testes | #392 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém · `templates/sistema_base.md` e `evals/`: T3.

## Riscos e decisões
- Trava total na data pode irritar quem quer só o valor → decisão do dono (2026-12-10). A pergunta da data é curta e "ainda não sei" conta como resposta.
- Tirar a faixa muda cenários do roteiro e do eval fake → T3 é dona de `evals/` e ajusta as expectativas no mesmo commit. O roteiro real roda no CD só se a conversa mudou (CLAUDE.md §1.6).
- `recomendar_aparelho` continua mostrando o preço junto da recomendação (fluxo de orçamento, sem trava) → fora desta spec, sem mudança.
- Oferta da cor mais barata no gancho do turno, e não só no prompt — motivo: o código decide (CLAUDE.md §1.1). O gancho acrescenta o `texto_pronto` à resposta se a IA não o trouxe, como o `preco_pedido`.

## Fora do escopo técnico
- Política de desconto por loja, concorrente e os demais itens da rodada 4.
- `calcular_proposta`, troca e fechamento.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-10 | Rascunho inicial, aprovado automaticamente (autorização do dono na conversa) |
| 2026-12-10 | Onda 1 (#388, #389): `oferta_cor_barata_feita` é `tuple[str, ...]` (lista no JSON); `DATA_COMPRA` fica fora do enum `sem_preferencia` de `registrar_interesse` (snapshot das ferramentas/cache) e é detectada pela fala; `decidir_preco` usa um helper próprio de cores que a #390 troca por `lista_de_cores`; `mostra_desinteresse` também reconhece pedido de desconto explícito |
| 2026-12-10 | Onda 2 (#390–#392): estado ganhou `cor_pedida_para` (zera `vezes_cor_pedida` ao mudar o aparelho); item confirmado também passa pela trava da data; `dois_precos` em lista sem negrito; `preco_mostrado.preco_pix` = preço do item; `ContextoTurno` ganhou `estoque` e `config` para o gancho `cor_mais_barata`; a oferta em `liberar_desconto` vale só para `mais_desconto`. Integração: capacidade e data ignoradas voltam a ser perguntadas quando o cliente pede o preço, e a insistência de `pedir_cor` não é cortada pelo gancho `repeticao` (`podem_ser_perguntados_de_novo`) |
| 2026-12-10 | Implementada (M34, #388–#392) |
