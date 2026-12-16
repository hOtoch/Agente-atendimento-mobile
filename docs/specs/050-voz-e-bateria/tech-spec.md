# Tech-spec 050 — Voz da loja nas perguntas prontas, seminovo só quando escolhido e bateria por cor

- **Status:** aprovado em 2026-12-16
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-354](https://otochpower.atlassian.net/browse/EQ-354))
- **Branch:** `task/050-voz-e-bateria`

## Resumo da solução
- **Perguntas da qualificação.** Saem de uma função pura do domínio (`texto_da_pergunta`), que escolhe a versão pela fonte e pelo tom do estilo do turno e põe o emoji pela política do turno. O estado do atendimento passa a guardar a fonte e a política de emoji do turno, além do tom que já guarda.
- **Ritmo consultivo.** Ganha a pergunta do uso como etapa zero, decidida no domínio e feita uma vez só.
- **Condição.** O `consultar_estoque` com `ver_bateria` só grava a condição se a fala do cliente for uma escolha. Quem decide é uma função do domínio, não o argumento da LLM.
- **Bateria.** Com a bateria pedida, a resposta passa a trazer a bateria **por cor**, já no `texto_pronto`.
- **Regressão.** A conversa de 2026-12-16 vira teste de regressão e caso do eval de passo.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Pergunta` (enum: `USO`, `CAPACIDADE`, `CONDICAO`, `COR`, `DATA`, `TROCA`, `PAGAMENTO`) e `texto_da_pergunta(...)` com a tabela de textos; `escolheu_condicao(fala, condicao) -> bool` (pergunta ≠ escolha); `baterias_por_cor(itens) -> tuple[BateriaDaCor, ...]`; `FaltaDado("uso")` em `decidir_preco` quando `perguntar_uso=True`; `deve_perguntar_uso(ritmo, ficha, ja_perguntado) -> bool` | `backend/app/domain/perguntas.py` (novo), `backend/app/domain/repeticao.py`, `backend/app/domain/estoque.py`, `backend/app/domain/preco_aparelho.py` |
| application (agente) | `EstadoAtendimento` com `fonte_estilo`, `emoji_resposta` e `uso_perguntado` (JSON do estado, sem migration; estado antigo = `None`/`False`); o gancho do registro grava `fonte_estilo` e `emoji_resposta` junto do `tom_resposta`; `estilo_da_resposta(estado)` devolve o trio para as ferramentas | `backend/app/application/agente/estado.py`, `backend/app/application/agente/turno/registro.py` |
| ferramentas | `preco.py` usa `texto_da_pergunta` em `_bloqueado`, `_com_motivo`, `_pergunta_final`, `_pergunta_da_cor` e `_pergunta_da_troca`, e faz a pergunta do uso; `estoque.py` usa `texto_da_pergunta` nas etapas (capacidades, condições, cores), não grava a condição de uma pergunta e traz a bateria por cor | `backend/app/application/agente/ferramentas/{preco,estoque}.py` |
| prompt | `sistema_base.md:31,38-39`: pergunta sobre a condição não é escolha; para a bateria, `ver_bateria` sem `condicao`. Descrição do `consultar_estoque` e do esquema `ver_bateria`: a mesma regra. `_RITMO[CONSULTIVO]`: a pergunta do uso é do código | `backend/app/application/agente/templates/sistema_base.md`, `backend/app/application/agente/prompt.py` |
| eval | caso `real_2026_12_16_t2` (a pergunta da bateria na etapa da condição, 4 cores, 1 sem dado) | `backend/evals/passo/casos/real_2026_12_16_t2.json` |

## Contratos
```python
# domain/perguntas.py
class Pergunta(StrEnum):
    USO = "uso"; CAPACIDADE = "capacidade"; CONDICAO = "condicao"; COR = "cor"
    DATA = "data"; TROCA = "troca"; PAGAMENTO = "pagamento"

def texto_da_pergunta(
    pergunta: Pergunta,
    *,
    fonte: FonteEstilo | None,      # LOJA, CLIENTE ou None (sem estilo no turno)
    tom: Registro | None,           # o tom efetivo do turno (estado.tom_resposta)
    emoji: PoliticaEmoji | None,    # a política do turno
    motivo: bool = False,           # com "pra te passar o valor certinho" (bloqueio do preço)
    cores: tuple[str, ...] = (),    # só na COR
) -> str: ...
```

Regras da função:
- **`fonte` diferente de `LOJA`** (sem perfil, ou rapport seguindo o cliente): o texto é o de **hoje**, com "Pra" para o cliente informal ou de gíria e "Para" para os outros (o `_leve` atual). Assim nada muda para quem não tem perfil.
- **`fonte` igual a `LOJA`**: a coluna da tabela vem do tom da loja (`FORMAL` → formal; `NEUTRO` → neutro; `INFORMAL` → descontraído).
- **Emoji:**
  - `LIVRE`: o emoji da pergunta no fim, depois do "?";
  - `UM`, `NUNCA` ou `None`: sem emoji (no `UM` a IA cuida do resto da mensagem).
- **`COR`**: a lista entra como hoje (`_pergunta_da_cor`: a cor comum em minúscula, o nome próprio igual).

Tabela (versões com motivo; sem motivo, cai o trecho até a vírgula):

| Pergunta | Formal | Neutro | Descontraído | Emoji |
|---|---|---|---|---|
| USO | Para lhe indicar a melhor opção, como pretende usar o aparelho: fotos, jogos, trabalho? | Para te indicar a melhor opção, como você vai usar o aparelho: fotos, jogos, trabalho? | Pra eu te indicar o ideal: vai usar mais pra quê, fotos, jogos, trabalho? | 🤔 |
| CAPACIDADE | Para lhe passar o valor correto, qual capacidade de armazenamento prefere? | Para te passar o valor certinho, qual capacidade de armazenamento você prefere? | Pra eu te passar o valor certinho, me fala: qual capacidade você quer? | 📱 |
| CONDICAO | Para lhe passar o valor correto, prefere o aparelho novo ou o seminovo? | Para te passar o valor certinho, você prefere o novo ou o seminovo? | Pra eu te passar o valor certinho, me fala: vai de novo ou seminovo? | ✨ |
| DATA | Para lhe passar o valor correto, quando pretende fazer a compra? | Para te passar o valor certinho, quando você pensa em comprar? | Pra eu te passar o valor certinho, me fala: quando você tá pensando em comprar? | 📅 |
| COR | Qual cor prefere: {lista}? | Qual cor você prefere: {lista}? | E a cor, qual curtiu mais: {lista}? | 🎨 |
| TROCA | Possui algum aparelho para oferecer na troca? | Você tem algum aparelho para dar na troca? | Tem algum aparelho pra dar na troca? | 🔄 |
| PAGAMENTO | Prefere pagar à vista ou deseja que eu faça uma simulação? | Você prefere pagar à vista ou quer que eu faça uma simulação? | Vai pagar à vista ou quer que eu simule as parcelas? | 💳 |

```python
# domain/repeticao.py (ou módulo da fala, onde já mora _CONDICAO)
def escolheu_condicao(fala: str, condicao: Condicao) -> bool:
    """True se a fala escolhe a condição ("quero o seminovo", "pode ser seminovo",
    "vou de novo", "seminovo"); False se só pergunta ("o seminovo tem quanto de bateria?",
    "o novo tem garantia?"): termina em '?' ou tem palavra interrogativa (quanto, qual, tem, como)
    sem verbo de escolha (quero, prefiro, pode ser, vou de, fico com, manda, fecha)."""

# domain/estoque.py
@dataclass(frozen=True, slots=True)
class BateriaDaCor:
    cor: str
    baterias: tuple[int, ...]   # vazia = sem o dado no cadastro (confirmada na loja)

def baterias_por_cor(itens: Iterable[ItemEstoque]) -> tuple[BateriaDaCor, ...]:
    """Só seminovos com unidade; ordem das cores igual à da lista de cores; percentuais
    distintos em ordem decrescente."""

# domain/preco_aparelho.py
def decidir_preco(..., perguntar_uso: bool = False) -> ...  # True -> FaltaDado("uso") antes de tudo

def deve_perguntar_uso(ritmo: Ritmo | None, uso_na_ficha: str | None, ja_perguntado: bool) -> bool:
    """Ritmo consultivo, uso não dito e ainda não perguntado."""
```
- **Estado** (`EstadoAtendimento`, JSON): `fonte_estilo: str | None`, `emoji_resposta: str | None` e `uso_perguntado: bool = False`. O estado antigo é lido com os padrões.
- **Saída do `consultar_estoque` com a bateria pedida**:
  - `baterias_por_cor: [{"cor": "White Titanium", "baterias": [90]}, ...]` substitui `baterias_seminovos`;
  - o `texto_pronto` das etapas `condicoes` e `cores` ganha as linhas "• White Titanium: bateria 90%" e "• Desert Titanium: bateria confirmada na loja", e depois a pergunta da etapa;
  - o `_INSTRUCAO_SEM_BATERIA` só sai quando **nenhuma** cor tem o dado, no plural.
- **Gravação da condição no `consultar_estoque`**:
  - sem `ver_bateria`: grava a condição como hoje;
  - com `ver_bateria`: só grava se `escolheu_condicao(ultima_fala_do_cliente, condicao)`.

  A condição passada continua filtrando a consulta.
- **Pergunta do uso**:
  - Quando `deve_perguntar_uso` dá verdadeiro, o `consultar_preco` devolve `FaltaDado("uso")` com a `proxima_pergunta = texto_da_pergunta(USO, motivo=True, ...)`. O `consultar_estoque` devolve a etapa `uso` na **primeira consulta**, mesmo com capacidade, condição ou cor já ditas (elas ficam gravadas na ficha, o `sku_estoque_confirmado` é limpo e a qualificação segue de onde estava na consulta seguinte; revisão 1). **Exceção (revisão 2):** se a consulta traz algo a dizer ao cliente (aviso de condição, capacidade ou cor que não existem, bateria pedida por `ver_bateria`/`bateria_minima`/"tanto faz" na bateria, ou `aviso_bateria`), a resposta sai e a pergunta do uso fica para a consulta seguinte.
  - As duas marcam `uso_perguntado=True`. A resposta do cliente entra na ficha pelo argumento `uso`, que já existe.
  - Se o cliente pula a pergunta, ela não se repete.

## Dados e migrations
Nenhuma migration. Os campos novos vivem no JSON do estado do atendimento. O `ficha.uso` já existe.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Descontraído com "bastante emoji": pergunta descontraída e com emoji | `tests/unit/domain/test_perguntas.py::test_descontraido_livre_tem_emoji`; `tests/unit/application/agente/test_preco_perguntas_por_tom.py::test_bloqueio_da_capacidade_no_tom_da_loja` | unit |
| Formal com "nenhum emoji": formal e sem emoji | `test_perguntas.py::test_formal_nunca_sem_emoji` (as 7 perguntas) | unit |
| Sem perfil: texto de hoje | `test_perguntas.py::test_sem_fonte_loja_texto_de_hoje` (os textos atuais, literais); testes existentes de `preco`/`estoque` continuam verdes | unit |
| Consultivo: pergunta do uso primeiro; resposta na ficha | `tests/unit/domain/test_preco_aparelho.py::test_consultivo_pede_o_uso_antes`; `test_preco_perguntas_por_tom.py::test_consultivo_pergunta_o_uso_uma_vez`; `tests/unit/application/agente/test_estoque_etapas.py::test_etapa_uso_no_consultivo` | unit |
| Consultivo: pulou o uso, segue | `test_preco_aparelho.py::test_uso_ja_perguntado_segue_para_a_capacidade` | unit |
| Pergunta "o seminovo tem quanto de % de bateria?" não grava a condição (regressão 2026-12-16) | `tests/unit/domain/test_repeticao.py::test_escolheu_condicao` (tabela de falas); `tests/unit/application/agente/test_conversa_2026_12_16.py::test_pergunta_da_bateria_nao_escolhe_o_seminovo` | unit |
| 4 cores (3 com bateria, 1 sem): lista por cor e repete a pergunta | `tests/unit/domain/test_estoque.py::test_baterias_por_cor`; `test_conversa_2026_12_16.py::test_bateria_por_cor_na_etapa_da_condicao`; `test_estoque_bateria.py::test_ver_bateria` ajustado ao formato novo | unit |
| Nenhuma mensagem nega uma bateria que existe | `test_conversa_2026_12_16.py::test_sem_aviso_de_bateria_quando_a_cor_tem_o_dado` | unit |
| Caso novo no eval de passo | `backend/evals/passo/casos/real_2026_12_16_t2.json` + `python -m evals.passo --modo fake --casos real_2026_12_16_t2` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Perguntas da qualificação por tom e o estilo do turno no estado (contrato) | 1 | — | `backend/app/domain/perguntas.py` (novo), `backend/app/application/agente/estado.py`, `backend/app/application/agente/turno/registro.py`, `tests/unit/domain/test_perguntas.py` (novo), testes do registro/estado | EQ-355 |
| T2 | Pergunta não é escolha e bateria por cor (regressão 2026-12-16) | 1 | — | `backend/app/domain/repeticao.py`, `backend/app/domain/estoque.py`, `backend/app/application/agente/ferramentas/estoque.py` (só condição e bateria), `backend/app/application/agente/templates/sistema_base.md`, `backend/evals/passo/casos/real_2026_12_16_t2.json`, `tests/unit/domain/{test_repeticao,test_estoque}.py`, `tests/unit/application/agente/{test_estoque_bateria,test_conversa_2026_12_16}.py` | EQ-356 |
| T3 | Perguntas por tom nas ferramentas e pergunta do uso no consultivo | 2 | T1, T2 | `backend/app/application/agente/ferramentas/{preco,estoque}.py` (textos das perguntas e etapa uso), `backend/app/domain/preco_aparelho.py`, `backend/app/application/agente/prompt.py` (`_RITMO`), `tests/unit/application/agente/{test_preco_perguntas_por_tom,test_estoque_etapas}.py`, `tests/unit/domain/test_preco_aparelho.py` | EQ-357 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém (a API não muda).

## Riscos e decisões
- **`estoque.py` é tocado por T2 e T3.** Por isso T3 fica na onda 2, sobre o código de T2.
- **`escolheu_condicao` é heurística de fala.** Ela erra em falas ambíguas ("seminovo tem?" no sentido de "quero seminovo, tem?"). Na dúvida, devolve `False`: a IA repete a pergunta da condição, e isso custa uma mensagem. O contrário custaria assumir uma escolha que o cliente não fez. A tabela de falas no teste fixa os casos conhecidos.
- **Textos novos mudam as respostas das lojas com perfil.** Lojas sem perfil, ou com o rapport seguindo o cliente, ficam com o texto de hoje, de propósito, para não mexer nos casos do eval (que rodam sem perfil).
- **A conversa da IA muda** (`application/agente/`, `domain/`). O CD vai rodar o eval de passo real (até US$ 1,00; autorizado no §1.6).
- **Emoji fixo por pergunta** — motivo: mais simples e previsível que uma lista. O dono pode trocar os emojis na revisão.

## Fora do escopo técnico
- Frases de exemplo, cumprimentos e despedidas no prompt (seguem "inspire-se, não copie").
- Mensagens prontas fora da qualificação (ficha, fechamento, avisos, follow-up).
- Mostrar a versão do perfil na tela de conversas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-16 | Rascunho inicial |
| 2026-12-16 | Ajustes da execução: o ritmo chega às ferramentas por `ContextoFerramentas.ritmo` (preenchido no `ProcessarConversa` a partir da voz do turno, EQ-357); `baterias_por_cor` fica em `domain/estoque.py` com imports locais de `catalogo`/`cores` para não fechar ciclo, e seminovo sem cor cai no formato anônimo antigo (EQ-356); `escolheu_condicao` também trata negação e fala sem a condição; sem perfil a etapa de capacidades segue só com a instrução à LLM (sem texto pronto) |
| 2026-12-16 | Implementada (EQ-355 a EQ-357); PR aberto |
| 2026-12-16 | Revisões 1 e 2: pergunta do uso na primeira consulta mesmo com a capacidade dita, exceto quando a consulta traz aviso ou a bateria pedida (fica para a seguinte); pergunta sobre a condição não conta como ignorada no gancho de repetição; nenhuma cor com a bateria vira uma frase só |
