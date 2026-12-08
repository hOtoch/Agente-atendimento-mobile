# Tech-spec 016 — Toda resposta puxa o próximo passo (e a dica da bateria depois da pergunta)

- **Status:** aprovado em 2026-12-08
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M28 — Toda resposta puxa o próximo passo` (1 onda, 2 issues em paralelo)
- **Branch:** `milestone/m28-pergunta-sempre`

## Resumo da solução
1. **Ordem livre:** sai `pergunta_no_fim` de `validar_saida` (`texto_resposta.py`). A pergunta fica onde a IA a colocou. A instrução da pendência `USADO_BATERIA` (`prompt.py`) e o passo da troca no `sistema_base.md` mandam perguntar a saúde da bateria e dizer onde conferir **depois** da pergunta.
2. **Pergunta garantida pelo código:** um gancho de saída novo, `turno/pergunta_final.py`, roda depois do `retorno` e antes da `validacao_saida`. Se o texto não tem nenhuma pergunta de verdade, ainda há pendência e nenhuma exceção vale, ele acrescenta no fim a pergunta pronta da próxima pendência. As frases ficam no domínio (`domain/pergunta_pendente.py`).
3. **Preço no meio da avaliação:** `_pergunta_final` de `consultar_preco` (`ferramentas/preco.py`) usa a pergunta pronta da próxima pendência do usado quando a avaliação está pela metade. Sem pendência do usado, nada muda: data da compra ou "à vista ou simulação".
4. **Prompt:** a regra "toda mensagem termina com UMA pergunta" diz que a pergunta é sobre o próximo item que falta para fechar o acordo e lista as exceções (vendedor assumiu, acordo fechado, despedida, ficha completa).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `pergunta_da_pendencia`, `proxima_pergunta` e `e_despedida`, puros e sem IO | `backend/app/domain/pergunta_pendente.py` (novo) |
| application | gancho `pergunta_final.processar` e ordem dos ganchos | `backend/app/application/agente/turno/pergunta_final.py` (novo), `turno/__init__.py` |
| agente / prompt | sai `pergunta_no_fim`; instrução da bateria; regra da pergunta final; `_pergunta_final` do preço | `texto_resposta.py`, `prompt.py`, `templates/sistema_base.md`, `ferramentas/preco.py` |
| adapters / infra / frontend | — | — |

## Contratos
```python
# backend/app/domain/pergunta_pendente.py
from app.domain.ficha import Ficha, Pendencia

NUNCA_PERGUNTADAS: frozenset[Pendencia]  # {Pendencia.PAGAMENTO_BANDEIRA}

def pergunta_da_pendencia(p: Pendencia, *, formas_aceitas: Sequence[str] = ()) -> str | None:
    """Frase pronta, em português e no tom neutro, que pergunta a pendência; None se ela nunca é
    perguntada. USADO_BATERIA: "Qual é a saúde da bateria? Você confere em Ajustes > Bateria >
    Saúde da Bateria." (pergunta antes da dica). PAGAMENTO_TIPO lista só `formas_aceitas`
    (rótulos já prontos, ex. ("Pix", "cartão de crédito"))."""

def proxima_pergunta(
    ficha: Ficha, *, pular: Collection[Pendencia] = (), formas_aceitas: Sequence[str] = ()
) -> str | None:
    """A frase da primeira pendência de `pendencias(ficha)` que não está em `pular` nem em
    NUNCA_PERGUNTADAS; None sem pendência a perguntar."""

def proxima_pendencia(ficha: Ficha, *, pular: Collection[Pendencia] = ()) -> Pendencia | None:
    """A pendência que `proxima_pergunta` pergunta (o gancho grava o nome no evento)."""

def e_despedida(falas: Sequence[str]) -> bool:
    """A última fala do cliente é despedida ou agradecimento de saída ("obrigado", "valeu",
    "até mais", "tchau", "boa noite" depois do atendimento), sem pergunta nem pedido junto."""
