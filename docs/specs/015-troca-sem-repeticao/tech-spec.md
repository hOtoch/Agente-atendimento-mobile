# Tech-spec 015 — Troca sem repetição, mensagens curtas e as pontas soltas da conversa de 2026-12-07

- **Status:** aprovado em 2026-12-07
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M27 — Troca sem repetição e mensagens curtas`
- **Branch:** `milestone/m27-troca-sem-repeticao`

## Resumo da solução
- **Causa da repetição** (código, não LLM): `registrar_usado` devolve `estimativa_troca.texto_pronto` em toda chamada desde
  modelo + capacidade (`ferramentas/usado.py:166`), e o gancho `turno/preco_pedido.py` **cola** esse texto na resposta sempre
  que a LLM não traz o valor. Nada guarda que a estimativa já foi dita.
- **Troca**: a estimativa com texto pronto só sai quando a avaliação fecha (estado completo do usado) e **uma vez**
  (`EstadoAtendimento.estimativa_troca_dita`). Antes disso a ferramenta devolve só `maximo_sem_avarias` (sem texto pronto),
  que a IA usa apenas se o cliente perguntar (intenção nova `VALOR_TROCA`). O gancho só garante a estimativa final não dita.
- **Sem frase repetida**: função pura que retira da resposta as frases com valor (R$) ou aviso de pré-análise que já estavam
  na resposta anterior da IA, salvo se o cliente pediu de novo; roda no gancho de repetição.
- **Mensagens curtas**: função pura `quebrar_mensagem` (até 3 partes por parágrafo/frase, pergunta na última, sem partir
  lista ou valor); `_responder` envia as partes em sequência com "digitando..." e pausa; resumo do pedido e áudio saem inteiros.
- **Preço**: `consultar_preco` passa a devolver o bloco `com_troca` quando a troca foi avaliada; `RegrasPreco.sem_juros_ate`
  (migration 0018, API, tela de Preço) zera a taxa até N parcelas; `registrar_compra` devolve o aviso da oportunidade única.
- **Foto**: `enviar_foto` aceita um SKU oferecido na conversa (não só o escolhido) quando o cliente pediu foto; sem foto da cor, não manda outra.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `quebrar_mensagem`; `frases_repetidas`; `avaliacao_fechada` e `maximo_sem_avarias` da troca; `RegrasPreco.sem_juros_ate` e taxa zero até N; `escolher_foto(..., exigir_cor=True)`; intenções `VALOR_TROCA` e `FOTO` | `backend/app/domain/{mensagem_partes,repeticao,troca,pagamento,foto,intencoes}.py` |
| application | estado `estimativa_troca_dita`; `registrar_usado`, `consultar_preco`, `registrar_compra`, `enviar_foto`; ganchos `preco_pedido`, `repeticao`, `perguntas`; prompt; envio em partes em `_responder`; porta `CanalPort.digitando` opcional | `backend/app/application/agente/...`, `backend/app/application/canal.py` |
| adapters / infra | migration 0018; `regras_preco.sem_juros_ate`; schema/rota de config de preço; `digitando` no Evolution (já existe) e no-op no webchat/Instagram; settings das partes | `backend/migrations/versions/0018_sem_juros_ate.py`, `backend/app/adapters/...`, `backend/app/infra/{settings,composicao}.py` |
| frontend | campo "Parcelas sem juros até" na tela de Preço | `frontend/src/features/configuracoes/...` |
| agente / prompt | passo "Troca" do `sistema_base.md` (sem valor até o fim; máximo só se pedir), instruções de `VALOR_TROCA`, `FOTO` e `JUROS` | `backend/app/application/agente/templates/sistema_base.md`, `turno/perguntas.py` |

## Contratos

### Domínio (T1)
```python
# domain/mensagem_partes.py
LIMITE_PARTE = 300
MAX_PARTES = 3
def quebrar_mensagem(texto: str, *, limite: int = LIMITE_PARTE, max_partes: int = MAX_PARTES) -> tuple[str, ...]:
    """<= limite: (texto,). Senão corta entre parágrafos (\\n\\n), depois entre frases, juntando até `limite`;
    nunca parte uma linha de lista (•, -, 1.) nem um valor; no máximo `max_partes` (o excedente vai na última);
    a frase-pergunta final fica na última parte. Sem parte vazia."""

# domain/repeticao.py (acréscimo)
def frases_repetidas(resposta: str, anterior: str | None) -> tuple[str, ...]:
    """Frases da `resposta` (não perguntas) que (a) citam valores em R$ que **todos** já estavam na `anterior` (um valor
    novo mantém a frase) ou (b), sem valor, trazem o aviso de pré-análise / "aparelho em mãos" que já estava na `anterior`. O critério é o valor e o aviso, não o texto igual
    (no caso real a redação mudava a cada resposta). Perguntas ficam com o gancho M22."""
