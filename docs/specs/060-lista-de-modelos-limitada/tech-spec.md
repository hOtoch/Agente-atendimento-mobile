# Tech-spec 060 — Lista de modelos limitada a 3

- **Status:** aprovado em 2026-12-18
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa simples (EQ-464)
- **Branch:** `task/060-lista-de-modelos-limitada`

## Resumo da solução
A lista de 35 iPhones nasceu em `_comum._modelo_da_loja`. "iPhone" casa com o começo do nome de todos os iPhones do estoque e vira `ModeloAmbiguo`. O erro leva até `_MAX_MODELOS_LISTADOS = 40` nomes em `modelos_no_estoque`. O `_passo_e_extras_do_erro` os transforma no passo `MODELO` com `opcoes`, e o `texto_do_objetivo` manda "Ofereça todas estas opções, sem deixar nenhuma de fora".

A correção tem três partes:
1. Um texto que é só a marca vira o pedido de orçamento: sem lista, a IA chama `recomendar_aparelho`.
2. A ambiguidade de verdade leva só os 3 modelos mais novos.
3. O caminho "modelo fora do estoque" deixa de listar o estoque. A oferta de equivalente já existe no `consultar_estoque`.

As três ferramentas que resolvem o modelo (`consultar_estoque`, `consultar_preco`, `registrar_interesse`) passam todas por `_modelo_da_loja`, então a mudança vale para as três.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `so_marca(texto)`; `mais_novos(modelos, precos, n=3)`; `MAX_MODELOS_OFERECIDOS = 3`; `ja_resolvido` do passo `ORCAMENTO` com `orcamento_max` na ficha | `backend/app/domain/estoque.py`, `backend/app/domain/proximo_passo.py` |
| application | `_modelo_da_loja`: o caso só da marca, os 3 mais novos e o "fora do estoque" sem lista; o fim de `_MAX_MODELOS_LISTADOS` | `backend/app/application/agente/ferramentas/_comum.py` |
| agente / prompt | item 3 do `sistema_base.md`: "só a marca (\"um iPhone\") não é modelo: chame `recomendar_aparelho`"; os snapshots do prompt regerados | `backend/app/application/agente/templates/sistema_base.md`, `backend/tests/**/snapshots/*` |
| eval | caso real anonimizado | `backend/evals/passo/casos/real_2026_12_18_lista_de_modelos_t3.json` |

## Contratos
```python
# domain/estoque.py
MAX_MODELOS_OFERECIDOS: Final = 3

def so_marca(texto: str) -> str | None:
    """A marca, quando o texto é só ela (com artigo ou palavra genérica: "iPhone", "um iphone",
    "Samsung", "galaxy", "celular Samsung"); None se o texto cita um modelo ("iPhone 15",
    "Galaxy S", "A15"). Usa `catalogo.inferir_marca` e ignora artigos e "celular", "aparelho",
    "modelo", "smartphone"."""

def mais_novos(
    modelos: Sequence[ModeloAparelho],
    precos: Mapping[ModeloAparelho, Dinheiro],
    n: int = MAX_MODELOS_OFERECIDOS,
) -> list[ModeloAparelho]:
    """Os `n` mais novos: maior `catalogo.ano_lancamento` primeiro (sem ano, no fim); no empate,
    maior preço no estoque (`precos`, o maior `preco_pix` disponível do modelo); depois o nome."""
```
- Erro do caso só da marca (`_modelo_da_loja`, com mais de um modelo da marca no estoque):
  - `ErroFerramenta(mensagem, passo=Candidato(Passo.ORCAMENTO, "so_marca"), marca=<marca>)`, sem `modelos_no_estoque`;
  - mensagem: o cliente disse só a marca, não um modelo; não liste o estoque; chame `recomendar_aparelho` (com o orçamento, se ele já disse). Ela decide se pergunta o valor, recomenda ou mostra as opções de entrada.
  - Com um modelo só da marca no estoque, ele é resolvido como hoje.
- Erro do modelo ambíguo: `modelos_no_estoque` = `mais_novos(...)` (no máximo 3); a mensagem cita só esses.
- Erro do modelo fora do estoque (`_modelo_da_loja`): sem a lista "Modelos no estoque agora". Ele manda chamar `consultar_estoque` com o modelo dito, que já diz que não tem e oferece até 3 equivalentes (`_nao_tem`).
- `ja_resolvido(Candidato(Passo.ORCAMENTO, ...), ficha)` fica verdadeiro com `ficha.orcamento_max` preenchido. Assim, quem já disse o valor não ouve a pergunta de novo, e o turno segue pela recomendação.

