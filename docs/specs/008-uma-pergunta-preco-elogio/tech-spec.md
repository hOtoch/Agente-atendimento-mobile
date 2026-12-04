# Tech-spec 008 — Uma pergunta por mensagem, preço na hora e elogio no lugar certo

- **Status:** aprovado em 2026-12-04
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M20 — Uma pergunta, preço na hora e elogio no lugar` (2 tarefas paralelas, 1 onda)
- **Branch:** `milestone/m20-uma-pergunta-preco-elogio`

## Resumo da solução
Três garantias do código no caminho da resposta, sem mudar o prompt:
1. `texto_resposta.uma_pergunta`, que hoje só tira a pergunta das linhas seguintes, passa a trabalhar por frase: fica a primeira pergunta de verdade, e as frases com pergunta depois dela saem, na mesma linha ou não. Cumprimento ("tudo bem?") não conta.
2. A instrução depois de `confirmar_pedido` deixa de mandar "pergunte o dia e o horário". O código entrega a pergunta pronta (`pergunta_da_retirada`, no domínio): só o horário quando o dia está combinado e a loja abre, e dia e horário em uma frase no resto dos casos.
3. Um gancho de saída novo, `preco_pedido`, garante o valor na resposta quando o cliente pediu o preço e `consultar_preco` devolveu o valor no turno. O gancho `aprovacao` passa a pôr o elogio depois da abertura (cumprimento e apresentação) e reconhece o elogio que a IA já fez a um atributo do aparelho.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `pergunta_da_retirada` (texto da pergunta a partir da data prevista, da hora local, dos horários e do tratamento); `separar_abertura` (cumprimento e apresentação do começo); `aprova_a_escolha` reconhecendo elogio a atributo | `backend/app/domain/retirada.py`, `backend/app/domain/abertura.py` (novo), `backend/app/domain/elogio.py` |
| application / agente | `uma_pergunta` por frase; `proxima_pergunta` em `confirmar_pedido`, no erro de `fechar_acordo` e no `falta_horario` de `agendar_retirada`; gancho `preco_pedido` (novo, 1º "depois do texto"); `aprovacao` insere depois da abertura | `backend/app/application/agente/texto_resposta.py`, `.../ferramentas/fechamento.py`, `.../ferramentas/retirada.py`, `.../turno/preco_pedido.py` (novo), `.../turno/__init__.py`, `.../turno/aprovacao.py` |
| adapters / infra | nada | — |
| frontend | nada | — |
| prompt | nada (`sistema_base.md` e o prefixo cacheado não mudam) | — |

Ordem dos ganchos "depois do texto" (T2 atualiza a tabela de `turno/__init__.py`): **1 `preco_pedido`** · 2 `perguntas.depois` · 3 `aprovacao` · 4 `troca_presumida` · 5 `apresentacao` · 6 `validacao_saida`. O `preco_pedido` vem primeiro porque reescreve o texto: as respostas de FAQ do `perguntas.depois` e o elogio entram depois, sobre o texto já com o preço. `uma_pergunta` continua antes de todos (`processar_conversa.py`, na montagem de `final`), e `_marcar_perguntas` continua lendo o texto final.

## Contratos
As duas tarefas não compartilham interface: cada uma cria e consome os próprios contratos.

```python
# T1 — app/domain/retirada.py
def pergunta_da_retirada(
    data_prevista: date | None,
    agora: datetime,            # hora local da loja, sem fuso (como `_agora_local` das ferramentas)
    horarios: HorarioFuncionamento,
    tratamento: str | None = None,  # "o senhor" / "a senhora"; outro valor ou None = "você"
) -> str:
    """Só o horário, propondo o dia, quando há data prevista, ela não passou, a loja tem
    horário cadastrado, abre nesse dia e (se for hoje) ainda não fechou:
      "Que horas fica melhor para você retirar hoje na loja? Ela abre das 9h às 18h."
      ("hoje", "amanhã" ou "no dia 10/12"; "9h", "18h30")
    Senão: "Qual dia e horário fica bom para você retirar na loja?"
    Com tratamento: "para o senhor" / "para a senhora". Sempre exatamente uma pergunta."""