def sem_frases(resposta: str, frases: Sequence[str]) -> str

# domain/troca.py (acréscimo)
def avaliacao_fechada(usado: Usado) -> bool          # modelo, capacidade, tela, traseira, carcaça e bateria conhecidos
def maximo_sem_avarias(tabela, modelo, capacidade) -> Decimal | None   # o "até R$ X" com tudo perfeito

# domain/intencoes.py: TipoPergunta.VALOR_TROCA ("quanto vale o meu", "quanto dá no meu", "quanto pega o meu ...")
#                      TipoPergunta.FOTO ("tem foto", "manda foto", "foto do/da ...")
# domain/foto.py: escolher_foto(item, fotos, *, exigir_cor: bool = False) — com exigir_cor, só SKU ou modelo+cor
```

### Sem juros até N (T2)
```python
@dataclass(frozen=True, slots=True)
class RegrasPreco:
    ...
    sem_juros_ate: int = 1     # 1..max_parcelas; só vale se repassa_taxa (sem repasse tudo é sem juros)
# parcela de n vezes: taxa 0 quando n <= sem_juros_ate (valor = preço / n, ROUND_HALF_UP), senão a taxa de n
# ValueError (-> 422) se sem_juros_ate < 1 ou > max_parcelas
```
- `GET/PUT /lojas/{loja_id}/config/preco`: campo `sem_juros_ate: int` (padrão 1); 422 com mensagem "não pode passar do máximo de parcelas".
- Migration `0018_sem_juros_ate` (só aditiva): `regras_preco.sem_juros_ate INTEGER NOT NULL DEFAULT 1`, CHECK `sem_juros_ate >= 1`.
- Tela de Preço: campo numérico "Parcelas sem juros até" (desabilitado quando a loja não repassa a taxa).

### Agente — troca e repetição (T3)
- `EstadoAtendimento.estimativa_troca_dita: bool = False` (persistido como os demais campos; estado antigo sem o campo → False).
- `registrar_usado` devolve `estimativa_troca`:
  - avaliação **aberta**: `{"maximo_sem_avarias": "R$ 1.050,00", "instrucao": "Não diga este valor; use só se o cliente perguntar quanto vale o aparelho dele, uma vez, como máximo sem avarias, sem o preço com troca."}` — sem `texto_pronto`;
  - avaliação **fechada** e `estimativa_troca_dita` falso: o bloco de hoje (`tipo: "estimado"`, `valor`, `diferenca`, `texto_pronto`, `mensagem: _ENVIAR`);
  - fechada e já dita: só os valores (`valor`, `diferenca`), sem `texto_pronto`.
- `preco_pedido`: só garante a estimativa quando há `texto_pronto` (fechada e não dita); depois de enviada, marca `estimativa_troca_dita`.
- Gancho `repeticao` (depois): aplica `frases_repetidas(resposta, ultima_resposta_ia)` exceto quando o cliente fez um pedido de
  preço/valor nesta mensagem (`pedidos_preco`/`VALOR_TROCA`) ou quando o turno consultou preço sem erro
  (`consultar_preco`, `calcular_proposta`, `liberar_desconto`).
- `perguntas.py`: instruções para `VALOR_TROCA` (máximo sem avarias, uma vez, volta à pergunta pendente), `FOTO`
  (chame `enviar_foto` com o SKU da cor pedida; sem foto, diga que não tem) e `JUROS` (use `cartao.sem_juros_ate`).
- `sistema_base.md`: passo "Troca" reescrito (sem valor até o fim; o valor sai uma vez, no fim) e a descrição desatualizada de `consultar_preco` corrigida.
- Teste de regressão com a conversa real de 2026-12-07 (respostas reais da LLM como entrada) e 1 caso novo no roteiro da Power (fake verde; o real roda no CD).

### Agente — preço, juros e desconto (T4)
- `consultar_preco` devolve `com_troca: {"troca": "R$ 1.050,00", "pix": ..., "parcelas": ...}` quando `estado` tem a troca
  avaliada (fechada); a `mensagem` manda usar `com_troca` para todo valor dito ao cliente. `cartao.sem_juros_ate: int` e a frase
  "sem juros em até Nx de R$ X; acima disso tem a taxa do cartão".
- `registrar_compra`: quando a data registrada ativa a oportunidade única (`domain/desconto.oportunidade_unica`), devolve
  `desconto_oportunidade: {"valor": "R$ 100,00", "texto_pronto": "Como a compra é pra daqui a mais de 2 semanas, você ganha R$ 100,00 de desconto."}`
  e a `mensagem` manda enviar o texto naquela resposta.

### Envio em partes e foto (T5)
```python
# application/canal.py
class CanalComDigitando(Protocol):
    async def digitando(self, destinatario: str, segundos: float) -> None: ...
