# Tech-spec 052 — Próximo passo único (etapa 1)

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-389](https://otochpower.atlassian.net/browse/EQ-389))
- **Branch:** `task/052-proximo-passo-unico`

## Resumo da solução
- Uma função pura do domínio, `decidir(situacao) -> Objetivo`, escolhe **um** passo por turno. Ela recebe a ficha e os sinais do turno, e uma ordem de prioridade fixa e testada resolve qualquer disputa.
- Ganchos e ferramentas deixam de escrever ordens de pergunta ou de tamanho. Quando sabem algo relevante para o próximo passo, devolvem um `Candidato` tipado (dado, não texto).
- O turno chama o decisor duas vezes:
  - antes do LLM, para montar o bloco "OBJETIVO DO TURNO" na mensagem de estado, no lugar de "PRÓXIMA PERGUNTA";
  - depois de cada ferramenta, para pôr o objetivo recalculado no resultado que volta ao LLM.
- O verificador do objetivo substitui o `pergunta_final` e corrige a contagem de perguntas emendadas. Ele só pede reescrita: a colagem da pergunta e o corte da 2ª pergunta saem.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Passo`, `Candidato`, `SituacaoTurno`, `Objetivo`, `decidir`. A tabela única das perguntas-modelo (lê `perguntas.py` da spec 050 e `pergunta_pendente.py`). Perguntas emendadas por "e" contam como duas. | `backend/app/domain/proximo_passo.py` (novo), `backend/app/domain/perguntas_resposta.py` |
| application (turno) | `ResultadoEntrada.candidatos`. Montagem da `SituacaoTurno` e chamada do decisor no turno. Verificador do objetivo. Notas dos ganchos viram fatos. | `turno/tipos.py`, `processar_conversa.py`, `turno/objetivo.py` (novo, sai do `pergunta_final.py`), `turno/uma_pergunta.py`, ganchos `antes` |
| agente / ferramentas | `ResultadoFerramenta.passo`. Sai do retorno toda ordem de pergunta ou de tamanho, e a pergunta deixa de ir colada no `texto_pronto` (ficha e fechamento continuam literais). | `ferramentas/*.py` |
| agente / prompt | Bloco "OBJETIVO DO TURNO" no lugar de "PRÓXIMA PERGUNTA" e das linhas de pendência. `sistema_base.md`: "siga o objetivo, no máximo uma pergunta, a dele". O texto do ritmo consultivo deixa de citar a pergunta pronta da ferramenta. | `prompt.py`, `templates/sistema_base.md` |
| adapters / infra / frontend | nada | — |

## Contratos
Criados na onda 1 (T1). As ondas seguintes só os consomem.

```python
# backend/app/domain/proximo_passo.py
class Passo(StrEnum):
    NOME = "nome"; USO = "uso"; ORCAMENTO = "orcamento"; MARCA = "marca"
    OFERECER_EQUIVALENTE = "oferecer_equivalente"; ACEITA_COR = "aceita_cor"
    MODELO = "modelo"; CAPACIDADE = "capacidade"; CONDICAO = "condicao"; COR = "cor"
    ESCOLHER_OPCAO = "escolher_opcao"; SEGUIR_COM_RECOMENDACAO = "seguir_com_recomendacao"
    DATA = "data"; TROCA = "troca"
    USADO_MODELO = "usado_modelo"; USADO_CAPACIDADE = "usado_capacidade"; USADO_TELA = "usado_tela"
    USADO_TRASEIRA = "usado_traseira"; USADO_CARCACA = "usado_carcaca"; USADO_BATERIA = "usado_bateria"
    CONFIRMAR_LEITURA_IMAGEM = "confirmar_leitura_imagem"; FOTO_NITIDA = "foto_nitida"
    PAGAMENTO_TIPO = "pagamento_tipo"; PAGAMENTO_PARCELAS = "pagamento_parcelas"
    PAGAMENTO_ENTRADA = "pagamento_entrada"
    VALOR_CONCORRENTE = "valor_concorrente"; ACEITA_OFERTA = "aceita_oferta"  # "Fechamos assim?", cor mais barata
    VER_UPGRADE = "ver_upgrade"; FICHA_CORRETA = "ficha_correta"
    ENTREGA = "entrega"; HORARIO_RETIRADA = "horario_retirada"
    DATA_RETORNO = "data_retorno"; INDICAR = "indicar"
    NENHUM = "nenhum"

class MotivoSemPergunta(StrEnum):
    AMEACA = "ameaca"; HANDOFF = "handoff"; ACORDO = "acordo"; DESPEDIDA = "despedida"
    CONTRAPROPOSTA = "contraproposta"; DOCUMENTO = "documento"  # ficha/fechamento literal

@dataclass(frozen=True, slots=True)
class Candidato:
    passo: Passo
    origem: str                      # "estoque", "desconto_pedido"... (rastro e testes)
    detalhe: Mapping[str, str] = {}  # ex.: {"modelo": "iPhone 17 Pro"}, {"opcoes": "manhã, tarde"}
    motivo: MotivoSemPergunta | None = None  # só com passo NENHUM

class ModoResposta(StrEnum):
    NORMAL = "normal"
    FATOS_E_NOME = "fatos_e_nome"   # ritmo direto, 1ª resposta sem nome: responde com fatos, pergunta só o nome
    SO_CUMPRIMENTO = "so_cumprimento"  # ritmo consultivo, 1ª resposta sem nome: cumprimenta e pede o nome

@dataclass(frozen=True, slots=True)
class SituacaoTurno:
    ficha: Ficha
    nome_conhecido: bool             # estado.nome_cliente ou primeiro_nome_do_perfil(...)
    nome_perguntado: bool
    primeira_resposta: bool          # a IA ainda não respondeu nesta conversa
    ritmo: Ritmo                     # da voz da loja; sem perfil = DIRETO
    uso_perguntado: bool
    pular: frozenset[Pendencia]      # assuntos ignorados (repetição)
    formas_aceitas: tuple[str, ...]
    estilo: EstiloTurno | None       # tom/emoji da pergunta-modelo (spec 050)
    candidatos: tuple[Candidato, ...]

@dataclass(frozen=True, slots=True)
class Objetivo:
    passo: Passo
    modo: ModoResposta
    pergunta_modelo: str | None      # no tom do turno; None com NENHUM
    detalhe: Mapping[str, str]
    motivo: MotivoSemPergunta | None
    @property
    def cobra_pergunta(self) -> bool: ...   # passo != NENHUM
    @property
    def proibe_pergunta(self) -> bool: ...  # NENHUM com AMEACA/CONTRAPROPOSTA/HANDOFF/DOCUMENTO

def decidir(s: SituacaoTurno) -> Objetivo: ...
def texto_do_objetivo(o: Objetivo) -> str: ...  # o bloco que o LLM lê (estado e resultado de ferramenta)
```

**Ordem de prioridade do `decidir`** (a primeira regra que vale ganha; tudo testado):
1. Um candidato `NENHUM` (ameaça, handoff, acordo, despedida, contraproposta, documento) → `NENHUM`.
2. Um candidato `VALOR_CONCORRENTE` → ele (exceção do PRD: o nome espera).
3. Nome desconhecido, não perguntado e `primeira_resposta` → `NOME`, com modo `FATOS_E_NOME` (ritmo direto) ou `SO_CUMPRIMENTO` (consultivo). Fora da primeira resposta, o nome que ficou para depois (pela regra 2) vira `NOME` no primeiro turno sem candidato das regras 1, 2 e 4.
4. Candidatos das ferramentas e ganchos deste turno. Vale o **último** que chegou; no mesmo resultado de ferramenta, há um só. Exemplos: oferecer o equivalente, aceitar a cor, a etapa do estoque, aceitar a oferta, ver o upgrade, a ficha correta, a entrega, o horário, a confirmação da leitura da imagem.
5. Ritmo consultivo, uso não perguntado e aparelho ainda não escolhido → `USO`.
6. A primeira pendência da ficha (`pendencias`, sem `pular` nem `NUNCA_PERGUNTADAS`) → o passo equivalente.
7. Sem pendência → `NENHUM`, sem motivo (a IA pode perguntar, e não é cobrada).

Outros contratos:
- `turno/tipos.py`: `ResultadoEntrada.candidatos: tuple[Candidato, ...] = ()`.
- `ferramentas/_comum.py`: `ResultadoFerramenta.passo: Candidato | None = None`, e o mesmo em `_Saida`.
- `domain/perguntas_resposta.py`: `perguntas_da_resposta` passa a dividir uma frase interrogativa em duas quando duas orações interrogativas estão ligadas por " e " ("Como posso te chamar e quer conferir esse modelo?").
- Turno (T2):
  - o objetivo final da rodada vai para o rastro (`objetivo_do_turno`, com passo e origem);
  - o evento novo `objetivo_nao_cumprido` (`{"falta": "sem_pergunta" | "duas_perguntas" | "pergunta_proibida"}`) é gravado quando a reescrita falhou ou não resolveu;
  - o evento `pergunta_acrescentada` deixa de existir;
  - quando o objetivo final é `NOME`, o turno marca `nome_perguntado` (sai do `registro`).

## Dados e migrations
Não há migration. O estado da conversa (JSON) não ganha campo: `nome_perguntado`, `uso_perguntado` e `ultima_resposta_ia` já existem. Estado antigo é lido igual.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Caso 2026-12-17, ritmo direto, sem nome: objetivo `NOME` com `FATOS_E_NOME`; o 17 Pro chega como fato e não há outra ordem de pergunta | `tests/unit/domain/test_proximo_passo.py::test_caso_2026_12_17_direto`; `tests/unit/agente/test_caso_2026_12_17.py` (turno inteiro com `FakeLLM`: estado e resultado da ferramenta sem ordem de pergunta) | unit |
| Mesmo caso no ritmo consultivo: `SO_CUMPRIMENTO` | `test_proximo_passo.py::test_caso_2026_12_17_consultivo` | unit |
| Nome no perfil do WhatsApp: nunca `NOME` | `test_proximo_passo.py::test_nome_do_perfil_nao_pergunta` | unit |
| No máximo um pedido de pergunta: nenhuma nota nem retorno de ferramenta com ordem de pergunta ou de tamanho | `tests/unit/agente/test_sem_ordem_de_forma.py` (varredura: roda cada ferramenta e gancho nos cenários dos testes atuais e procura padrões como "pergunte", "termine com", "numa frase", "meia frase", "duas frases", "siga com a próxima pergunta"; a ficha e o fechamento ficam isentos) | unit |
| Duas perguntas, inclusive emendadas: reescrita; se falhar, sai sem corte e com evento | `tests/unit/domain/test_perguntas_resposta.py::test_emendadas_com_e`; `tests/unit/agente/test_objetivo_verificador.py` | unit |
| Sem a pergunta do objetivo: reescrita; se falhar, sai sem colagem e com evento | `test_objetivo_verificador.py::test_sem_pergunta_nao_cola` | unit |
| Ficha e fechamento literais | os testes atuais de `calcular_proposta` e `fechar_acordo`, mais `test_sem_ordem_de_forma.py` (isenção) | unit |
| Eval real: nada crítico que passava passa a reprovar; caso novo de 2026-12-17 | `evals/passo/casos/real_2026_12_17_t1.json` (e `_t2`, a volta ao 17 Pro depois do nome); rodada real na `main` (base) e na branch, feita pelo orquestrador com o OK já dado no PRD (cerca de US$ 0,75 cada, teto de US$ 1,00) | eval real |
| Bateria rápida e eval fake verdes; testes de frase colada ou corte viram testes do objetivo | CI e `python -m evals.passo --modo fake` | unit / eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Decisor do próximo passo e contratos | 1 | — | `backend/app/domain/proximo_passo.py` (novo), `backend/app/domain/perguntas_resposta.py`, `backend/app/application/agente/turno/tipos.py`, `backend/app/application/agente/ferramentas/_comum.py` (só os campos `passo` e a remoção das frases-pergunta de `_TEXTOS_PENDENCIA`, que passam a vir do decisor), `tests/unit/domain/test_proximo_passo.py`, `tests/unit/domain/test_perguntas_resposta.py` | [EQ-390](https://otochpower.atlassian.net/browse/EQ-390) |
| T2 | Turno: objetivo no estado e nas ferramentas, verificador sem colagem | 2 | T1 | `processar_conversa.py`, `prompt.py`, `templates/sistema_base.md`, `turno/__init__.py`, `turno/pergunta_final.py` (vira `turno/objetivo.py`), `turno/uma_pergunta.py`, `texto_resposta.py` (sai o corte `uma_pergunta` do `_limpar`), `domain/pergunta_pendente.py` (o que sobrar dele passa a ser lido pelo decisor), os testes desses módulos | [EQ-391](https://otochpower.atlassian.net/browse/EQ-391) |
| T3 | Ganchos `antes` e `preco_pedido`: notas viram fatos, candidatos no lugar de ordens | 2 | T1 | `turno/registro.py`, `turno/perguntas.py`, `turno/desconto_pedido.py`, `turno/ameaca.py`, `turno/repeticao.py`, `turno/pedido_atendente.py`, `turno/guarda.py`, `turno/preco_pedido.py` (para de descartar a pergunta da IA ao colar o preço), os testes desses módulos | [EQ-392](https://otochpower.atlassian.net/browse/EQ-392) |
| T4 | Ferramentas de produto: estoque, preço, troca, recomendação, foto | 2 | T1 | `ferramentas/estoque.py`, `ferramentas/preco.py`, `ferramentas/usado.py`, `ferramentas/interesse.py`, `ferramentas/recomendacao.py`, `ferramentas/foto.py`, os testes dessas ferramentas | [EQ-393](https://otochpower.atlassian.net/browse/EQ-393) |
| T5 | Ferramentas de negociação e fechamento | 2 | T1 | `ferramentas/negociacao.py`, `ferramentas/concorrente.py`, `ferramentas/fechamento.py`, `ferramentas/retirada.py`, `ferramentas/compra.py`, `ferramentas/recontato.py`, `ferramentas/cliente.py`, `ferramentas/__init__.py` (a mensagem genérica de erro sem pergunta), os testes dessas ferramentas | [EQ-394](https://otochpower.atlassian.net/browse/EQ-394) |
| T6 | Regressão do caso 2026-12-17, varredura sem ordem de forma e eval | 3 | T2, T3, T4, T5 | `tests/unit/agente/test_caso_2026_12_17.py`, `tests/unit/agente/test_sem_ordem_de_forma.py`, `backend/evals/passo/casos/real_2026_12_17_t1.json`, `real_2026_12_17_t2.json`, `backend/evals/passo/checagens_turno.py` e os casos do eval cujo `roteiro_fake` dependia de frase colada | [EQ-395](https://otochpower.atlassian.net/browse/EQ-395) |

Caminhos de `processar_conversa.py`, `turno/` e `ferramentas/` são relativos a `backend/app/application/agente/`.

**Arquivos compartilhados e dono por onda:** não há `pyproject.toml`/`uv.lock`, migration, `openapi.json` nem cliente TS. `turno/tipos.py` e `ferramentas/_comum.py` são da T1 (onda 1). Na onda 2, ninguém mexe neles.

**Divisão entre as tarefas da onda 2:**
- **T2** liga o decisor no turno e define, com `SituacaoTurno`, como os sinais chegam a ele. T3, T4 e T5 só produzem `Candidato` e fatos.
- **Teste que quebra por mudança de outra tarefa:** fica com o dono do arquivo de teste. Se um teste da T4 depender de texto que a T2 muda, a T4 se ajusta na integração e o orquestrador resolve.

## Riscos e decisões
- **Casos antigos voltarem.** Vários ganchos nasceram de casos reais (regra 8): pergunta repetida, preço sem pergunta, avaliação do usado parada no meio. Mitigação:
  - cada teste de regressão que hoje fixa uma frase colada vira teste do decisor, com o objetivo certo naquele turno;
  - o eval real base contra a branch mostra o que piorou antes do merge.
- **A IA cumpre menos sem a colagem.** É a troca aceita no PRD: a resposta sai como ela escreveu e o evento `objetivo_nao_cumprido` mostra a taxa no Raio-X. Se a taxa for alta, o caminho é melhorar o objetivo e o prompt, não voltar a colar.
- **O objetivo pode mudar no meio do turno, depois de uma ferramenta.**
  - **Decisão:** o objetivo recalculado vai no resultado da ferramenta, e o verificador usa o último.
  - **Motivo:** a oferta do equivalente e as etapas do estoque só se conhecem depois da busca.
- **Candidato como dado, não como texto.**
  - **Decisão:** ferramentas e ganchos continuam dizendo "o que seria o próximo passo", mas como `Candidato` tipado, e só o decisor escolhe.
  - **Motivo:** muitas fontes sabem de algo, mas só uma pode decidir.
- **Pergunta-modelo adaptável.** O decisor usa as versões no tom da loja (spec 050) como modelo. O verificador não confere as palavras, só a quantidade de perguntas. O assunto certo fica para o eval (rubrica) e para o prompt.
- **Onda 2 grande** (4 tarefas em paralelo, com muito teste para ajustar). Cada tarefa tem limite de cerca de 400 linhas de produção; os testes ajustados não contam. Se a T4 passar disso, o estoque vira uma tarefa própria na mesma onda.
- **Eval base.** O orquestrador roda o eval real na `main` antes de lançar a onda 1, e de novo na branch depois da onda 3. O OK do custo foi dado no PRD (2026-12-17).

### Desvios aceitos na execução (2026-12-17)
- **T2 (EQ-391):**
  - o verificador lê o objetivo final por um campo novo, `ContextoTurno.objetivo` (aditivo em `turno/tipos.py`);
  - `objetivo_do_turno` vai só no rastro (`ResumoRodada.eventos`), sem linha na tabela de eventos;
  - o turno também marca `uso_perguntado` quando o objetivo final é `USO`, depois da checagem de descarte;
  - `mensagem_estado` recebe `objetivo` e perdeu `formas` e a lista "Pendências, em ordem" (fica só "NÃO chame calcular_proposta (faltam N itens)");
  - o corte `texto_resposta.uma_pergunta` saiu, e com ele o evento `saida_corrigida` do tipo `uma_pergunta`;
  - onde o objetivo proíbe pergunta, `uma_pergunta.falta` fica calado para não dar nota contraditória.
- **T3 (EQ-392):**
  - a nota da repetição usa um texto local (`_ASSUMIDO` em `turno/repeticao.py`);
  - o `padrao()` do domínio ficou sem uso e saiu na integração;
  - quando o código cola o preço, a pergunta da IA vai para o fim, depois do valor.
- **T4 (EQ-393):**
  - a leitura de imagem devolve `leitura` (o fato) no lugar de `pergunta`;
  - `pedir_marca` não tem mais `texto_pronto` (era só a pergunta);
  - o uso leva `{"motivo": "preco"}` para manter a justificativa.
- **T5 (EQ-394):**
  - `confirmar_pedido` e `fechar_acordo` sem retirada devolvem `ENTREGA` só quando a loja tem motoboy; sem motoboy devolvem `HORARIO_RETIRADA` com `dia` e `funcionamento` (assim a pergunta não oferece uma entrega que a loja não faz);
  - `registrar_retorno` troca `proximo_passo` por `situacao`, um fato;
  - a mensagem genérica de erro virou "Não consegui fazer isso agora.";
  - `ErroFerramenta` e `RecusaDeNegocio` podem levar `passo`;
  - o modelo ambíguo é tratado no catálogo, com o passo `MODELO` e o detalhe `opcoes`.
- **Correção depois do eval real (2026-12-17):** o eval real da branch (35/56, contra 36/54 na `main`) mostrou três regressões do código. Todas foram corrigidas no decisor e no turno:
  - o passo que perde para o nome, o valor do concorrente, o uso ou um "sem pergunta" fica guardado em `estado.passo_adiado` e volta no turno seguinte. É o caso de 17/12: depois do nome, a IA volta ao 17 Pro;
  - no modo `FATOS_E_NOME`, o objetivo leva o fato do equivalente ("o mais próximo que a loja tem é o X");
  - com a ficha completa, o objetivo manda chamar `calcular_proposta` (`MotivoSemPergunta.PROPOSTA`). Com a proposta já apresentada e sem acordo, o passo é `FICHA_CORRETA`;
  - passos de estoque vindos da ficha, com o estoque ainda não consultado, orientam chamar `consultar_estoque` antes.

  Essas orientações de fluxo de negócio (qual ferramenta chamar) estavam no bloco de pendências da `main` e voltaram dentro do objetivo.
- **Depois da 2ª rodada do eval real (40/56):**
  - as opções que a ferramenta sugere (`detalhe.opcoes`, por exemplo os horários da retirada) entram no objetivo com "ofereça todas estas opções", como dizia o erro do `agendar_retirada` na `main`;
  - o estado do caso `real_2026_12_17_t2` ganhou o `passo_adiado` que o 1º turno passou a guardar.
- **Integração:** `passo_da_pendencia` e `candidato_da_ficha` viraram funções públicas de `domain/proximo_passo.py`. Os dois atalhos duplicados nas ferramentas saíram.

## Fora do escopo técnico
- Etapa 2: `preco_pedido` (colagem do preço), `cor_mais_barata`, `troca_presumida`, `repeticao.depois`, `retorno`. Em `preco_pedido` só muda o descarte da pergunta da IA.
- `validacao_saida`, `invariante`, `midia_nao_suportada` e a resposta direta do cartão.
- Telas do painel e o Raio-X. O evento novo aparece no rastro e no simulador como os outros, sem tela nova.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Desvios aceitos na execução das ondas 1 e 2 (seção "Desvios aceitos na execução") |
| 2026-12-17 | Implementada (EQ-390 a EQ-395 e correções do eval real); PR aberto |