# T1 — app/application/agente/texto_resposta.py
def uma_pergunta(texto: str) -> str:
    """Fica a primeira frase com pergunta de verdade (`_PERGUNTA_DE_VERDADE`); as frases com
    pergunta depois dela saem, na mesma linha ou nas seguintes. Cumprimento curto antes dela
    ("tudo bem?", "tudo bom?", "tudo certo?", "como vai?", "beleza?") não conta e fica. Frases
    e linhas sem pergunta ficam onde estão. Texto com uma pergunta (ou nenhuma) sai igual."""

# T2 — app/domain/abertura.py
def separar_abertura(texto: str, nomes: Iterable[str] = ()) -> tuple[str, str]:
    """(abertura, resto). A abertura são as frases do começo que são cumprimento (até 8 palavras,
    sem "?", começando por oi/olá/bom dia/boa tarde/boa noite…; ou a pergunta curta de
    cumprimento, "Oi, tudo certo?", `e_pergunta_de_cumprimento`) ou apresentação ("sou",
    "aqui é", "me chamo", "meu nome", ou um dos `nomes`: loja, atendente). As frases são cortadas
    também no "?". Sem abertura: ("", texto)."""

def e_pergunta_de_cumprimento(frase: str) -> bool:
    """ "tudo bem/bom/certo?", "como vai?", "beleza?", até 6 palavras. Mora no domínio e também é
    usada por `uma_pergunta` (revisão 1 do PR #208)."""

# T2 — app/domain/elogio.py
def aprova_a_escolha(texto: str) -> bool:
    """Passa a aceitar também o elogio a um atributo do aparelho ("A cor é muito elegante",
    "a câmera é excelente", "ótima opção")."""

