# Tech-spec 017 — Fala natural: menos frase colada pelo código, cores certas e lista no lugar

- **Status:** aprovado em 2026-12-08
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M29 — Fala natural` (2 ondas, 3 issues)
- **Branch:** `milestone/m29-fala-natural`

## Resumo da solução
1. **Cores (T1):** domínio novo de preferência de cor (`domain/cores.py`): detecta na fala do cliente as cores pedidas e as recusadas ("nada de preto", "sem preto", "não quero preto") e dá a família em português de cada cor do cadastro (Pink → rosa, Black → preto; nome próprio sem família fica como está). O gancho de entrada `registro` grava `estado.cores_recusadas` (sai quando o cliente pede a cor de novo). `consultar_estoque` aceita `cores` (lista), tira as recusadas, devolve a cor em português e um `rotulo` completo por opção, e só manda avisar da bateria sem dado do sku ainda não avisado (`estado.bateria_avisada`).
2. **Sem frase colada de estilo (T2):** saem os ganchos `aprovacao` e `apresentacao`, o `perguntas.depois` e a correção `escolha_sem_opcoes` do `validar_saida`. A troca por frase fixa (termo proibido, falha técnica, Pix) passa a **apagar** a frase; a frase fixa só entra se o texto ficar vazio. O prompt assume elogio, apresentação, ordem explicação → lista → pergunta e o aviso de bateria só quando a ferramenta pedir. Os ganchos que ficam e mexem no texto (`troca_presumida`, `repeticao.depois`, `retorno`) passam a gravar `saida_corrigida`.
3. **Reescrita antes da frase pronta (T3):** `preco_pedido` e `pergunta_final` ganham um verificador puro (`falta`) que diz o que faltou. No laço do `ProcessarConversa`, se o texto final da IA falha num verificador e ainda não houve reescrita na rodada, o código devolve o rascunho à IA com uma nota ("faltou dizer o valor R$ X", "termine com uma pergunta sobre <pendência>") e chama o LLM mais uma vez. A segunda versão passa pelos ganchos de hoje: se ainda faltar, eles colam a frase pronta (fallback). `uma_pergunta` e `sem_repeticao` também passam a gravar `saida_corrigida`.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `cores_da_fala`, `familia_da_cor`, `cor_ao_cliente`; sai `elogio.py` | `backend/app/domain/cores.py` (novo), `domain/elogio.py` (removido) |
| application | estado (`cores_recusadas`, `bateria_avisada`); `registro` grava recusa; laço com reescrita; `Verificador` | `agente/estado.py`, `turno/registro.py`, `processar_conversa.py`, `turno/tipos.py`, `turno/__init__.py`, `turno/preco_pedido.py`, `turno/pergunta_final.py` |
| agente / prompt | `consultar_estoque` (`cores`, recusadas, PT, `rotulo`, bateria uma vez); sai a lista colada; frase proibida apagada; regras de estilo no prompt | `ferramentas/estoque.py`, `texto_resposta.py`, `turno/validacao_saida.py`, `turno/perguntas.py`, `prompt.py`, `templates/sistema_base.md` |
| adapters / infra / frontend | — (estado é JSON com padrão: sem migration) | — |

## Contratos
```python
# backend/app/domain/cores.py (T1)
def familia_da_cor(cor: str) -> str | None:
    """Família em português de uma cor do cadastro ou da fala: 'Pink'/'rosa' -> 'rosa',
    'Black'/'Space Black'/'preta' -> 'preto', 'Sierra Blue' -> 'azul'; None se não tem família
    ('Desert Titanium', 'Ultramarine'). Usa os apelidos de `domain/catalogo`."""

def cor_ao_cliente(cor: str) -> str:
    """O nome que o cliente lê: a família quando o nome do cadastro é a cor comum
    ('Pink' -> 'rosa', 'Black' -> 'preto', 'Blue' -> 'azul'); nome próprio fica igual
    ('Desert Titanium', 'Sierra Blue')."""

@dataclass(frozen=True, slots=True)
class CoresDaFala:
    pedidas: tuple[str, ...]   # famílias ("rosa", "azul")
    recusadas: tuple[str, ...]  # famílias ("preto",)

def cores_da_fala(fala: str) -> CoresDaFala:
    """'tem rosa ou azul?' -> pedidas (rosa, azul); 'nada de preto', 'sem preto', 'não quero
    preto', 'menos preto', 'preto não' -> recusadas (preto). 'tanto faz' -> vazio."""