```
- `_responder(texto, *, inteira: bool)`: `inteira` quando há áudio ou quando a resposta é o resumo do pedido (turno com
  `confirmacao`/proposta apresentada nesta rodada). Senão `quebrar_mensagem(texto, limite=settings.MENSAGEM_PARTE_LIMITE)`;
  entre partes: `digitando` (se o canal tiver) e `sleep(settings.MENSAGEM_PAUSA_S)` por porta de relógio injetável (fake nos testes).
  Cada parte é uma saída registrada e publicada no painel. Falha numa parte interrompe as seguintes (erro como hoje).
- Settings: `MENSAGEM_PARTE_LIMITE=300`, `MENSAGEM_PAUSA_S=1.5` (+ `.env.example`).
- `enviar_foto(sku)`: aceita SKU que `consultar_estoque` devolveu na conversa quando o cliente pediu foto (intenção `FOTO`
  na mensagem), usa `escolher_foto(..., exigir_cor=True)`; sem foto → `enviada: False` com "diga que não tem foto dessa cor".
  Uma vez por SKU (como hoje).

## Dados e migrations
- `0018_sem_juros_ate` (dono: T2), aditiva; downgrade remove a coluna.
- `estimativa_troca_dita` vive no estado JSON da conversa (sem migration); estado antigo → `False`.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Sem valor de troca da capacidade à carcaça (caso real) | `tests/unit/agente/ferramentas/test_estimativa_troca.py`, `tests/unit/agente/turno/test_preco_pedido.py::test_caso_real_2026_12_07_*` | unit |
| Valor + preço com troca uma vez no fim, sem repetir depois | `test_estimativa_troca.py::test_fechada_*`, `tests/unit/application/agente/test_processar_troca_sem_repeticao.py` (FakeLLM, conversa inteira) | unit |
| Pedido antes: só o máximo sem avarias | `tests/unit/domain/test_troca.py`, `tests/unit/domain/test_intencoes.py`, `tests/unit/agente/turno/test_perguntas.py` | unit |
| Frase repetida retirada | `tests/unit/domain/test_repeticao.py`, `tests/unit/agente/turno/test_repeticao.py` | unit |
| Até 3 mensagens, pergunta na última; resumo inteiro | `tests/unit/domain/test_mensagem_partes.py`, `tests/unit/application/agente/test_processar_partes.py`, `tests/unit/adapters/test_canal_digitando.py` | unit |
| Foto pedida antes da escolha; sem foto da cor | `tests/unit/domain/test_foto.py`, `tests/unit/agente/ferramentas/test_foto.py` | unit |
| Parcelas com troca | `tests/unit/agente/ferramentas/test_consultar_preco.py::test_com_troca_*` | unit |
| Sem juros até 3x (cálculo, API, tela) | `tests/unit/domain/test_pagamento.py`, `tests/integration/test_migration_0018.py`, `tests/unit/adapters/test_config_api.py`, `frontend/src/features/configuracoes/*preco*.test.tsx` | unit / integration / componente |
| Desconto avisado na data | `tests/unit/agente/ferramentas/test_registrar_compra.py::test_oportunidade_*` | unit |
| Caso real vira regressão + roteiro | testes acima com a conversa de 2026-12-07; `evals/roteiro` caso novo, `tests/unit/evals/test_roteiro_*` | unit / eval fake |
| Nenhum teste pago | FakeLLM, relógio e canal falsos | — |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio: partes da mensagem, frase repetida, troca fechada/máximo, foto exige cor, intenções | 1 | — | `domain/{mensagem_partes,repeticao,troca,foto,intencoes}.py` + testes | #297 |
| T2 | "Sem juros até Nx": domínio, migration, API e tela de Preço | 1 | — | `domain/pagamento.py`; migration 0018; `models.py`; repositório/schema/rota de config de preço; `openapi.json` + cliente TS; tela de Preço do painel + testes | #298 |
| T3 | Agente: troca só no fim, máximo se pedir, sem frase repetida, prompt e caso real | 2 | T1 | `ferramentas/usado.py`, `estado.py`, `turno/{preco_pedido,repeticao,perguntas}.py`, `templates/sistema_base.md`, `evals/roteiro/*` + testes | #299 |
| T4 | Agente: parcelas com troca, sem juros até N e aviso do desconto | 2 | T1, T2 | `ferramentas/preco.py`, `ferramentas/compra.py` + testes | #300 |
| T5 | Envio em até 3 mensagens e foto pedida antes da escolha | 2 | T1 | `application/canal.py`, `processar_conversa.py`, `adapters/outbound/canal/{evolution,webchat,instagram}.py`, `infra/{settings,composicao}.py`, `.env.example`, `ferramentas/foto.py` + testes | #301 |

Nota de posse: a descrição desatualizada de `consultar_preco` ("o valor da troca só sai com a ficha completa") fica com a T4
(dona de `preco.py`); a T3 não edita `preco.py`. `estado.py` é só da T3; a T4 lê a troca avaliada pela ficha (`avaliacao_fechada`).

**Arquivos compartilhados e dono por onda:** migrations: T2 · `openapi.json` + cliente TS: T2 · `pyproject.toml`/`uv.lock`: ninguém ·
`processar_conversa.py`: T5 · `turno/perguntas.py` e `sistema_base.md`: T3.

## Riscos e decisões
- **Muda a decisão de 2026-12-05 (spec 010)** de dar a estimativa logo após modelo e capacidade → registrar em `context.md` §10;
  os testes que fixavam o comportamento antigo (`test_preco_pedido.py`, `test_estimativa_troca.py`, casos do roteiro M22) mudam junto.
- **Quebra de mensagem pode separar contexto** → corte só entre parágrafos/frases, lista inteira, pergunta na última; limite configurável.
- **Ordem das partes no WhatsApp** → envio sequencial com `await` em cada parte; pausa curta.
- **Retirar frase repetida pode deixar resposta vazia** → se sobrar só vazio, mantém a resposta original (a próxima pergunta nunca é retirada: é pergunta).
- **LLM real ainda pode repetir por conta própria** → o gancho de frase repetida corta; o caso novo do roteiro mede no CD.
- **Custo**: o roteiro real passa de 21 para 22 casos (estimativa ~US$ 0,58, dentro do teto de US$ 0,70).

## Fora do escopo técnico
- Galeria de fotos, foto de outra cor; partes em áudio; mudar a tabela de troca ou a ordem das perguntas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-07 | Rascunho inicial |
| 2026-12-07 | Onda 1: (#297) `quebrar_mensagem` corta por parágrafo, linha e frase e mantém lista (cabeçalho ":" + itens) num bloco só, mesmo acima do limite; `frases_repetidas` compara valores em R$ numericamente e o aviso por `pré-análise\|pré-avaliação\|aparelho em mãos`; `VALOR_TROCA` suprime `PRECO` na mesma frase; `_RE_CUE` aceita "manda/mostra/envia foto". (#298) a tela de Preço é `features/onboarding/passo-preco.tsx` (serve onboarding e configurações); `sem_juros_ate` só vale com valor ≥ 2 (o padrão 1 mantém a taxa do 1x de hoje); erro `SemJurosAcimaDoMaximo`; teste da rota em `tests/integration/test_config_api.py`. Para a T4: `sem_juros_ate == 1` = loja sem parcelamento sem juros |
| 2026-12-07 | Onda 2: (#299) estado ganha também `ultima_resposta_ia` (gravada pelo gancho `repeticao.depois`); a estimativa fechada e já dita traz `instrucao` "não repita"; o gancho de repetição pula a estimativa final do turno, a resposta com pedido de preço/valor e o resumo do pedido; caso 22 `troca_valor_no_fim` no roteiro (estimativa real US$ 0,61). Resposta descartada restaura `ultima_resposta_ia` e `estimativa_troca_dita`. (#300) com a troca avaliada os campos de topo de `consultar_preco` já vêm com a troca (`com_troca`, `preco_pix_sem_troca`); `cartao.frase_sem_juros`; `registrar_compra.desconto_oportunidade` + `mensagem_desconto`, avisado uma vez pela data já gravada (sem campo novo). (#301) `CanalComDigitando.digitando(loja_id, destinatario, segundos)`; settings `mensagem_parte_limite`/`mensagem_pausa_s`; sem limite (evals, testes) a resposta sai inteira; pausa pelo `RelogioPort.dormir`; foto por pedido aceita SKU do modelo de interesse com estoque consultado |
| 2026-12-07 | Implementada na M27 (#297–#301) |
| 2026-12-07 | Revisão do PR #302 (rodada 1): `frases_repetidas` só corta a frase em que todos os valores já foram ditos (o aviso só conta em frase sem valor); o gancho de repetição não corta quando o turno consultou preço sem erro ("simula em 10x", "e no débito?") |
