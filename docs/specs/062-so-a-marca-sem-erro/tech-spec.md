# Tech-spec 062 — Só a marca sem "não consegui" e marca com condição

- **Status:** aprovado em 2026-12-18
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa simples (EQ-469, que leva também o escopo da EQ-470)
- **Branch:** `task/062-so-a-marca-sem-erro`

## Resumo da solução
- `_comum._modelo_da_loja` deixa de levantar `ErroFerramenta` em dois casos normais do negócio: só a marca e modelo ambíguo. Passa a levantar `PedidoSemModelo`, uma exceção nova que não é erro.
- `ferramentas/__init__._rodar` transforma essa exceção num resultado com `erro=False`:
  - sem `mensagem_ao_cliente` e sem a `INSTRUCAO_SEM_TERMO_TECNICO`;
  - com o passo explícito, em vez do texto "mais de um modelo" que hoje serve para achar o passo.
- No domínio, `so_marca`:
  - ignora as palavras de condição e o plural da marca;
  - não aceita as linhas Redmi e Poco.
- Uma função nova acha a condição citada. Essa condição vai para a ficha (`interesse.condicao`), e o `recomendar_aparelho` passa a usá-la quando a IA não manda a condição.
- O caso do eval passa a conferir o resultado, sem exigir uma ferramenta.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `so_marca`: ignora "novo(s)/nova(s)", "seminovo(s)/seminova(s)", "semi novo", "usado(s)/usada(s)", "lacrado(s)/lacrada(s)" e o plural "iphones", "samsungs", "xiaomis"; recusa "redmi" e "poco" (linhas, não só a marca). Função nova `condicao_citada(texto) -> Condicao \| None` (novo/lacrado → NOVO; seminovo/usado → SEMINOVO; as duas no texto → None) | `backend/app/domain/estoque.py` |
| application | `PedidoSemModelo(mensagem, passo, condicao=None, **extras)`, ao lado de `ErroFerramenta` e fora da hierarquia dela; `_modelo_da_loja` a levanta no caso só da marca (`Candidato(Passo.ORCAMENTO, "so_marca")`, `marca`, `condicao`) e no ambíguo (`Candidato(Passo.MODELO, "modelo_ambiguo", {"opcoes": ...})`, `modelos_no_estoque`); `_rodar` captura e devolve `{"status": "so_a_marca" \| "modelo_ambiguo", "instrucao": mensagem, **extras}`, sem erro; com `condicao`, grava `ficha.interesse.condicao` (se a ficha ainda não tem condição); `_passo_e_extras_do_erro` perde o caso "mais de um modelo" | `backend/app/application/agente/contexto.py`, `ferramentas/_comum.py`, `ferramentas/__init__.py` |
| agente | `_recomendar_aparelho`: `condicao = _condicao_opcional(entrada) or ficha.interesse.condicao` | `ferramentas/recomendacao.py` |
| eval | o caso `real_2026_12_18_lista_de_modelos_t3` perde a checagem `ferramenta_chamada(consultar_estoque)` e ganha "N[aã]o consegui" nas frases proibidas | `backend/evals/passo/casos/real_2026_12_18_lista_de_modelos_t3.json` |

## Contratos
```python
# application/agente/contexto.py
class PedidoSemModelo(Exception):
    """O cliente não disse um modelo só (só a marca ou um nome de vários): caminho normal do
    negócio, não é erro. Vira resultado com `erro=False`, sem frase ao cliente, com o passo."""

    def __init__(
        self, mensagem: str, passo: Candidato, condicao: Condicao | None = None, **extras: Any
    ) -> None: ...

# domain/estoque.py
def condicao_citada(texto: str) -> Condicao | None: ...
```
- Resultado da ferramenta (`erro=False`), em vez do erro de hoje:
  - só a marca: `{"status": "so_a_marca", "marca": "Apple", "condicao": "seminovo" | None, "instrucao": <_SO_A_MARCA>}`;
  - ambíguo: `{"status": "modelo_ambiguo", "modelos_no_estoque": [...até 3], "instrucao": "'<texto>' corresponde a mais de um modelo da loja: A, B, C."}`.
- O objetivo do turno continua vindo do passo (ORCAMENTO ou MODELO com `opcoes`), como na spec 060.
- `_SO_A_MARCA` cita a condição quando ela existe: "chame recomendar_aparelho com condicao=seminovo".
- "Fora do estoque" continua `ErroFerramenta` (o modelo não existe na loja).

