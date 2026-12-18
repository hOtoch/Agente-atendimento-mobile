# Tech-spec 056 — Abertura fixa, voz de vendedora e valor repetido na conversa

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-430](https://otochpower.atlassian.net/browse/EQ-430))
- **Branch:** `task/056-abertura-e-voz-de-vendedora`

## Resumo da solução
- **Abertura.** Um gancho de entrada novo, `turno/abertura.py`, entra por último na cadeia `antes`.
  - Na primeira resposta da conversa, com o nome desconhecido, ele devolve a abertura como `resposta_direta` (sem LLM, pelo caminho que o cartão e a mídia já usam) e marca `nome_perguntado`.
  - Com o nome conhecido, ele devolve a abertura num campo novo, `mensagem_antes`. O turno a envia antes de chamar o LLM e põe uma nota para a IA não se apresentar de novo.
  - O texto sai de uma função pura do domínio.
  - Os modos `FATOS_E_NOME` e `SO_CUMPRIMENTO` do decisor (052) deixam de existir: a primeira resposta sem nome agora é sempre a abertura.
- **Voz de vendedora.**
  - Regra no `sistema_base.md`.
  - Revisão das frases das ferramentas que a IA lê e repete (campos `mensagem`, `instrucao`, `aviso`).
  - Caso novo no eval de passo.
  - Checagem `linguagem_de_sistema` na Qualidade da IA.
- **Valor repetido.** O estado guarda os valores em R$ já ditos pela IA na conversa (`valores_ditos`). A conferência `repeticao.falta` passa a comparar com eles, não só com a última resposta.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `texto_da_abertura` (pura); `frases_repetidas` com os valores já ditos; `valores_em_reais` público; checagem `linguagem_de_sistema` e a lista de expressões; decisor sem os dois modos da 1ª resposta | `domain/abertura.py`, `domain/repeticao.py`, `domain/qualidade/checagens.py`, `domain/proximo_passo.py` |
| application | gancho `abertura`; campo `mensagem_antes` no `ResultadoEntrada`; envio da abertura antes do LLM; `valores_ditos` no estado; `repeticao.falta` e `depois` | `agente/turno/abertura.py`, `turno/tipos.py`, `turno/__init__.py`, `turno/objetivo.py`, `processar_conversa.py`, `estado.py`, `turno/repeticao.py`, `painel/casos_de_uso.py` (rótulo da checagem) |
| agente / prompt | regra da voz de vendedora; frases das ferramentas em linguagem de loja | `templates/sistema_base.md`, `ferramentas/*.py` (só textos) |
| evals | caso do "preto"; casos de 1ª resposta ajustados à abertura | `backend/evals/passo/casos/` |
| adapters / frontend | nada, se o painel já lista as checagens pelo nome vindo da API (a T5 confere) | — |

## Contratos
```python
# domain/abertura.py (T1)
def texto_da_abertura(
    *,
    saudacao: str,            # "bom dia" | "boa tarde" | "boa noite" (relogio_turno.saudacao)
    loja: str,                # perfil.nome_exibicao
    atendente: str | None,    # perfil.nome_atendente; None/vazio = "Aqui é da equipe da <loja>"
    papel: str | None,        # perfil.papel_atendente; vazio = sem papel
    nome_cliente: str | None, # None = termina com "Como posso te chamar?"
    com_emoji: bool,          # True = um emoji de cumprimento no fim da apresentação
) -> str: ...
# Exemplos (viram os testes):
# saudacao="boa tarde", loja="Conecta Cell", atendente="Bia", papel="consultora de vendas",
#   nome_cliente=None, com_emoji=False
#   -> "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?"
# saudacao="bom dia", nome_cliente="Hugo", mesmos dados
#   -> "Bom dia, Hugo! Meu nome é Bia, consultora de vendas da Conecta Cell."
# atendente=None, papel=None -> "Boa tarde! Aqui é da equipe da Conecta Cell. Como posso te chamar?"
# O papel que já cita a loja não a repete (mesma regra de prompt._linha_atendente).
# "Meu nome é <atendente>": sem artigo antes do nome, porque o codigo nao adivinha genero.

# turno/tipos.py (T5)
@dataclass(frozen=True, slots=True)
class ResultadoEntrada:
    ...
    mensagem_antes: str | None = None
    """Spec 056: texto que o codigo envia antes da resposta do LLM, numa mensagem separada."""

# domain/repeticao.py (T2)
def frases_repetidas(
    resposta: str, anterior: str | None, ditos: frozenset[Decimal] = frozenset()
) -> tuple[str, ...]: ...
# `ditos` = valores ja ditos na conversa; uma frase com valor e repeticao se TODOS os valores dela
# estao em `ditos` ou na `anterior`. Valor novo mantem a frase (como hoje).

# estado.py (T2)
valores_ditos: tuple[str, ...] = ()   # Decimal em texto ("5984.05"); dado antigo sem a chave = ()
```
- **Estado:** `valores_ditos` é uma chave nova no JSON do estado; quem não tem a chave lê `()`. Não há migration.
- **Eventos:**
  - a abertura grava `abertura_enviada` com `{"com_nome": bool}`;
  - a checagem nova aparece como `checagem = "linguagem_de_sistema"`, na métrica `fala_fiel`.

## Dados e migrations
Nenhuma. `valores_ditos` mora no JSON do estado do atendimento (como `ultima_resposta_ia`).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Abertura sem nome, sem LLM, nos dois ritmos | `tests/unit/application/agente/test_processar_abertura.py::test_primeira_mensagem_sem_nome_sai_so_a_abertura` (FakeLLM sem nenhuma chamada; parametrizado por ritmo) | unit |
| Depois do nome, não pergunta de novo e trata do pedido da 1ª mensagem | `test_processar_abertura.py::test_depois_da_abertura_nome_ja_perguntado` + `tests/unit/domain/test_proximo_passo.py` (sem os modos da 1ª resposta) | unit |
| Nome do WhatsApp: duas mensagens | `test_processar_abertura.py::test_nome_conhecido_abertura_e_resposta_separadas` (ordem das mensagens no canal fake, nota para não se apresentar) | unit |
| Sem atendente, com e sem emoji | `tests/unit/domain/test_abertura.py` (tabela de exemplos) e `test_processar_abertura.py::test_emoji_segue_o_perfil` | unit |
| Parada, áudio sem transcrição e fora do horário vencem | `test_processar_abertura.py::test_pedido_de_atendente_na_primeira_vence`, `::test_cartao_vence`, `::test_audio_sem_transcricao_vence` | unit |
| Regra da voz no prompt, dentro do teto | `tests/unit/agente/test_prompt_voz_de_vendedora.py` + `test_prompt_metodo.py` (teto) | unit |
| Ferramentas sem palavras de sistema | `tests/unit/agente/test_ferramentas_linguagem_de_loja.py` (varre os textos `mensagem`/`instrucao`/`aviso` dos resultados das ferramentas nos cenários de teste com a lista do domínio) | unit |
| Caso do "preto" no eval | `backend/evals/passo/casos/real_2026_12_17_preto_t4.json` + eval fake verde | eval fake |
| Qualidade acusa linguagem de sistema | `tests/unit/domain/qualidade/test_checagens.py::test_linguagem_de_sistema` (com o texto real do caso) | unit |
| Valor repetido na conversa toda | `tests/unit/domain/test_repeticao.py` (com `ditos`) + `tests/unit/agente/turno/test_repeticao.py::test_preco_da_3a_resposta_repetido_na_5a` (texto real do caso) | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Texto da abertura no domínio | 1 | — | `backend/app/domain/abertura.py` (pode remover `separar_abertura`, sem chamador em produção, e os testes dela), `tests/unit/domain/test_abertura.py` | EQ-431 |
| T2 | Valor repetido na conversa toda | 1 | — | `backend/app/domain/repeticao.py`, `backend/app/application/agente/estado.py`, `backend/app/application/agente/turno/repeticao.py` e os testes deles | EQ-432 |
| T3 | Voz de vendedora no prompt e nas ferramentas | 1 | — | `backend/app/application/agente/templates/sistema_base.md`, textos em `backend/app/application/agente/ferramentas/*.py`, `tests/unit/agente/test_prompt_voz_de_vendedora.py`, `tests/unit/agente/test_ferramentas_linguagem_de_loja.py`, testes de ferramenta que fixam esses textos, snapshots do prompt | EQ-433 |
| T4 | Checagem "linguagem de sistema" na Qualidade da IA | 1 | — | `backend/app/domain/qualidade/checagens.py`, `backend/app/application/painel/casos_de_uso.py` (rótulo), frontend só se o rótulo for fixo lá, `tests/unit/domain/qualidade/test_checagens.py` | EQ-434 |
| T5 | Abertura no turno e decisor sem os modos da 1ª resposta | 2 | T1 | `backend/app/application/agente/turno/abertura.py` (novo), `turno/tipos.py`, `turno/__init__.py`, `turno/objetivo.py`, `processar_conversa.py`, `backend/app/domain/proximo_passo.py` e os testes deles; testes de turno inteiro que fixavam a 1ª resposta | EQ-435 |
| T6 | Eval: casos da 1ª resposta e caso do "preto" | 3 | T3, T5 | `backend/evals/passo/casos/*.json`, roteiros da fumaça (`roteiro_fake`) | EQ-436 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: nenhuma · `openapi.json` + cliente TS: ninguém (a T4 confere se o rótulo da checagem passa pela API).

### Detalhes por tarefa
- **T1:** função pura, sem IO, com os exemplos do contrato.
  - O emoji de cumprimento é fixo (um só, ex.: 😊).
  - Saudação com a primeira letra maiúscula.
  - Nome do cliente como veio (o `registro` já tira o primeiro nome).
- **T2:** `valores_em_reais` passa a ser público em `domain/repeticao.py` (ou uma função `valores_ditos_em(texto)`).
  - `repeticao.depois` acrescenta ao estado os valores do texto enviado.
  - Mensagens prontas (ficha, fechamento) também somam: a IA não deve repetir depois o que a ficha mostrou sem o cliente pedir.
  - `repeticao.falta` passa `ditos` a `frases_repetidas`.
  - Dispensas que ficam: o cliente pediu o preço ou o valor da troca (`_cliente_pediu_valor`), mensagem pronta e estimativa final.
  - A dispensa "o turno consultou preço com sucesso" **saiu** (revisão do PR #494, rodada 1): a saída real das ferramentas de preço sempre traz totais que a IA não diz (total do cartão, débito), e a dispensa liberava o caso do PRD. Quem libera é a fala do cliente: além do pedido de preço e do valor da troca, uma condição de pagamento (`_PEDE_CONDICAO`: "simula", "débito", "cartão", "pix", "parcela", "à vista", "entrada", "10x"). Valor novo no texto da IA continua mantendo a frase.
  - Teste de regressão com o texto real das respostas 3 e 5 do PRD (regra 8).
- **T3:** regra curta no `sistema_base.md`, do tipo:
  - "Fale como vendedora de loja, sobre o cliente e o aparelho; os campos e status das ferramentas são internos: nunca diga ao cliente que algo 'ficou confirmado', 'foi registrado' ou que 'faltam informações para consultar'. Ex.: 'Vou deixar anotado o iPhone 17 preto, novo'."
  - Sem ordem de tamanho (054).
  - Revisar as frases das ferramentas que a IA lê como texto: ex.: "item do estoque confirmado" (`_comum.py:35`), "Pedido confirmado pelo cliente" (`fechamento.py:70`), "Nada a registrar; siga."
  - **Não renomear chaves JSON** (`confirmado`, `sku_confirmado`, `pedido_confirmado`): são contrato com o turno e os testes; a regra do prompt cobre que são internas.
  - O teste de varredura usa a lista de expressões do domínio da T4. Como a T4 é da mesma onda, a T3 usa uma lista local no teste, e a T5 ou a integração as unem se for o caso.
- **T4:** checagem em `checagens.py`, métrica `FALA_FIEL`.
  - Lista fixa e conservadora: "ficou confirmad", "foi confirmad", "foi registrad", "ficou registrad", "registrei no sistema", "no sistema", "faltam (algumas )?informações para (eu )?consultar".
  - Por palavra, sem acento e fora de pergunta.
  - Liga em `avaliar_conversa`.
  - Rótulo legível no painel ("Linguagem de sistema").
  - Teste com a frase real do PRD e com falsos positivos ("a bateria é confirmada na loja" não conta: é fato do aparelho, não narração do sistema; se a lista pegar, estreite).
- **T5:**
  - **Gancho `abertura`** (último da cadeia `antes`), que só age na primeira resposta (`not estado.ultima_resposta_ia`):
    - sem nome: `resposta_direta` com o texto, e o estado sai com `nome_perguntado=True` e `ultima_resposta_ia=<texto>`;
    - com nome: `mensagem_antes` com o texto e a nota "Você já se apresentou numa mensagem separada; não cumprimente nem se apresente de novo".
  - **Saudação e emoji:** a saudação vem de `relogio_turno.saudacao(ctx.agora)` (hora local, como o turno faz); o emoji, da política do perfil de atendimento (`ctx.voz`, a mesma de `emoji_saida`).
  - **`_rodar_antes`:** quando um gancho anterior já forçou handoff (`motivo`), a `resposta_direta` e a `mensagem_antes` da abertura são ignoradas, e a resposta de parada vence (PRD, casos de borda).
  - **Envio:** o turno envia a `mensagem_antes` pelo mesmo caminho da resposta direta (transcrição como `assistant`, canal) antes de montar o histórico do LLM; o evento é `abertura_enviada`.
  - **Decisor:** saem `ModoResposta.FATOS_E_NOME` e `SO_CUMPRIMENTO`, a regra "na primeira resposta o nome ganha dos candidatos" e o uso do ritmo nesse ponto (o `primeira_resposta` da `SituacaoTurno` sai se ficar sem uso). O nome ainda não perguntado (caso raro: parada na 1ª) segue a regra do "primeiro turno livre".
  - **Regressão:** a conversa do PRD com FakeLLM. A 1ª mensagem não chama o LLM; a 2ª ("sou o Hugo") recebe o objetivo do preço (com a trava da data) e não o do nome.
- **T6:**
  - **Os 20 casos de 1ª resposta sem nome** (lista em "Riscos") passariam a ter a abertura como resposta e a deixar de testar a IA. Para cada um:
    - se o caso testa o que a IA responde à 1ª mensagem, ganha `nome_cliente` no estado (anonimizado, ex.: "Ana"). Assim ele testa a resposta da IA depois da abertura com nome;
    - se o caso é de parada (`roteiro_10_pedido_humano_t1`, `roteiro_pos_venda_t1`), fica como está;
    - um caso novo `abertura_sem_nome_t1` confere a abertura (sem LLM).
  - **Caso novo `real_2026_12_17_preto_t4`:** histórico até "preto", com a rubrica "fala como vendedora: anota a cor/modelo para o cliente, sem dizer que algo ficou confirmado ou registrado; não repete o preço já dito".
  - **Fumaça:** ajustar só o `roteiro_fake` que dependia da 1ª resposta.
  - Eval fake verde.

## Riscos e decisões
- **Os 20 casos de 1ª resposta no eval:**
  - `cenario_compra_em_20_dias_t1`, `cenario_preco_logo_de_cara_t1`, `cenario_quer_24x_t1`, `cenario_seminovo_sem_bateria_t1`, `cenario_so_oi_t1`, `cenario_usado_samsung_t1`, `real_2026_12_17_t1`;
  - `roteiro_01_formal_t1`, `roteiro_02_giria_t1`, `roteiro_03_orcamento_t1`, `roteiro_09_fora_de_estoque_t1`, `roteiro_10_pedido_humano_t1`, `roteiro_picadas_t1`, `roteiro_palavrao_preco_t1`, `roteiro_pos_venda_t1`, `roteiro_custo_t1`, `roteiro_giria_troca_t1`, `roteiro_parcelamento_t1`, `roteiro_tudo_na_primeira_t1`;
  - `real_2026_12_14_t1` já tem nome.
  - Sem o ajuste da T6 eles reprovam ou deixam de medir a IA. Com o ajuste, medem a resposta depois da abertura com nome. O eval real fica mais barato (casos sem LLM) e o número de aprovados muda de base: compare com a `main` olhando caso a caso.
- **Primeira resposta medida por `ultima_resposta_ia` vazia.** A resposta direta grava `ultima_resposta_ia` no estado do gancho; sem isso, a próxima mensagem abriria de novo. Há teste.
- **A abertura com nome fica pronta antes do LLM.** Se o cliente mandar outra mensagem durante a geração, a resposta do LLM pode ser descartada (regra do descarte), mas a abertura já saiu. Aceito: na rodada seguinte não há abertura (`ultima_resposta_ia` já tem o texto).
- **Valor repetido mais rígido pode pedir mais reescritas pagas.** As dispensas (o cliente pediu o preço, o valor da troca ou uma condição de pagamento; valor novo; mensagem pronta; estimativa final) seguram o caso comum. O evento `conferencia_nao_cumprida` mostra o volume.
- **Sem artigo antes do nome da atendente** ("Meu nome é Bia", não "Sou a Bia"): o código não adivinha gênero a partir do nome. O papel ("consultora de vendas") é o que a loja cadastrou.
- **Lista de expressões curta** para não acusar falso positivo; ela cresce com os casos que o dono achar.

## Desvios aceitos na execução
- **Emoji da abertura:** 👋 (`EMOJI_DE_CUMPRIMENTO`), só com perfil de atendimento que usa emoji ("poucos" ou "bastante"); sem perfil (padrão da Power) sai sem.
- **Sem atendente:** o papel é ignorado e sai "Aqui é da equipe da <loja>." (usar o papel sem nome pediria gênero).
- **`separar_abertura` removida** (sem chamador); `e_pergunta_de_cumprimento` ficou.
- **`ModoResposta` ficou só com `NORMAL`** (o campo `Objetivo.modo` continua, o rastro grava "normal"); saíram `_fato_do_adiado` e `SituacaoTurno.primeira_resposta`.
- **Com nome, a abertura também vai para `ultima_resposta_ia`**; no descarte da resposta do LLM o turno mantém a abertura e repõe `valores_ditos`.
- **`_rodar_antes`:** um gancho depois de um handoff forçado que traga `resposta_direta` ou `mensagem_antes` é ignorado por inteiro.
- **`prompt.py` (EQ-433, fora da posse):** a mensagem de estado deixou de mandar "explicar que faltam informações", origem direta do caso.
- **Rótulo da checagem:** o painel mostra o nome cru das checagens; nada mudou no painel nem em `casos_de_uso.py`.
- **Eval:** `evals/passo/executor.py` semeia `ultima_resposta_ia` com a última fala da IA do histórico (EQ-435). `roteiro_16_pos_venda_t1` não é parada de gancho (quem detecta é a IA): ganhou nome como os outros; só `roteiro_10_pedido_humano_t1` ficou sem nome. `abertura_sem_nome_t1` confere a abertura pela ausência de LLM e de ferramentas (o formato do caso não tem checagem positiva de texto).

- **Correção pedida na avaliação local (caso do dono, 2026-12-17):**
  - A abertura não decide mais por `not estado.ultima_resposta_ia`: abre só se a conversa nunca teve saída (porta nova `RepositorioProcessamento.conversa_ja_respondida`, em `ContextoTurno.conversa_ja_respondida`), sem `ultima_resposta_ia` e sem retorno da IA (EQ-441).
  - O pedido da 1ª mensagem (antes do nome) fica em `pedido_antes_do_nome` e chega ao turno seguinte como nota e detalhe do objetivo `MODELO` (`SituacaoTurno.pedido_pendente`, `ja_escreveu`); "Nada ainda: é o início da conversa." virou "Nada registrado ainda." (EQ-435).
  - O prompt fixo perdeu as ordens de se apresentar e os exemplos de abertura; "Se cumprimentar" não entra no turno da abertura com nome (EQ-442).
  - O executor do eval registra a fala da IA do histórico como saída antiga (`adicionar_saida_antiga`) em vez de semear `ultima_resposta_ia`. Caso novo `real_2026_12_17_abertura_t2`.

## Fora do escopo técnico
- Renomear chaves JSON das ferramentas.
- Juiz por LLM na Qualidade da IA.
- Texto da abertura editável (tela, rota, coluna).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Implementada (EQ-431 a EQ-436); desvios aceitos registrados |
| 2026-12-17 | Revisão do PR #494: a dispensa pela consulta de preço saiu; a condição de pagamento pedida pelo cliente libera a repetição |
| 2026-12-17 | Correção da avaliação local: critério da abertura pela conversa (EQ-441), pedido da 1ª mensagem (EQ-435) e prompt sem apresentação (EQ-442) |