```
```python
# backend/app/application/agente/estado.py (T1) — campos novos, com padrão (JSON antigo lê)
cores_recusadas: tuple[str, ...] = ()   # famílias; sai a que o cliente voltar a pedir
bateria_avisada: tuple[str, ...] = ()   # skus seminovos sem bateria já avisados
```
- `consultar_estoque` (T1): parâmetro novo `cores: list[str] | null` (o `cor` continua para uma cor só). Item ou cor cuja família está em `estado.cores_recusadas` não entra em opções, cores nem `outras`; se todas as unidades forem da cor recusada, devolve `so_cor_recusada: true` com uma instrução (diga que naquele modelo só tem essa cor e pergunte se aceita ou ofereça outro modelo). Cada opção devolve `cor` por `cor_ao_cliente` e `rotulo` = `"<modelo> <capacidade> <cor> (<condição>[, bateria N%])"`. `instrucao_bateria` / aviso dos sem dado só para sku fora de `bateria_avisada`; os skus avisados entram em `bateria_avisada`.
- Verificador (T3):
```python
# turno/tipos.py
class Verificador(Protocol):
    async def __call__(
        self, ctx: ContextoTurno, estado: EstadoAtendimento, texto: str,
        resultados: Sequence[dict[str, Any]],
    ) -> str | None:
        """A nota do que faltou, para a IA reescrever; None se o texto está certo."""
# GanchosTurno.verificadores: tuple[Verificador, ...] = ()  (padrão: preco_pedido.falta, pergunta_final.falta)
```
- Reescrita no laço (T3): só quando não há mensagem pronta; no máximo uma por rodada; conta no `max_iteracoes`. O rascunho (`assistant`) e a nota (`user`, prefixo `[Sistema]`) vão só para o histórico em memória da rodada, nunca para a transcrição. A reescrita pode chamar ferramentas (os resultados entram na transcrição como hoje). Falha do LLM na reescrita → segue com o rascunho pelos ganchos (fallback). Eventos: `reescrita_pedida` (`{"faltas": ["preco_pedido", "pergunta_final"]}`, o nome do módulo do verificador). Só reescreve se sobrar iteração. No eval, `montar_ambiente(reescrita=None)` desliga os verificadores com `FakeLLM` (o roteiro fake não tem a 2ª versão) e liga com a LLM real; `conversar.py` desliga só com o `EcoLLM` (`reescrita=not isinstance(llm, EcoLLM)`).
- Eventos (`saida_corrigida`, `{"tipo": ...}`): T2 `troca_presumida`, `pergunta_repetida`, `frase_repetida`, `frase_retorno`; T3 `uma_pergunta`, `linha_repetida`, `preco_acrescentado`. `pergunta_acrescentada` continua.

## Dados e migrations
Nenhuma. O estado é JSON; os campos novos têm padrão vazio (`de_json` lê o antigo).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Caso de 2026-12-08: "nada de preto" e "tem rosa ou azul?" → busca rosa e azul, sem preto | `tests/unit/domain/test_cores.py::test_cores_da_fala_caso_2026_12_08` e `tests/unit/application/agente/test_estoque_cores.py::test_rosa_ou_azul_sem_preto_caso_2026_12_08` | unit |
| Cor recusada vale a conversa toda; volta quando pedida | `test_estoque_cores.py::test_recusada_em_outro_modelo` e `tests/unit/agente/turno/test_registro.py::test_recusa_sai_quando_pede_de_novo` | unit |
| Pink/Black/Blue em português; Desert Titanium igual | `test_cores.py::test_cor_ao_cliente` | unit |
| Todas as unidades da cor recusada | `test_estoque_cores.py::test_so_cor_recusada` | unit |
| Rótulo completo por opção | `test_estoque_cores.py::test_rotulo_completo` | unit |
| Bateria sem dado avisada uma vez por aparelho (caso de 2026-12-08) | `tests/unit/application/agente/test_estoque_bateria.py::test_aviso_uma_vez_por_sku_caso_2026_12_08` | unit |
| Sem elogio, apresentação, lista ou FAQ colados | `tests/unit/agente/turno/test_ganchos.py` (ordem sem os ganchos) e `test_perguntas.py::test_depois_nao_existe`; `test_validar_saida.py::test_nao_cola_lista_caso_2026_12_08` | unit |
| Prompt: elogio uma vez/variado/sem notícia ruim/cor pedida; apresentação; explicação → lista → pergunta; bateria só com a instrução | `tests/unit/agente/test_prompt_metodo.py::test_estilo_fica_com_a_ia` | unit |
| Frase proibida apagada (caso de 2026-12-08); frase fixa só se vazio | `test_validar_saida.py::test_apaga_frase_proibida_caso_2026_12_08` e `::test_frase_fixa_so_se_vazio` (termo, falha, Pix) | unit |
| Reescrita: faltou preço/pergunta → nova chamada com a nota; certa → sai sem colar; errada → fallback | `tests/unit/application/agente/test_processar_reescrita.py` (`test_reescreve_preco`, `test_reescreve_pergunta`, `test_uma_vez_so`, `test_fallback_cola`, `test_falha_llm_usa_rascunho`, `test_rascunho_fora_da_transcricao`, `test_mensagem_pronta_nao_reescreve`) | unit |
| Verificadores puros | `test_preco_pedido.py::test_falta_*` e `test_pergunta_final.py::test_falta_*` | unit |
| Todo gancho que mexe grava evento | `test_troca_presumida.py`, `test_repeticao.py`, `test_retorno.py` (T2), `test_processar_reescrita.py::test_eventos_do_laco` (T3) | unit |
| Roteiro da Power (fake) continua passando | `uv run python -m evals.roteiro --modo fake` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Cores pedidas e recusadas, cor em português, rótulo completo e aviso de bateria uma vez por aparelho | 1 | — | `domain/cores.py` (novo), `domain/catalogo.py`, `agente/estado.py`, `turno/registro.py`, `ferramentas/estoque.py`, `tests/unit/domain/test_cores.py` (novo), `tests/unit/application/agente/test_estoque_cores.py` (novo), `test_estoque_bateria.py`, `test_estoque_catalogo.py`, `test_estado.py`, `tests/unit/agente/turno/test_registro.py` | #318 |
| T2 | Sai o que o código cola de estilo (elogio, apresentação, lista, FAQ), frase proibida apagada, prompt e eventos dos ganchos que ficam | 1 | — | `turno/__init__.py`, `turno/aprovacao.py` (removido), `turno/apresentacao.py` (removido), `domain/elogio.py` (removido), `turno/perguntas.py`, `turno/validacao_saida.py`, `texto_resposta.py`, `turno/troca_presumida.py`, `turno/repeticao.py`, `turno/retorno.py`, `prompt.py`, `templates/sistema_base.md`, `evals/` (roteiros fake), testes desses módulos (`test_aprovacao.py`, `test_apresentacao.py`, `test_elogio.py` removidos) | #319 |
| T3 | Reescrita pela IA antes da frase pronta (preço e pergunta) e eventos do laço | 2 | T2 | `processar_conversa.py`, `turno/tipos.py`, `turno/__init__.py`, `turno/preco_pedido.py`, `turno/pergunta_final.py`, `tests/unit/application/agente/test_processar_reescrita.py` (novo), `apoio_processar.py`, `test_preco_pedido.py`, `test_pergunta_final.py`, `test_ganchos.py` | #320 |

T1 e T2 não dividem arquivo. Se a mudança de T1 (cor em português, `rotulo`) quebrar o roteiro fake, T1 avisa no relatório e o orquestrador ajusta na integração (`evals/` é de T2).

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json` + cliente TS: nenhum · `turno/__init__.py`: T2 (onda 1), T3 (onda 2).