## Dados e migrations
Nenhuma.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Caso real: "iPhone" com os 35 iPhones no estoque → nada listado e objetivo = orçamento | `tests/unit/agente/ferramentas/test_lista_de_modelos.py::test_caso_real_2026_12_18_so_a_marca_pede_orcamento` (docstring com a data e o que aconteceu) | unit |
| `consultar_preco` e `registrar_interesse` com "iPhone" → objetivo = orçamento, sem lista | `test_lista_de_modelos.py::test_preco_e_interesse_so_com_a_marca` | unit |
| Nome que bate com 4 modelos → os 3 mais novos | `test_lista_de_modelos.py::test_ambiguo_com_quatro_leva_os_tres_mais_novos` e `tests/unit/domain/test_estoque_lista_de_modelos.py` (`mais_novos`, empate pelo preço, sem ano no fim) | unit |
| Nome que bate com 2 modelos → os 2 | `test_lista_de_modelos.py::test_ambiguo_com_dois_leva_os_dois` | unit |
| Toda lista de opções do objetivo tem no máximo 3 | `test_lista_de_modelos.py::test_opcoes_do_objetivo_no_maximo_tres` (modelo ambíguo, `ESCOLHER_OPCAO` do estoque e `HORARIO_RETIRADA`) | unit |
| `so_marca` | `tests/unit/domain/test_estoque_lista_de_modelos.py` ("iPhone", "um iphone", "Samsung", "celular samsung" → marca; "iPhone 15", "Galaxy S", "A15" → None) | unit |
| Orçamento já dito não é perguntado de novo | `tests/unit/domain/test_proximo_passo.py::test_orcamento_resolvido_com_orcamento_max` | unit |
| Caso real no eval de passo: sem lista, pergunta o orçamento | `evals/passo/casos/real_2026_12_18_lista_de_modelos_t3.json` (crítico) | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Lista de modelos limitada a 3 e só a marca vira orçamento | 1 | — | `backend/app/domain/estoque.py`, `backend/app/domain/proximo_passo.py`, `backend/app/application/agente/ferramentas/_comum.py`, `backend/app/application/agente/templates/sistema_base.md`, snapshots do prompt, os testes acima e os que esperam a lista antiga, o caso do eval | [EQ-464](https://otochpower.atlassian.net/browse/EQ-464) |

**Arquivos compartilhados e dono por onda:** nenhum.

## Riscos e decisões
- Um texto como "Galaxy" é só a marca, mas "Galaxy S" já é uma linha: `so_marca` só devolve a marca quando nada sobra além dela e das palavras genéricas. Uma linha de produto continua no caminho do ambíguo (3 mais novos).
- Testes de hoje que esperam `modelos_no_estoque` com mais de 3 nomes, ou a lista "Modelos no estoque agora" → o operário ajusta e lista no relatório.
- O prompt muda → o eval real roda no CD (até US$ 1,00, só aviso).
- Decisão: "mais novos" pelo ano de lançamento (`ano_lancamento`, que já compara linhas diferentes), e não pelo número do modelo. Motivo: o número não se compara entre linhas (A21 contra S24).

## Desvios aceitos na implementação
- `resolver_modelo` (domain) usa `so_marca`: o texto que é só a marca casa com todos os modelos dela no estoque. Com 1 modelo, ele é resolvido; com 2 ou mais, fica ambíguo e `_modelo_da_loja` pede o orçamento; com nenhum, cai em "fora do estoque". Sem isso, "um iPhone" e "celular Samsung" caíam em "fora do estoque".
- `so_marca` não ignora o artigo "a": "Galaxy A" é uma linha, não só a marca.
- `ja_resolvido` do ORCAMENTO vale também para o passo ORCAMENTO do `_nao_tem` (sem equivalente) quando a ficha já tem `orcamento_max`.
- `registrar_interesse` com um modelo fora do estoque segue pelo `_nao_tem_o_modelo` (até 3 equivalentes), sem passar pelo erro do `_modelo_da_loja`.
- O caso do eval de passo usa 6 iPhones no estoque, não 35 (o JSON fica curto; o teste de unidade usa os 35).
- Rodada 1 da revisão: a marca pedida se perdia até a recomendação (num estoque com várias marcas, "quero um iPhone" e depois "até 1000" recomendava um Moto G34). Agora o estado guarda `marca_pedida`: o gancho de entrada `turno/marca_pedida.py` grava a última marca dita (`marca_desejada`), e `recomendacao._marca_pedida` procura na fala do turno, depois no modelo da ficha e por fim em `estado.marca_pedida`. Por isso o `recomendar_aparelho` muda (só a leitura da marca); `domain/recomendacao.py` continua igual.

## Fora do escopo técnico
- `domain/recomendacao.py` não muda (o `recomendar_aparelho` só muda a leitura da marca; ver "Desvios aceitos").
- A lista de cores (`etapa: cores`) continua mostrando todas.
- `_nao_tem` e os equivalentes, já limitados a 3.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
| 2026-12-18 | Desvios aceitos na implementação (EQ-464) |
