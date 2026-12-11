# Tech-spec 024 — Negociação e preço seguro

- **Status:** aprovado em 2026-12-10 (aprovação automática autorizada pelo dono)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M35 — Negociação e preço seguro`
- **Branch:** `milestone/m35-negociacao-preco-seguro`

## Resumo da solução
O domínio ganha quatro peças:
- o teto de desconto em % do preço (`PoliticaDesconto.teto_pct`, com `teto_para(preco)`);
- a decisão sobre o preço do concorrente (`decidir_concorrente`);
- a detecção da ameaça de ir embora (`ameaca_ir_embora`);
- o limite da troca (`limitar_troca`) e a ordem nova dos equivalentes.

A config da loja ganha `desconto_teto_pct`: migration `0019`, API, planilha, painel.

No agente:
- `liberar_desconto` libera o degrau assim que há `preco_mostrado`;
- a ferramenta nova `comparar_concorrente(valor)` devolve `texto_pronto`;
- o gancho `ameaca` faz a contraproposta ou chama o vendedor, e o `pergunta_final` não acrescenta pergunta de cadastro nesse turno;
- a recomendação respeita a marca e só mostra "mais em conta" quando o cliente fala de preço baixo;
- a troca é limitada pelo menor preço de venda do modelo, e a parcela com troca sai da diferença;
- a `validacao_saida` tira a frase "não temos <modelo>" quando o modelo está disponível.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `PoliticaDesconto.teto_pct` e `teto_para`, `decidir_concorrente`, `ameaca_ir_embora`, `limitar_troca`, ordem de `equivalentes`, filtro de marca e "mais em conta" | `desconto.py`, `negociacao_fala.py` (novo), `troca.py`, `catalogo.py`, `recomendacao.py` |
| application | Config com `desconto_teto_pct`. `liberar_desconto` com `preco_mostrado`, ferramenta `comparar_concorrente`, gancho `ameaca`, limite da troca em `registrar_usado` e na proposta, parcela com troca, correção de "não temos" | `config/*`, `ferramentas/negociacao.py`, `ferramentas/concorrente.py` (novo), `ferramentas/__init__.py`, `turno/ameaca.py` (novo), `turno/__init__.py`, `turno/pergunta_final.py`, `ferramentas/usado.py`, `ferramentas/preco.py`, `proposta.py`, `turno/validacao_saida.py`, `ferramentas/recomendacao.py` |
| adapters / infra | Coluna `regras_preco.desconto_teto_pct`, schema HTTP, leitor da planilha | `db/models.py`, `db/config.py`, `migrations/versions/0019_desconto_teto_pct.py`, `http/schemas_config.py`, `http/config.py`, `planilhas/leitor.py` |
| frontend | Campo "Desconto máximo (% do preço)" no passo Preço | `features/onboarding/passo-preco.tsx` (+ testes), `lib/api/*` gerado |
| agente / prompt | Concorrente, ameaça, desconto antes da ficha | `templates/sistema_base.md` |

## Contratos
```python
# domain/desconto.py (T1)
@dataclass(frozen=True, slots=True)
class PoliticaDesconto:
    teto: Dinheiro                     # teto em reais (legado; vale quando teto_pct e None)
    degrau: Dinheiro
    teto_pct: Decimal | None = None    # 0 < pct <= 100
    def teto_para(self, preco: Dinheiro | None) -> Dinheiro: ...
        # pct e preco -> preco * pct / 100 (ROUND_HALF_UP, 2 casas); senao -> teto

@dataclass(frozen=True, slots=True)
class NossoJaEMenor:   nosso: Dinheiro
@dataclass(frozen=True, slots=True)
class CobrirComDesconto:  estado: EstadoDesconto; total: Dinheiro; cobre: bool  # cobre=False -> tambem vendedor
@dataclass(frozen=True, slots=True)
class ConcorrenteAoVendedor:  motivo: str   # "valor_suspeito" (< 50% do nosso) ou "acima_do_teto"
DecisaoConcorrente = NossoJaEMenor | CobrirComDesconto | ConcorrenteAoVendedor

def decidir_concorrente(
    nosso: Dinheiro, deles: Dinheiro, politica: PoliticaDesconto, estado: EstadoDesconto
) -> DecisaoConcorrente
    # degraus inteiros a partir de estado.liberado ate cobrir (nosso - total <= deles) ou o teto_para(nosso)

# domain/negociacao_fala.py (T1)
def ameaca_ir_embora(texto: str) -> bool     # "vou embora", "vou comprar em outro lugar/outra loja", "deixa pra la"...
def cita_concorrente(texto: str) -> bool     # "outra loja", "concorrente", "no site X", "la na ..." (+ valor ou nao)

# domain/troca.py (T3)
def limitar_troca(valor: Dinheiro, precos_venda_do_modelo: Iterable[Dinheiro]) -> Dinheiro
    # min(valor, menor preco); sem precos -> valor

# domain/recomendacao.py (T4)
# recomendar(...) e as sugestoes sem orcamento recebem `marca: str | None` (so a marca) e `pediu_barato: bool`
def pede_barato(texto: str) -> bool          # "barato", "mais em conta", "economico", "simples", "nao quero gastar muito"
```
- Config (T2): `ConfigPreco.politica.teto_pct` lido de `regras_preco.desconto_teto_pct` (`Numeric(5,2)`, nulo). API `PUT/GET /lojas/{id}/config/preco` com `desconto_teto_pct: number | null` (0 < x ≤ 100). Planilha: coluna "Desconto máximo (%)" opcional.
- Ferramenta `comparar_concorrente` (T5): entrada `{"valor": "4999", "forma": "pix"|"cartao"|null}`. Saída `status` ∈ `nosso_menor` | `desconto` | `vendedor` | `sem_preco_mostrado`, com `texto_pronto`. Usa `preco_mostrado` (spec 023) e o mesmo `EstadoDesconto` de `liberar_desconto`.
- Evento novo: `concorrente_comparado` `{nosso, deles, decisao}`.

## Dados e migrations
`0019_desconto_teto_pct`: `ALTER TABLE regras_preco ADD COLUMN desconto_teto_pct NUMERIC(5,2) NULL`. O downgrade apaga a coluna. Lojas existentes ficam com nulo (teto em reais, sem mudança).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Teto 3% em degraus de 50 e vendedor no 4º | `tests/unit/domain/test_desconto.py::test_teto_percentual_*` + `tests/unit/agente/ferramentas/test_negociacao.py::test_degraus_com_teto_percentual` | unit |
| Loja sem % usa o teto em reais | `test_desconto.py::test_sem_pct_vale_teto_em_reais`, integração de config | unit / integration |
| Degrau na hora com preço mostrado | `test_negociacao.py::test_desconto_antes_da_ficha_com_preco_mostrado` (regressão rodada 4: "ficha pronta" 5 vezes) | unit |
| Concorrente mais caro / mais barato / suspeito | `tests/unit/domain/test_desconto.py::test_concorrente_*`, `tests/unit/agente/ferramentas/test_concorrente.py` (regressão: R$ 3.600 x R$ 4.999) | unit |
| Ameaça → contraproposta ou vendedor, sem pergunta de cadastro | `tests/unit/domain/test_negociacao_fala.py`, `tests/unit/agente/turno/test_ameaca.py`, `test_pergunta_final.py::test_sem_pergunta_de_cadastro_na_ameaca` | unit |
| Sem "mais em conta" sem pedido; marca respeitada | `tests/unit/domain/test_recomendacao.py::test_marca_*`, `tests/unit/agente/ferramentas/test_recomendacao*.py` (regressão: Motorola para "um iPhone bom") | unit |
| Troca limitada ao menor preço de venda | `test_troca.py::test_limitar_troca_*`, `test_usado*.py::test_estimativa_limitada_ao_preco_de_venda` (regressão: R$ 4.100 x R$ 3.500) | unit |
| Parcela com troca sobre a diferença | `test_consultar_preco*.py::test_parcela_com_troca_sobre_a_diferenca` (regressão: 18x igual com e sem troca) | unit |
| "Não temos" de modelo disponível sai da resposta | `tests/unit/agente/turno/test_validacao_saida.py::test_negacao_de_modelo_disponivel_sai` (regressão: "não temos 13 nem 14") | unit |
| Equivalente de lançamento mais próximo | `tests/unit/domain/test_catalogo.py::test_equivalente_ano_mais_proximo` (regressão: S26 Ultra para S24 FE) | unit |
| Migration e API do % | `tests/integration/...config_preco...`, `test_openapi.py` | integration |
| Campo % no painel | `frontend/src/features/onboarding/passo-preco.test.tsx` | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio: teto em %, decisão do concorrente e falas de negociação | 1 | — | `domain/desconto.py`, `domain/negociacao_fala.py` (novo) e testes | #403 |
| T3 | Domínio: limite da troca e equivalente de lançamento mais próximo | 1 | — | `domain/troca.py`, `domain/catalogo.py` e testes | #404 |
| T4 | Recomendação: só a marca pedida e "mais em conta" só a pedido | 1 | — | `domain/recomendacao.py`, `ferramentas/recomendacao.py` e testes | #405 |
| T2 | Config: `desconto_teto_pct` (migration 0019, API, planilha, cliente TS) | 2 | T1 | `db/models.py`, `db/config.py`, `migrations/versions/0019_*`, `application/config/*`, `http/schemas_config.py`, `http/config.py`, `planilhas/leitor.py`, `scripts/exportar_openapi` (rodar), `frontend/src/lib/api/*` e testes | #406 |
| T5 | Agente: desconto antes da ficha, concorrente e ameaça | 2 | T1 | `ferramentas/negociacao.py`, `ferramentas/concorrente.py` (novo), `ferramentas/__init__.py`, `turno/ameaca.py` (novo), `turno/__init__.py`, `turno/pergunta_final.py`, `templates/sistema_base.md`, snapshots de ferramentas/prompt, `backend/evals/**` e testes | #407 |
| T6 | Agente: troca limitada, parcela com troca e "não temos" corrigido | 2 | T3 | `ferramentas/usado.py`, `ferramentas/preco.py`, `proposta.py`, `turno/validacao_saida.py` e testes | #408 |
| T7 | Painel: campo "Desconto máximo (% do preço)" | 3 | T2 | `frontend/src/features/onboarding/passo-preco.tsx` e testes do onboarding | #409 |

**Arquivos compartilhados e dono por onda:** migrations, `openapi.json` e cliente TS: T2 (onda 2) · `sistema_base.md` e `evals/`: T5 · `pyproject.toml`/`uv.lock`: ninguém.

## Riscos e decisões
- O teto em % depende do preço mostrado. Sem `preco_mostrado` (desconto pedido na proposta), o teto usa o preço do item da proposta.
- A ferramenta nova muda o prefixo de cache do prompt e o snapshot das ferramentas → T5 regenera só a entrada nova.
- Correção de "não temos" na saída: só remove frases, nunca escreve, e só quando o estoque respondeu. Estoque fora do ar não corrige.
- O CD roda o roteiro real se a chave existir (no M34 faltou `ROTEIRO_ANTHROPIC_API_KEY`).

## Fora do escopo técnico
- Preço mínimo de item.
- Desconto por forma de pagamento (já existe à parte).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-10 | Rascunho inicial, aprovado automaticamente (autorização do dono) |
| 2026-12-11 | Ondas 1 e 2 (#403–#408): sem evento `concorrente_comparado` (ferramentas não emitem eventos; os valores ficam no rastro); a comparação com o concorrente é sempre contra o nosso Pix; gancho `ameaca` em três camadas (nota, verificador, contraproposta do código); helpers novos `application/agente/troca_limite.py` e `domain/negacao_estoque.py` (só iPhone); a parcela com troca não reproduziu erro de cálculo, e a ferramenta passou a devolver `sem_troca` separado (o caso da rodada 4 era a parcela de um valor colada no outro); recomendação sem "mais em conta" mostra os modelos mais novos da marca. Integração: `desconto_total` e `pode_negociar_mais` da proposta passam pelo teto em %; o modelo de planilha de taxas ganhou "Desconto máximo (%)" |
| 2026-12-11 | Implementada (M35, #403–#409) |