## Riscos e decisões
- Sem o código colando, a IA pode esquecer elogio, apresentação ou a lista → o roteiro real (juiz) mostra; o roteiro só avisa. Decisão do dono (2026-12-08): estilo fica com a IA.
- `pergunta_final` acrescentava "Qual capacidade prefere?" contando com a lista colada → depois da T2 o fallback sai sem as opções; com a reescrita (T3) a IA escreve a pergunta com as opções. Aceito: é o caminho de exceção da exceção.
- Reescrita custa uma chamada extra só nos turnos com falha → o evento `reescrita_pedida` e o uso por rodada mostram a frequência e o custo.
- Rascunho fora da transcrição: a próxima rodada não vê a versão rejeitada (evita a IA copiá-la). A ordem `user`/`assistant` da transcrição continua válida porque o par fica só na memória.
- Recusa de cor detectada por regras simples (`cores_da_fala`) → o código decide, sem depender da IA passar parâmetro. Falso positivo de "sem" ("sem capinha preta") é raro; o cliente pedir a cor de novo desfaz.
- `cor` exibida em português: a IA devolve "rosa" na próxima busca e `chave_cor` já reconhece os apelidos.
- A conversa da IA muda (prompt, ferramenta e ganchos), então o CD roda o roteiro real da Power no deploy (§1.6, teto de US$ 0,70).

## Fora do escopo técnico
- Mudar o texto pronto de `preco_pedido`, `pergunta_final` e `retorno`.
- Tradução de nomes próprios de cor.
- Tela nova para os eventos (Raio-X e simulador já mostram eventos).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
| 2026-12-08 | Implementação (M29): `e_mensagem_pronta` foi para `texto_resposta`; `repeticao.depois` mantém os eventos antigos além do `saida_corrigida`; checagem `apresentacao_na_1a_resposta` do eval fica "não aplicável" quando a 1ª resposta é a ficha pronta; `reescrita_pedida` usa o nome do módulo; reescrita desligada no eval fake |
| 2026-12-08 | Implementada no M29 (#318, #319, #320) |
| 2026-12-08 | Pós-revisão do PR #321 (#322–#329): rascunho entregue quando a reescrita esgota as voltas; `saida_corrigida` de `_limpar` só da versão que sai; instrução de `so_cor_recusada` no plural; prompt diz que o sistema não cola elogio, apresentação nem lista; `cores_da_fala` aceita a recusa na 3ª pessoa, continua a recusa depois de "nem" e ignora cor de acessório (`_ACESSORIOS`) |