```
Gancho (`ProcessadorSaida`, a mesma assinatura dos outros):
```python
# backend/app/application/agente/turno/pergunta_final.py
async def processar(ctx, estado, texto, resultados) -> SaidaProcessada
```
- Não acrescenta nada se: o texto está vazio, já tem pergunta de verdade (o mesmo `_PERGUNTA_DE_VERDADE` de `texto_resposta`, exposto como `tem_pergunta(texto)`), `estado.handoff_solicitado`, `estado.acordo is not None`, a rodada chamou `chamar_vendedor` ou `fechar_acordo`, `e_despedida(ctx.textos)` ou `proxima_pergunta` deu None.
- `pular` = pendências cujo assunto (`domain/repeticao.AssuntoPergunta`) o cliente ignorou neste turno (`repeticao.ignoradas`). O mapa pendência → assunto fica no gancho: CAPACIDADE, COR (estoque confirmado), TROCA (tem troca), ESTADO_USADO (tela, traseira, carcaça, bateria), DATA, PAGAMENTO, PARCELAS.
- Acrescenta com `" "` (texto de uma linha) ou `"\n\n"` (texto com quebra) e grava o evento `pergunta_acrescentada` com a pendência.
- Roda antes da `validacao_saida` para que "Qual capacidade você prefere?" ganhe as opções pela correção `escolha_sem_opcoes`.
- Evento novo: `pergunta_acrescentada` (`{"pendencia": "<nome>"}`). O estado não muda.

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Instrução da bateria: pergunta antes da dica | `tests/unit/agente/test_prompt_metodo.py::test_bateria_pergunta_antes_da_dica` | unit |
| "Qual é a saúde da bateria? Você pode conferir em Ajustes..." sai na mesma ordem (caso de 2026-12-07) | `tests/unit/application/agente/test_texto_resposta.py::test_validar_saida_nao_move_a_pergunta_caso_2026_12_07` (substitui o teste de `pergunta_no_fim`) | unit |
| Caso de 2026-12-07: só o preço, falta a carcaça → termina com a pergunta da carcaça | `tests/unit/agente/turno/test_pergunta_final.py::test_preco_sem_pergunta_ganha_a_da_carcaca_caso_2026_12_07` | unit |
| Preço com a avaliação pela metade → pergunta final é a próxima da avaliação | `tests/unit/agente/ferramentas/test_consultar_preco.py::test_pergunta_final_volta_a_avaliacao_do_usado` | unit |
| Exceções: vendedor, acordo fechado, despedida, ficha completa | `test_pergunta_final.py::test_nao_acrescenta_*` (um por exceção) e `tests/unit/domain/test_pergunta_pendente.py::test_e_despedida` | unit |
| Mensagem que já tem pergunta não muda | `test_pergunta_final.py::test_com_pergunta_nao_muda` | unit |
| Item ignorado → pergunta o próximo | `test_pergunta_final.py::test_pula_assunto_ignorado` e `test_pergunta_pendente.py::test_proxima_pergunta_pula` | unit |
| Bandeira nunca é perguntada, pagamento só com as formas aceitas | `test_pergunta_pendente.py::test_bandeira_nunca` e `::test_pagamento_formas_aceitas` | unit |
| Regra da pergunta final e exceções no prompt | `test_prompt_metodo.py::test_toda_mensagem_puxa_o_proximo_item` | unit |
| Ordem dos ganchos | `tests/unit/agente/turno/test_ganchos.py` (atualizado) | unit |
| Roteiro da Power continua passando | `uv run python -m evals.roteiro --modo fake` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Ordem livre: sai `pergunta_no_fim`, bateria pergunta antes da dica, regra da pergunta final no prompt | 1 | — | `texto_resposta.py`, `prompt.py`, `templates/sistema_base.md`, `tests/unit/application/agente/test_texto_resposta.py`, `tests/unit/agente/test_prompt_metodo.py`, `tests/unit/application/agente/test_validar_saida.py` | #307 |
| T2 | Gancho `pergunta_final` + perguntas prontas no domínio + pergunta do preço no meio da avaliação | 1 | — | `domain/pergunta_pendente.py` (novo), `turno/pergunta_final.py` (novo), `turno/__init__.py`, `ferramentas/preco.py`, `tests/unit/domain/test_pergunta_pendente.py`, `tests/unit/agente/turno/test_pergunta_final.py`, `tests/unit/agente/turno/test_ganchos.py`, `tests/unit/agente/ferramentas/test_consultar_preco.py` | #308 |

As duas não dividem arquivo. T2 precisa saber se o texto tem pergunta: usa um `tem_pergunta` próprio no gancho (mesma regra de `?`), sem mexer em `texto_resposta.py`, que é de T1.

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json` + cliente TS: nenhum.

## Riscos e decisões
- A pergunta acrescentada é neutra ("você") e pode destoar de um cliente tratado por "o senhor" → as frases usam a forma neutra que serve aos dois registros ("Qual é a capacidade do aparelho?"), sem pronome quando der.
- A IA pode dizer a próxima coisa em forma de convite sem "?" ("Me conta a capacidade.") → o gancho acrescentaria uma pergunta repetida. Risco baixo (o prompt manda perguntar). O evento `pergunta_acrescentada` aparece no Raio-X para acompanhar.
- Tirar `pergunta_no_fim` deixa sair mensagens com texto depois da pergunta — decisão do dono (2026-12-08): nunca mexer na ordem.
- Despedida por regras simples: na dúvida, não acrescenta (melhor não puxar do que insistir).
- A conversa da IA muda (prompt e ganchos), então o CD roda o roteiro real da Power no deploy (§1.6, teto de US$ 0,70).

## Fora do escopo técnico
- Perguntas do agendamento depois da ficha (`agendar_retirada`), que continuam com o prompt.
- Mudar a ordem de `pendencias(ficha)`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
| 2026-12-08 | Implementada no M28 (#307, #308) |
| 2026-12-08 | Revisão 1 do PR #309: `proxima_pendencia` nos contratos; `pergunta_da_pendencia` recebe `ficha` (cor já dada ou "tanto faz" pede a opção); "também não" responde o estado do usado (`domain/repeticao`); `e_despedida` na dúvida é despedida, como o PRD |