# T2 — app/application/agente/turno/preco_pedido.py (gancho de saída)
async def processar(ctx, estado, texto, resultados) -> SaidaProcessada: ...
```

Regras do `preco_pedido`:
- **Age** se algum texto do cliente no turno `pede_preco` e o último `consultar_preco` sem erro do turno tem `status` "preco" ou "faixa" e um `texto_pronto`.
- **Não age** se o texto já traz o valor (o primeiro "R$ …" do `texto_pronto`) ou se é uma mensagem pronta de ferramenta (a mesma regra de `aprovacao._e_mensagem_pronta`).
- **Novo texto:** a abertura (`separar_abertura` com o nome da loja e do atendente), mais as frases do resto que não são pergunta e não citam o modelo do aparelho (o `texto_pronto` já o descreve), mais o `texto_pronto`.
- Grava o evento `preco_acrescentado` com o sku.

Mudanças nas ferramentas (T1):
- `confirmar_pedido` (`_apos_confirmar(ctx, estado)`):
  - devolve `proxima_pergunta`: `pergunta_da_retirada(...)` quando a loja só faz retirada, ou `_PERGUNTA_RETIRADA_OU_MOTOBOY` quando entrega por motoboy (como hoje);
  - a `mensagem` passa a mandar enviar a `proxima_pergunta`, uma pergunta só (pode ajustar o tratamento, sem acrescentar outra pergunta), e some o "pergunte o dia e o horário".
- O erro "falta combinar a retirada" de `fechar_acordo` usa a mesma função.
- O `falta_horario` de `agendar_retirada` ganha `proxima_pergunta = pergunta_da_retirada(data escolhida, ...)`.
- `_PERGUNTA_RETIRADA` sai (vira o caso genérico da função).
- Os horários vêm de onde `agendar_retirada` já os lê.

## Dados e migrations
Nenhuma. Nenhum campo novo no estado.

## Critério de aceite → teste
Os testes usam as respostas reais da LLM dos evals de 2026-12-04 (`backend/evals/relatorios/2026-12-04-*`; clientes simulados) como entrada, sem chamar a LLM, e citam o caso na docstring (CLAUDE.md §1.8).

| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "…prefere retirar na loja hoje? Que horário fica melhor?" sai com a primeira pergunta | `tests/unit/application/agente/test_texto_resposta.py::test_uma_pergunta_na_mesma_linha_fica_a_primeira`, `::test_uma_pergunta_na_mesma_linha_com_o_texto_de_quer_24x` | unit |
| "…Qual a saúde da bateria? Você consegue mandar um print?" sai com "Qual a saúde da bateria?" | `test_texto_resposta.py::test_uma_pergunta_bateria_e_print` | unit |
| "Oi, tudo bem? Qual modelo você procura?" não muda | `test_texto_resposta.py::test_cumprimento_antes_da_pergunta_nao_conta` | unit |
| Lista de opções com uma pergunta no fim não muda; os testes antigos de `uma_pergunta` seguem verdes | `test_texto_resposta.py` (os atuais) | unit |
| Compra hoje (sexta), loja das 9h às 18h → só o horário, com o horário da loja; "o senhor" | `tests/unit/domain/test_retirada.py::test_pergunta_da_retirada_hoje_so_o_horario`, `::test_pergunta_da_retirada_com_tratamento` | unit |
| Sem data, dia fechado, hoje depois do fechamento, data passada, sem horário cadastrado → dia e horário | `test_retirada.py::test_pergunta_da_retirada_generica` (parametrizado), `::test_pergunta_da_retirada_generica_com_tratamento`; `tests/unit/agente/ferramentas/test_retirada.py::test_confirmar_pedido_com_data_passada_pergunta_dia_e_horario`, `::test_confirmar_pedido_com_a_loja_ja_fechada_pergunta_dia_e_horario` | unit |
| Amanhã / daqui a 20 dias → "amanhã" / "no dia 10/12" | `test_retirada.py::test_pergunta_da_retirada_quando` | unit |
| `confirmar_pedido` devolve a pergunta pronta e a mensagem não manda mais "o dia e o horário"; com motoboy, a pergunta da forma de entrega | `tests/unit/application/agente/test_processar_confirmacao.py::test_apos_confirmar_devolve_a_pergunta_da_retirada`, `::test_apos_confirmar_com_motoboy` | unit |
| `fechar_acordo` sem retirada e `agendar_retirada` sem horário devolvem a mesma pergunta pronta | `tests/unit/application/agente/test_fechar_acordo.py::test_sem_retirada_devolve_a_pergunta_pronta`; `tests/unit/agente/ferramentas/test_retirada.py::test_falta_horario_devolve_a_pergunta_pronta` | unit |
| Formal: pediu o valor à vista na 1ª mensagem, `consultar_preco` devolveu R$ 6.499,00, a IA perguntou da troca → a resposta sai com o valor e a pergunta da data, sem a da troca | `tests/unit/agente/turno/test_preco_pedido.py::test_formal_pediu_o_valor_e_a_ia_perguntou_da_troca` (texto real); `tests/unit/application/agente/test_processar_preco_pedido.py::test_turno_formal_sai_com_o_valor`, `::test_turno_formal_sem_apresentacao_da_ia_o_codigo_poe_depois_do_cumprimento` (turno inteiro com `FakeLLM`: ferramentas reais, ganchos na ordem) | unit |
| Preço não liberado, cliente sem pedido de preço, valor já no texto, mensagem pronta → não mexe | `test_preco_pedido.py::test_nao_mexe` (parametrizado), `::test_mensagem_pronta_de_ferramenta_nao_mexe` | unit |
| Abertura "Boa tarde. Sou Lucas, especialista…" sem elogio → elogio depois da apresentação | `tests/unit/domain/test_abertura.py::test_cumprimento_e_apresentacao`; `tests/unit/agente/turno/test_aprovacao.py::test_elogio_entra_depois_da_abertura` | unit |
| "A cor é muito elegante." já elogia → sem outro elogio | `tests/unit/domain/test_elogio.py::test_elogio_a_atributo_aprova_a_escolha`; `test_aprovacao.py::test_ia_ja_elogiou_o_atributo` | unit |
| Ordem dos ganchos com `preco_pedido` em 1º | `tests/unit/agente/turno/test_ganchos.py::test_ordem_fixa_dos_ganchos` | unit |
| Eval e roteiro da Power em modo fake continuam passando | `python -m evals.rodar --modo fake` e `python -m evals.roteiro --modo fake` no CI | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Uma pergunta por mensagem (por frase) e a pergunta pronta da retirada | 1 | — | `backend/app/application/agente/texto_resposta.py`, `backend/tests/unit/agente/test_texto_resposta.py`, `backend/app/domain/retirada.py`, `backend/tests/unit/domain/test_retirada.py`, `backend/app/application/agente/ferramentas/fechamento.py`, `backend/app/application/agente/ferramentas/retirada.py`, `backend/tests/unit/agente/ferramentas/test_retirada.py`, `backend/tests/unit/application/agente/test_processar_confirmacao.py`, `backend/tests/unit/application/agente/test_fechar_acordo.py`, `backend/tests/unit/application/agente/test_processar_conversa.py`, `backend/evals/roteiros.py` e `backend/evals/roteiro_power/` (só se um roteiro fake tiver duas perguntas na mesma frase) | #206 |
| T2 | Preço na hora (gancho `preco_pedido`) e elogio depois da abertura | 1 | — | `backend/app/domain/abertura.py` (novo), `backend/tests/unit/domain/test_abertura.py` (novo), `backend/app/domain/elogio.py`, `backend/tests/unit/domain/test_elogio.py`, `backend/app/application/agente/turno/preco_pedido.py` (novo), `backend/app/application/agente/turno/__init__.py`, `backend/app/application/agente/turno/aprovacao.py`, `backend/tests/unit/agente/turno/test_preco_pedido.py` (novo), `backend/tests/unit/agente/turno/test_aprovacao.py`, `backend/tests/unit/agente/turno/test_ganchos.py`, `backend/tests/unit/application/agente/test_processar_preco_pedido.py` (novo) | #207 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova) · migrations: ninguém · `openapi.json` + cliente TS: ninguém.

Notas da quebra:
- As duas tarefas mexem no agente, mas em arquivos diferentes. Se um roteiro fake (`evals/`) precisar de ajuste, ele é da T1. Se a T2 precisar, ela avisa o orquestrador em vez de editar.
- Cada tarefa roda `evals.rodar --modo fake` e `evals.roteiro --modo fake` antes do commit. Na integração, os dois rodam de novo com as duas tarefas juntas.

## Riscos e decisões
- **Cortar a segunda pergunta pode tirar a mais importante.** Fica a primeira: as perguntas prontas do sistema vêm primeiro, e a da IA costuma ser a do passo atual. Uma rodada real depois do merge (opcional, com OK) mostra se algum caso piorou.
- **O `preco_pedido` tira frases da IA que citam o modelo**, para não repetir a descrição que o `texto_pronto` já faz. Pode sair um "está entre as últimas unidades". As respostas de FAQ (pagamento, horário etc.) voltam pelo `perguntas.depois`, que roda depois. Frase da IA que responde outra coisa sem citar o modelo fica.
- **O `preco_pedido` só garante o preço calculado no turno.** Se a IA nem chama `consultar_preco`, vale a regra atual: o 2º pedido libera, e o prompt manda consultar. Está no PRD como fora do escopo.
- **`separar_abertura` reaproveita as regras do gancho `apresentacao`** (`_SAUDACAO`, `_APRESENTACAO`, até 8 palavras), agora no domínio. O `apresentacao` não é refatorado nesta milestone, para não mexer na ordem que ele já garante. As duas cópias ficam registradas como dívida no doc.
- Decisão: a pergunta da retirada é **sugerida** pela ferramenta (`proxima_pergunta`), não enviada à força. Com o `uma_pergunta` por frase, a mensagem tem no máximo uma pergunta mesmo se a IA reescrever. Motivo: a IA precisa adaptar o tratamento e emendar a confirmação do pedido.
- Decisão: sem mudança no prompt. O prefixo cacheado e o bloco da loja ficam iguais (o snapshot de `test_prompt.py` não muda).

## Decisões tomadas na implementação

### #206 (uma pergunta e retirada)
- **Lugar dos testes de `uma_pergunta`:** `tests/unit/application/agente/test_texto_resposta.py`, onde já estavam os antigos. O `tests/unit/agente/test_texto_resposta.py` só testa `sem_emoji`.
- **Cumprimento:** um cumprimento curto (até 6 palavras) **antes** da primeira pergunta não conta. **Depois** dela, "Tudo bem?" conta como segunda pergunta e sai. O "?" de URL não é pergunta (`_PERGUNTA_DE_VERDADE`).
- **Tratamento:** `pergunta_da_retirada` normaliza o tratamento no domínio. "o senhor", "senhor", "sr", "sr." e as formas femininas viram "o senhor"/"a senhora"; o resto vira "você". A lista duplica `acordo._a_quem`, que é privado; a dívida é mover esse helper para o domínio.
- **Helper:** `ferramentas/retirada.py::pergunta_da_retirada_na_loja(ctx, estado, perfil, data)` monta o relógio local, os horários do perfil e o tratamento. `fechamento.py` o importa.
- **Motoboy:** a `proxima_pergunta` é "Você prefere retirar na loja ou receber por motoboy?", e a mensagem manda combinar dia e período numa pergunta seguinte.
- **Ficha sem data:** `confirmar_pedido` e `fechar_acordo` recusam antes, por pendência. Por isso o caso "sem data" só é testado no domínio; nas ferramentas, os testes são de data passada e de loja já fechada.
- Os roteiros fake não precisaram de ajuste.

### #207 (preço na hora e elogio)
- **Frases da IA com outro valor:** o `preco_pedido` descarta também as frases da IA que têm "R$", para que um valor escrito pelo modelo nunca fique ao lado do valor da ferramenta.
- **O que conta como citar o modelo:** o modelo vem de `entrada.modelo` do `consultar_preco`, com e sem a marca, e a palavra "iphone" também conta. Na prática, quando o gancho age, sai toda frase da IA que cite iPhone fora da abertura. É um risco aceito: o gancho só age no caminho em que a IA esqueceu o valor. Uma resposta sobre outro aparelho na mesma mensagem ("também temos o iPhone 14") se perde nesse caso.
- **Limites de `separar_abertura`:** uma frase só vira apresentação se tiver até 15 palavras e nenhum "R$". Isso evita tomar por apresentação uma frase de conteúdo que cite a loja. `_SAUDACAO` e `_APRESENTACAO` ficaram copiados do gancho `apresentacao` (sem "equipe d…" e "assistente virtual"); a dívida está registrada na docstring.
- **Reconhecimento do elogio:** `aprova_a_escolha` reconhece atributo + adjetivo (cor, câmera, bateria, tela…) e "ótima/excelente opção/unidade", mas não "boa opção de parcelamento".
- **Evento `preco_acrescentado`:** leva `{"sku": ...}`, com `None` na faixa.
- **Teste ponta a ponta:** `test_processar_preco_pedido.py` usa o iPhone 13 128GB seminovo do estoque de teste (`apoio_ferramentas`), e não o 15 Pro Max do caso real. O valor é lido da ferramenta. Os testes do gancho usam o texto real.
- **Fora da posse:** `test_apresentacao.py` e `test_troca_presumida.py` comparam a lista dos ganchos de saída; só ganharam `"preco_pedido"` no começo dela.

## Fora do escopo técnico
- A mensagem final do fechamento (`acordo.mensagem_fechamento`): decisão do dono.
- O texto das saídas que não passam por `uma_pergunta` (vigia, follow-up, resposta direta): continuam como estão.
- Refatorar o `apresentacao` para usar `separar_abertura`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-04 | Rascunho inicial |
| 2026-12-04 | Revisão 1 do PR #208: a abertura aceita a pergunta curta de cumprimento ("Oi, tudo certo? Sou Lucas…"); `e_pergunta_de_cumprimento` sai de `texto_resposta.py` e vai para `domain/abertura.py` |