## Dados e migrations
Nenhuma. `interesse.condicao` já existe na ficha.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "iPhone" com vários iPhones: ordem do orçamento, sem "Não consegui", sem erro (estoque, preço, interesse) | `tests/unit/agente/ferramentas/test_lista_de_modelos.py` (ajustar os testes da 060 para `erro=False`, sem `mensagem_ao_cliente`) | unit |
| Nome de 4 modelos: os 3 mais novos, sem "Não consegui", sem erro | `test_lista_de_modelos.py::test_ambiguo_com_quatro_leva_os_tres_mais_novos` (ajustado) | unit |
| "iPhone seminovo", "iPhone novo", "iphone usado" e "iphones" são só a marca; condição citada | `tests/unit/domain/test_estoque_lista_de_modelos.py` (`so_marca` e `condicao_citada`) | unit |
| "iPhone seminovo" e depois o orçamento → só seminovos | `tests/unit/agente/ferramentas/test_recomendacao.py::test_condicao_da_ficha_vale_sem_condicao_na_entrada` e `test_lista_de_modelos.py::test_so_a_marca_com_condicao_grava_na_ficha` | unit |
| "Redmi" e "Poco" não são só a marca; os 3 Redmi mais novos | `test_estoque_lista_de_modelos.py` (`so_marca("Redmi") is None`) e `test_lista_de_modelos.py::test_redmi_leva_os_tres_mais_novos` | unit |
| `resolver_modelo` com a marca: 1 resolve; 2 ou mais, ambíguo; nenhum, fora do estoque | `test_estoque_lista_de_modelos.py::test_resolver_modelo_so_a_marca_*` | unit |
| Eval aprova a recomendação direta com a pergunta do orçamento | caso `real_2026_12_18_lista_de_modelos_t3.json` sem `ferramenta_chamada`; `evals.passo --modo fake` verde | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Só a marca e modelo ambíguo sem erro; condição e linhas no só a marca | 1 | — | `backend/app/domain/estoque.py`, `backend/app/application/agente/contexto.py`, `ferramentas/_comum.py`, `ferramentas/__init__.py`, `ferramentas/recomendacao.py`, o caso do eval, os testes acima e os que esperam o erro antigo | [EQ-469](https://otochpower.atlassian.net/browse/EQ-469) |

**Arquivos compartilhados e dono por onda:** nenhum.

## Riscos e decisões
- **Decisão**: uma exceção nova, e não um `ErroFerramenta` sem a frase. Motivo: o dono pediu que esses casos não contem como erro, e o `erro=True` também marca o turno nos registros, na qualidade da IA e no eval.
- **Risco**: testes e checagens que procuram `erro=True` ou `mensagem_ao_cliente` nesses dois casos → o operário ajusta e lista no relatório.
- **Decisão**: a condição citada só preenche a ficha se ela ainda não tem condição. A condição que o cliente disse antes, para um modelo da ficha, não é sobrescrita.
- **Decisão**: "lacrado" = novo; "vitrine" não é condição (o estoque não tem essa condição).
- **Risco**: o nome do Redmi no catálogo pode não começar por "Redmi" ("Xiaomi Redmi Note 13") e "Redmi" cair em "fora do estoque". O operário confere o nome no catálogo e no teste.
- O prompt não muda, então o eval real só roda no CD porque as ferramentas do agente mudam (lista em `backend/scripts/mudancas.py`).

## Desvios aceitos na implementação
- `resolver_modelo` checa `so_marca` antes do ramo "iPhone conhecido". Sem isso, "iPhone seminovo" virava o iPhone SE, porque a chave "seminovo" começa por "se".
- `_chaves` (domain) acrescenta a chave do nome sem a marca que ele já traz. Assim "Redmi" casa também com "Xiaomi Redmi Note 13" (nome plausível vindo do ERP). Redmi com 5 modelos leva os 3 mais novos (Redmi Note N = 2011+N no catálogo).
- `PedidoSemModelo` leva a `condicao` como atributo; o conteúdo `so_a_marca` a mostra (`"condicao": "seminovo" | None`), montado num ponto só.
- `_com_nova_tentativa` deixa o `PedidoSemModelo` subir sem nova tentativa e sem virar "consulta falhou".
- A descrição da ferramenta `registrar_interesse` ainda diz "devolve erro com as opções": mudar mexeria no snapshot das definições e no prefixo do prompt. Fica como dívida.

## Fora do escopo técnico
- A EQ-471: `marca_pedida` mais recente que o modelo da ficha, marcadores de posse e a documentação do estado.
- O texto do caso "fora do estoque".

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
| 2026-12-18 | Desvios aceitos na implementação (EQ-469) |
