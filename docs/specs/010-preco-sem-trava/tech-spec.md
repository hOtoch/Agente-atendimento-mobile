# Tech-spec 010 — Preço sem trava e nenhuma pergunta repetida

- **Status:** aprovado em 2026-12-05
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M22 — Preço sem trava e nenhuma pergunta repetida`
- **Branch:** `milestone/m22-preco-sem-trava`

## Resumo da solução
- **Domínio:**
  - parcela pela **maior taxa** entre as bandeiras, quando a bandeira não é informada (`Bandeira | None`);
  - `parcela_ate` (máximo da loja ou número pedido);
  - `estimar_troca` com estado parcial ("até") e completo;
  - `domain/repeticao.py`, que reconhece o assunto das perguntas da IA e se o cliente respondeu.
- **Ferramentas:**
  - a bandeira sai das pendências e de toda pergunta;
  - `consultar_preco` aceita o número de parcelas;
  - `registrar_usado` devolve a estimativa da troca e a diferença com texto pronto;
  - o gancho `preco_pedido` passa a garantir também o valor da troca no texto enviado.
- **Turno:**
  - gancho de entrada `repeticao`: com pergunta ignorada, a nota do turno proíbe repetir e dá o padrão do assunto;
  - gancho de saída que tira a frase da pergunta repetida, se o modelo insistir.
- **Prompt, roteiro e teto:** 3 casos novos no roteiro da Power e teto de US$ 0,70 (deploy, teste de perfil e CLAUDE.md §1.6).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `TabelaTaxas.maior_taxa`, bandeira opcional nas formas, `parcela_ate`, `ParcelaAte`; `CondicaoParcial`, `EstimativaTroca`, `estimar_troca`; `repeticao.py` (assunto da pergunta, resposta do cliente, repetição, padrões); a ficha sem a pendência de bandeira | `backend/app/domain/pagamento.py`, `troca.py`, `repeticao.py` (novo), `ficha.py` |
| application | conversão da ficha sem bandeira; proposta com "até"; campos novos do estado | `backend/app/application/agente/conversao.py`, `proposta.py`, `estado.py` |
| agente / ferramentas | `consultar_preco(parcelas)`, `registrar_compra` sem bandeira, `registrar_usado` com estimativa e diferença, `recomendar_aparelho` sem orçamento (entrada), elogio de cor só se o cliente escolheu | `backend/app/application/agente/ferramentas/{preco,compra,_comum,usado,recomendacao}.py` |
| agente / turno | gancho de entrada e de saída `repeticao`; `preco_pedido` cobre a troca; `_marcar_perguntas` grava os assuntos perguntados | `backend/app/application/agente/turno/{repeticao,__init__,preco_pedido,aprovacao}.py`, `processar_conversa.py` |
| agente / prompt e eval | texto sobre estimativas e sem bandeira; 3 casos do roteiro; teto de US$ 0,70 | `backend/app/application/agente/prompt.py`, `backend/evals/roteiro_power/*`, `backend/evals/roteiro.py`, `backend/app/domain/perfil_atendimento.py`, `infra/prod/deploy.ps1`, `CLAUDE.md` |
| adapters / frontend | nada | — |

**O código decide, o LLM conversa:** todo valor (parcela, "até" da troca, estimativa, diferença) sai de função do domínio, e toda frase com valor sai em `texto_pronto` da ferramenta. A decisão de "não repita" e o padrão do assunto também são do código: o modelo recebe a nota, e o gancho de saída garante.

## Contratos
Criados na onda 1 e consumidos nas ondas 2 e 3.

```python
# backend/app/domain/pagamento.py (T1)
class TabelaTaxas:
    def maior_taxa(self, chave: ChaveTaxa) -> Decimal:
        """Maior taxa entre as bandeiras para a chave (bandeira ausente ou None = "igual" = a da
        MASTERCARD). TaxaNaoCadastrada sem nenhuma referencia."""

@dataclass(frozen=True, slots=True)
class Debito:            bandeira: Bandeira | None = None       # None = maior taxa
class Credito:           parcelas: int; bandeira: Bandeira | None = None
class EntradaMaisCredito: entrada: Dinheiro; parcelas: int; bandeira: Bandeira | None = None
# calcular_pagamento: bandeira None -> taxas.maior_taxa(chave); com bandeira, igual a hoje.

@dataclass(frozen=True, slots=True)
class ParcelaAte:
    parcelas: int
    valor_parcela: Dinheiro
    limitada_ao_maximo: bool   # o cliente pediu mais do que a loja parcela

def parcela_ate(
    base: Dinheiro, regras: RegrasPreco, taxas: TabelaTaxas, parcelas: int | None = None
) -> ParcelaAte | None:
    """Parcela pela maior taxa: `parcelas` (limitada a regras.max_parcelas) ou o maximo.
    None se a loja nao parcela (max_parcelas <= 1) ou se nao ha taxa cadastrada."""

# backend/app/domain/troca.py (T1)
@dataclass(frozen=True, slots=True)
class CondicaoParcial:
    tela_danificada: bool | None = None
    traseira_danificada: bool | None = None
    carcaca_marcada: bool | None = None
    bateria_pct: int | None = None
    camera_ok: bool | None = None
    outros_defeitos: tuple[str, ...] | None = None
    peca_trocada: bool | None = None
    @property
    def completa(self) -> bool: ...   # tela, traseira, carcaca e bateria informados

@dataclass(frozen=True, slots=True)
class EstimativaTroca:
    valor: Dinheiro
    completa: bool                    # False = "ate R$ X" (o que falta conta como sem detalhe)
    descontos_aplicados: tuple[tuple[str, Dinheiro], ...]

def estimar_troca(
    tabela: TabelaTroca, modelo: ModeloAparelho, capacidade: Capacidade, condicao: CondicaoParcial
) -> EstimativaTroca | AvaliacaoNaLoja:
    """Mesma precedencia de avaliar_troca. Com a condicao completa, o valor e IGUAL ao de
    avaliar_troca (propriedade testada)."""

# backend/app/domain/repeticao.py (T2, novo)
class AssuntoPergunta(StrEnum):
    CAPACIDADE = "capacidade"; COR = "cor"; ORCAMENTO = "orcamento"; DATA = "data"
    PAGAMENTO = "pagamento"; PARCELAS = "parcelas"; TROCA = "troca"
    ESTADO_USADO = "estado_usado"; RETIRADA = "retirada"

def assuntos_da_resposta(texto: str) -> tuple[AssuntoPergunta, ...]:
    """Assuntos das frases terminadas em '?' (sem repetir, na ordem)."""
def respondeu(assunto: AssuntoPergunta, falas: Sequence[str]) -> bool:
    """A fala do cliente traz o dado do assunto ("128", "256gb", "1 tera"; nome de cor ou
    "tanto faz"; valor em R$/mil; os regex de evidencia.fala_cita para data, pagamento,
    parcelas e troca; tela/bateria/arranhado para o estado; dia/hora para a retirada)."""
def ignoradas(
    anteriores: Sequence[AssuntoPergunta], falas: Sequence[str]
) -> tuple[AssuntoPergunta, ...]:
    """Perguntados na ultima resposta da IA e nao respondidos nas falas deste turno."""
def padrao(assunto: AssuntoPergunta) -> str:
    """Instrucao do padrao (texto da nota do turno), ex.: CAPACIDADE -> 'nao pergunte a
    capacidade; chame consultar_preco sem capacidade e envie a faixa a partir de'."""

# backend/app/application/agente/estado.py (T2): campos novos, estado antigo le com o padrao
perguntas_anteriores: tuple[str, ...] = ()
"""AssuntoPergunta.value das perguntas da ultima resposta enviada (substituido a cada resposta)."""
capacidade_ignorada: bool = False
"""O cliente ignorou a pergunta da capacidade: libera a faixa 'a partir de' (T3 le, T5 grava).
Volta a False quando a capacidade entra na ficha."""
```

**Saídas novas das ferramentas:**
- `consultar_preco` aceita `parcelas` (int, opcional). Com valor, o `texto_pronto` traz aquele número e não o máximo: "10x de até R$ X". A saída ganha `parcelamento.limitada_ao_maximo`.
- `registrar_usado` com modelo e capacidade na tabela ganha:
  ```json
  "estimativa_troca": {"tipo": "ate" | "estimado", "valor": "R$ 1.620,00",
                       "diferenca": {"pix": "...", "parcelas": 12, "valor_parcela": "..."} | null,
                       "texto_pronto": "..."}
  ```
  A `diferenca` só vem com o preço do aparelho conhecido: SKU confirmado, ou produto definido com preço único. O `texto_pronto` traz o aviso de pré-análise e a próxima pergunta do estado, quando falta alguma.

**Estado e compatibilidade:**
- os dois campos novos do estado usam o padrão ao ler fichas antigas;
- `PagamentoInformado.bandeira` continua no JSON e no acordo. Ele só deixa de ser exigido e de ser perguntado. `Pendencia.PAGAMENTO_BANDEIRA` fica no enum, para não quebrar leituras, mas `pendencias` nunca a devolve.

## Dados e migrations
Nenhuma migration: tudo vive no JSON de `fichas.dados` (estado do atendimento). O painel e o acordo já tratam `bandeira` nula (`acordo._bandeira` devolve "").

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| 10x sem bandeira nem data: valor pela maior taxa, sem pergunta de bandeira | `tests/unit/domain/test_pagamento.py::test_maior_taxa_entre_bandeiras`, `::test_credito_sem_bandeira_usa_maior_taxa`, `::test_parcela_ate_numero_pedido`, `::test_parcela_ate_acima_do_maximo_limita`; `tests/unit/agente/ferramentas/test_preco.py::test_parcelas_pedidas_sem_bandeira` | unit |
| Usado com modelo e capacidade: "até R$ X" menos os descontos já contados, mais a pergunta do estado | `tests/unit/domain/test_troca.py::test_estimativa_parcial_desconta_o_contado`, `::test_estimativa_sem_estado_e_valor_sem_detalhes`; `tests/unit/agente/ferramentas/test_estimativa_troca.py::test_estimativa_ate_com_modelo_e_capacidade` | unit |
| Estado completo: estimativa pela tabela, sem data, pagamento nem bandeira | `test_troca.py::test_estimativa_completa_igual_avaliar_troca` (Hypothesis); `test_estimativa_troca.py::test_estimativa_completa_sem_data_nem_pagamento` | unit |
| Diferença no Pix e no cartão, nunca negativa | `test_estimativa_troca.py::test_diferenca_com_preco_conhecido`, `::test_troca_maior_que_o_aparelho_diferenca_zero`; `tests/unit/agente/turno/test_preco_pedido.py::test_garante_estimativa_da_troca_no_texto` | unit |
| Usado fora da tabela: avaliação na loja, sem valor | `test_estimativa_troca.py::test_fora_da_tabela_sem_estimativa` (já existe o comportamento; o teste fixa a ausência de `estimativa_troca`) | unit |
| Proposta final sem bandeira: ficha de confirmação com "até" | `tests/unit/domain/test_ficha.py::test_bandeira_nao_e_pendencia`; `tests/unit/application/agente/test_proposta.py::test_proposta_sem_bandeira_usa_maior_taxa` | unit |
| Sem data: estimativa sai; a ficha final pede a data | `test_estimativa_troca.py::test_estimativa_completa_sem_data_nem_pagamento`; `test_ficha.py::test_data_continua_pendencia` | unit |
| Pergunta ignorada não se repete; padrão do assunto | `tests/unit/domain/test_repeticao.py` (assuntos, respondeu, ignoradas, padrão); `tests/unit/agente/turno/test_repeticao.py::test_nota_proibe_repetir_e_da_o_padrao`, `::test_saida_tira_a_pergunta_repetida`, `::test_respondida_depois_nao_conta`; `tests/unit/application/agente/test_processar_repeticao.py` (turno inteiro com `FakeLLM`: "passa a visão" → faixa, sem a pergunta da capacidade) | unit |
| Personas 2, 14 e 22: valor até a 2ª resposta, sem pergunta repetida | `backend/evals/roteiro_power/{giria_troca,parcelamento,tudo_na_primeira}.py` com checagens `valor_ate_2a_resposta` e `sem_pergunta_repetida`; `tests/unit/evals/test_roteiro_m22.py` (novo); CI roda o roteiro fake | eval fake |
| Teto de US$ 0,70 no deploy e no teste de perfil | `tests/unit/evals/test_roteiro_cli.py::test_teto_padrao_0_70`; `tests/unit/domain/test_perfil_atendimento.py::test_teto_teste_0_70`; `tests/unit/test_deploy_ps1.py` (o teste existente do script, com o padrão novo) | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio: maior taxa sem bandeira, `parcela_ate` e estimativa da troca | 1 | — | `backend/app/domain/pagamento.py`, `backend/app/domain/troca.py`, `tests/unit/domain/test_pagamento.py`, `tests/unit/domain/test_troca.py` | #235 |
| T2 | Domínio da repetição e campos novos do estado | 1 | — | `backend/app/domain/repeticao.py` (novo), `backend/app/application/agente/estado.py`, `tests/unit/domain/test_repeticao.py` (novo), `tests/unit/application/agente/test_estado.py` | #236 |
| T3 | Bandeira fora da conversa e parcela pedida | 2 | T1, T2 | `backend/app/domain/ficha.py`, `backend/app/application/agente/{conversao,proposta}.py`, `ferramentas/{preco,compra,_comum}.py`, `tests/unit/domain/test_ficha.py`, `tests/unit/agente/ferramentas/test_preco.py`, os testes de `registrar_compra` (`test_pacote.py`, `test_sem_campo_vazio.py`), proposta e conversão, e os snapshots de `tests/unit/agente/snapshots/` que mudarem | #237 |
| T4 | Estimativa da troca e diferença na hora | 2 | T1 | `ferramentas/usado.py`, `turno/preco_pedido.py`, `tests/unit/agente/ferramentas/test_estimativa_troca.py` (novo), `tests/unit/agente/turno/test_preco_pedido.py`, `tests/unit/application/agente/test_processar_preco_pedido.py` | #238 |
| T5 | Nenhuma pergunta repetida no turno | 2 | T2 | `turno/repeticao.py` (novo), `turno/__init__.py`, `turno/aprovacao.py`, `processar_conversa.py`, `ferramentas/recomendacao.py`, `tests/unit/agente/turno/test_repeticao.py` (novo), `tests/unit/application/agente/test_processar_repeticao.py` (novo), `tests/unit/agente/ferramentas/test_recomendacao.py` e os testes da aprovação | #239 |
| T6 | Prompt, roteiro da Power com 3 casos e teto de US$ 0,70 | 3 | T3, T4, T5 | `backend/app/application/agente/prompt.py`, `tests/unit/agente/test_prompt.py`, `tests/unit/agente/snapshots/sistema_loja_demo.txt`, `backend/evals/roteiro_power/` (casos novos, `__init__`, checagens em `_comum.py`, `MOTIVO_POR_CASO` se preciso), `backend/evals/roteiro.py`, `backend/app/domain/perfil_atendimento.py` (só `TETO_TESTE_US`), `backend/scripts/perfil_atendimento.py` (só a ajuda), `infra/prod/deploy.ps1`, `tests/unit/evals/`, `CLAUDE.md` (§1.6 e tabela §5) | #240 |

Ondas: **1** = T1 e T2 (contratos) · **2** = T3, T4 e T5 · **3** = T6.

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova);
- migrations, `openapi.json` e cliente TS: ninguém;
- `turno/__init__.py`: T5, na onda 2;
- `estado.py`: T2, na onda 1;
- snapshots de `tests/unit/agente/snapshots/`: T3 na onda 2, T6 na onda 3.

Detalhes por tarefa:
- **T1:**
  - `maior_taxa` considera as 5 bandeiras: valor próprio ou, ausente, a referência Mastercard;
  - `calcular_pagamento` com bandeira `None` usa `maior_taxa`. Com bandeira, o comportamento atual fica idêntico (os testes atuais não mudam);
  - `simular_opcoes` passa a ter `bandeira: Bandeira | None = None`;
  - `estimar_troca` reaproveita `_problemas_relatados` com uma visão parcial: só aplica o desconto do que foi informado como problema. Bateria `None` não desconta;
  - Hypothesis: com a condição completa, `estimar_troca` dá o mesmo valor de `avaliar_troca`.
- **T2:**
  - `assuntos_da_resposta` reconhece as frases típicas de cada assunto:
    - "qual capacidade", "quantos GB", "128 ou 256";
    - "qual cor", "prefere o preto";
    - "quanto pretende investir", "orçamento";
    - as frases de `evidencia._NA_PERGUNTA` para data, pagamento e troca;
    - "tela", "bateria", "arranhado" para o estado do usado;
    - "que horas", "retirar" para a retirada;
  - `respondeu` aceita a negativa e o "tanto faz" como resposta;
  - os dois campos novos do estado entram na (de)serialização com o padrão.
- **T3:**
  - `pendencias` não devolve mais `PAGAMENTO_BANDEIRA`;
  - `conversao._forma` monta débito e crédito sem bandeira (`None`);
  - `proposta` diz "até" nas parcelas sem bandeira, e a forma escolhida sai sem a bandeira;
  - `registrar_compra` continua aceitando a bandeira dita espontaneamente, mas nunca a pede: sai de `_PERGUNTAS` e de `nao_registrado`;
  - `consultar_preco`:
    - ganha `parcelas` e usa `parcela_ate`;
    - `_maior_parcelamento` passa a usar a maior taxa, e não mais a Mastercard;
    - a faixa é liberada também com `estado.capacidade_ignorada`;
    - a faixa não pergunta a cor (a cor só entra no fechamento).
- **T4:**
  - `registrar_usado`, com modelo e capacidade na tabela, calcula `estimar_troca`, a partir da ficha convertida em `CondicaoParcial`;
  - com o preço do aparelho conhecido, calcula também a diferença: Pix pela regra da loja e `parcela_ate` sobre a diferença;
  - monta o `texto_pronto`, em versão leve e formal, como em `consultar_preco`;
  - o gancho `preco_pedido` passa a agir também quando o turno teve `registrar_usado` com `estimativa_troca` e o texto da IA não traz o valor.
- **T5:**
  - **gancho de entrada `repeticao`:** calcula `ignoradas(estado.perguntas_anteriores, ctx.textos)`. Para cada assunto ignorado, a nota do turno diz "não pergunte X" e traz o `padrao(X)`. Com a capacidade ignorada, grava `capacidade_ignorada=True`;
  - **gancho de saída `repeticao`:** roda antes de `validacao_saida`. Tira do texto a frase-pergunta cujo assunto está entre os ignorados. Se o texto ficar vazio, mantém o original e registra o evento `pergunta_repetida`;
  - **`_marcar_perguntas`:** grava `perguntas_anteriores` com `assuntos_da_resposta`;
  - **`recomendar_aparelho`:** sem orçamento, devolve os 3 iPhones mais em conta do estoque, com preço e `texto_pronto`;
  - **`aprovacao`:** não elogia a cor quando o cliente não citou a cor (ou disse "tanto faz").
- **T6:**
  - prompt:
    - a troca tem estimativa antes da ficha completa;
    - a bandeira nunca é perguntada;
    - pergunta ignorada não se repete;
  - roteiro:
    - os casos `giria_troca` (persona 2), `parcelamento` (persona 14) e `tudo_na_primeira` (persona 22), com as checagens de valor até a 2ª resposta e sem pergunta repetida;
    - o roteiro fica com 21 casos;
  - teto de US$ 0,70:
    - `TETO_PADRAO_US`, `TETO_TESTE_US` e `-TetoUS`;
    - o texto da ajuda e o CLAUDE.md §1.6 e §5;
    - conferir que a estimativa de custo com 21 casos fica abaixo do teto.

## Riscos e decisões
- **"Até R$ X" com o estado parcial pode prometer mais do que o aparelho vale.** Mitigação: o texto diz "até" e "pré-análise, confirmada na loja", e o que o cliente contou já desconta.
- **Falso positivo do reconhecimento de assunto** ("qual cor você prefere?" é cor, mas "a cor preta tá linda, né?" não deve contar). Mitigação: só frases com "?" contam, e o gancho de saída só remove; ele nunca escreve frase nova. Erro de reconhecimento custa no máximo uma pergunta a menos.
- **O gancho de saída pode tirar a única pergunta da resposta.** Isso é aceitável: o PRD prefere avançar a repetir. Se o texto ficar vazio, o original fica.
- **Decisão:** a nota do turno vem antes (o modelo segue o padrão) e o gancho de saída vem depois (garantia). Motivo: o padrão precisa de dado de ferramenta (faixa, sugestões) que só o modelo consegue pedir no turno; o gancho sozinho só conseguiria apagar.
- **Decisão:** `Pendencia.PAGAMENTO_BANDEIRA` fica no enum, mas não é devolvida. Motivo: estados e testes antigos citam o valor, e a numeração não é contrato.
- **Decisão:** a diferença usa o Pix da regra da loja e `parcela_ate` sobre a diferença, a mesma conta da proposta. Motivo: a estimativa e a proposta final batem quando nada muda.
- **Custo:** com 21 casos (22 conversas), a estimativa da CLI ficou em US$ 0,555 com `gpt-5.4-mini`, `gpt-4.1-mini` e `gpt-6-luna`, abaixo do teto de US$ 0,70.

## Fora do escopo técnico
- Mudar `liberar_preco_aparelho` (produto definido ou 2º pedido).
- Catálogo (cores duplicadas, opções por mensagem, equivalências) e cadastro da loja: spec C.
- Painel: nada muda. A bandeira some sozinha do resumo quando não for dita.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-05 | Rascunho inicial |
| 2026-12-05 | Decisões da implementação das ondas 1 e 2 (ver abaixo) |
| 2026-12-05 | Decisões da implementação da onda 3 |

## Decisões da implementação
- **#235:**
  - `simular_opcoes` passa a ter `bandeira=None` por padrão, ou seja, a maior taxa. O teste antigo do 12x passa a Mastercard explicitamente;
  - `parcela_ate` com parcelas < 1 levanta `ParcelasInvalidas`;
  - `parcela_ate` devolve None também quando o número não tem taxa cadastrada;
  - `CondicaoParcial` valida a bateria entre 0 e 100;
  - em `CondicaoParcial`, câmera, outros defeitos e peça trocada em `None` contam como sem problema;
  - `proposta._bandeira` passou a aceitar `None` (ajuste de tipo, fora da posse).
- **#236:**
  - **desempate entre assuntos na mesma frase:** com o estado do usado, sai a troca; com a retirada, sai a data; com o orçamento, sai o pagamento;
  - `respondeu` aceita "tanto faz", "qualquer", "não sei" e as falas iniciadas por "não", "nenhum" ou "nada". Por isso "não entendi" libera a pergunta de novo, para a IA reformular.
- **#237:**
  - **acima do máximo de parcelas:** o texto diz "até 18x de R$ X (em 24x não é possível)";
  - **parcela "até" na ficha de confirmação e no fechamento:** sai pelo `acordo._valor_na_forma`, com "12x de até R$ X no cartão (total até R$ Y)". O ajuste foi feito fora da posse, porque sem ele o critério não fechava;
  - **com a bandeira dita espontaneamente:** a proposta final usa a taxa exata dela, sem o "até".
- **#238:**
  - **campos extras em `estimativa_troca`:** a `diferenca` traz também `aparelho` e `troca_cobre_o_aparelho`;
  - **quando a troca cobre o aparelho:** o Pix fica em R$ 0,00 e as parcelas em `null`;
  - **diferença nula:** quando não há preço conhecido, configuração de preço ou estoque;
  - **evento novo:** `estimativa_troca_acrescentada`. O gancho age sem exigir pedido de preço;
  - **preço e estimativa no mesmo turno:** saem juntos, e fica uma pergunta só;
  - **checagem do eval:** `evals/checagens.py::sem_valor_antes_da_proposta` passou a aceitar os valores da estimativa. O ajuste foi feito fora da posse.
- **#239:**
  - **ordem dos ganchos:** `repeticao.antes` é o último de entrada; `repeticao.depois` fica entre `apresentacao` e `retorno`;
  - **como o gancho de saída corta:** frase inteira, pelo separador de frase;
  - **elogio da cor:** só se o cliente falou de cor no turno;
  - **`recomendar_aparelho` sem orçamento:** só sugere os 3 iPhones mais em conta (o mais barato de cada modelo, respeitando a condição) com o orçamento ignorado, isto é, `orcamento` em `perguntas_anteriores`. Fora disso, continua `precisa_orcamento`;
  - **roteiros fake `formal` e `gerente_falso`:** as respostas roteirizadas deixaram de repetir a pergunta ignorada. O ajuste foi feito fora da posse.
- **Risco aceito:** cada `registrar_usado` com estimativa traz o aviso de pré-análise de novo. O gancho só acrescenta o texto quando a IA não cita o valor. A T6 orienta no prompt a IA a citar o valor ela mesma.
- **#240:**
  - **onde mora o texto do prompt:** em `templates/sistema_base.md`, alterado fora da posse; `prompt.py` só perdeu a instrução da bandeira. O rótulo `PAGAMENTO_BANDEIRA` fica em `ROTULOS_PENDENCIA`, porque o teste de cobertura dos rótulos o exige;
  - **tamanho do prompt:** cresceu cerca de 130 palavras. Os testes de tamanho ganham `EXTRA_M22_PALAVRAS = 130` e `EXTRA_M22_CARACTERES = 800`, no padrão do `EXTRA_M21_*`;
  - **`MOTIVO_POR_CASO`:** ganha os 3 casos novos;
  - **checagens novas do roteiro:** `valor_ate_2a_resposta` e `sem_pergunta_repetida`, mais `estimativa_dita_como_pre_analise` (`giria_troca`) e `parcela_pedida_sem_perguntar_bandeira` (`parcelamento`);
  - **controle negativo de `sem_pergunta_repetida`:** só com transcrições sintéticas, porque o gancho de saída já corta a repetição no roteiro fake.
