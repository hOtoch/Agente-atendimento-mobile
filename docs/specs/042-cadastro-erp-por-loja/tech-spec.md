# Tech-spec 042 — Cadastro do ERP do jeito de cada loja (servidor e comando)

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-296](https://otochpower.atlassian.net/browse/EQ-296))
- **Branch:** `task/042-cadastro-erp-por-loja`
- **Divisão:** esta spec entrega o servidor (tradução por regras da loja, fila de pendentes, sugestão da IA, alertas
  calculados) e o comando `scripts/cadastro_erp.py` para configurar regras e resolver pendentes na VPS. A **spec seguinte das telas do cadastro do ERP** (número dado ao abrir)
  entrega, com o mesmo PRD, as rotas HTTP, as telas (regras, fila, correção de importados) e os alertas no painel e na tela
  Lojas. Motivo: são 4 fases dependentes (contratos → domínio/banco → sincronização/casos de uso → telas), e o fluxo
  permite 3 ondas por tarefa.

## Resumo da solução
Hoje `mapear_item` (adaptador do Mercado Phone) decide sozinho, com textos fixos, o que é celular, disponível, estado e
capacidade. A decisão passa para o domínio: o adaptador só traduz o item cru num `ItemCadastro` neutro, e a função pura
`traduzir(item, regras)` devolve **aparelho**, **pendente** (com motivos) ou **descarte**, usando as `RegrasCadastroErp`
da loja (tipos de celular, textos de disponibilidade, código de estado/capacidade aprendido, modelos confirmados,
correções por item, itens ignorados). Estado e capacidade também são lidos da descrição, só sem ambiguidade. A
sincronização grava a fila de pendentes e o que viu no ERP (tipos e disponibilidades com contagem). Um job do worker pede
à IA (modelo barato, teto diário por loja) uma sugestão para cada pendente, que o domínio valida campo a campo.
Confirmar, corrigir ou classificar vira regra pelo domínio (`aplicar_decisao`). A regra padrão reproduz o comportamento
de hoje, então a loja demo segue igual. Alertas (zero importados, queda de mais da metade, pendentes há mais de 1 dia) são
calculados no domínio; a spec das telas os mostra.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | Tipos do cadastro (`ItemCadastro`, `RegrasCadastroErp`, resultados, decisões, sugestão, alertas); `traduzir`, extratores (estado, capacidade, marca, chave do modelo), `aplicar_decisao`; `validar_sugestao`, `pode_sugerir`, `caiu_mais_da_metade`, `avaliar_alertas` | `backend/app/domain/cadastro_erp.py` (tipos), `cadastro_erp_traducao.py`, `cadastro_erp_validacao.py` |
| application | Portas `RepositorioCadastroErp` e `SugeridorCadastro`; casos de uso `ResolverPendente`, `CorrigirItemImportado`, `ClassificarCadastro`, `ConsultarCadastro`, `SugerirPendentes`; sincronização carrega regras, grava fila e vistos, detecta queda | `backend/app/application/cadastro_erp_portas.py`, `cadastro_erp.py`, `sugerir_cadastro.py`, `cadastro_erp_memoria.py`, `estoque_erp.py` |
| adapters / infra | Item cru → `ItemCadastro`; `para_loja(filtro, regras)`; conferência ao vivo com as regras da loja; repositório SQL; sugeridor por LLM; migration 0029; cron do worker; comando | `adapters/outbound/mercadophone/{mapear,fonte,conferencia}.py`, `adapters/outbound/db/{cadastro_erp,conexao_erp,models}.py`, `adapters/outbound/llm/sugeridor_cadastro.py`, `infra/{composicao,mercadophone,cadastro_erp,sugestao_cadastro,worker,settings,llm}.py`, `migrations/versions/0029_cadastro_erp.py`, `scripts/cadastro_erp.py` |
| frontend | nada nesta spec (spec das telas) | — |
| agente / prompt | nada muda: o agente continua lendo o `estoque_local`; pendente nunca chega a ele | — |

## Contratos
Criados na onda 1 (T1). Nomes definitivos; os operários seguintes só os consomem.

```python
# backend/app/domain/cadastro_erp.py  (só tipos e o padrão, sem lógica de tradução)
class MotivoPendencia(StrEnum):
    TIPO_NAO_CLASSIFICADO = "tipo_nao_classificado"
    DISPONIBILIDADE_NAO_CLASSIFICADA = "disponibilidade_nao_classificada"
    MODELO_INCERTO = "modelo_incerto"
    MARCA_INCERTA = "marca_incerta"
    CAPACIDADE_INCERTA = "capacidade_incerta"
    ESTADO_INCERTO = "estado_incerto"

@dataclass(frozen=True, slots=True)
class ItemCadastro:            # item do ERP já sem nomes de campo do Mercado Phone
    erp_produto_id: int
    sku: str
    tipo: str | None
    acessorio: bool
    peca: bool
    servico: bool
    disponibilidade: str | None
    quantidade: int
    preco: Dinheiro | None
    modelo_texto: str | None   # aparelhoDescricao
    descricao: str | None      # descricao (texto livre do produto)
    marca: str | None          # já resolvida pelo list_brands, se houver
    estado_texto: str | None   # estadoProdutoDescricao
    estado_id: int | None      # estadoProdutoId
    capacidade_texto: str | None  # gbDescricao
    capacidade_id: int | None  # gbId
    cor_texto: str | None
    bateria_pct: int | None
    tem_imei: bool

@dataclass(frozen=True, slots=True)
class ModeloDaLoja:
    modelo: str
    marca: str

@dataclass(frozen=True, slots=True)
class CorrecaoItem:            # campos ausentes = "não corrige"
    modelo: str | None = None
    marca: str | None = None
    capacidade: Capacidade | None = None
    condicao: Condicao | None = None
    cor: str | None = None
    assinatura: str | None = None   # só vale enquanto o item do ERP não mudar

@dataclass(frozen=True, slots=True)
class RegrasCadastroErp:       # textos sempre normalizados (minúsculas, sem acento, espaços colapsados)
    tipos_celular: frozenset[str]
    tipos_fora: frozenset[str]
    disponiveis: frozenset[str]
    indisponiveis: frozenset[str]
    estados: Mapping[int, Condicao]          # estadoProdutoId -> condição
    capacidades: Mapping[int, Capacidade]    # gbId -> capacidade
    modelos: Mapping[str, ModeloDaLoja]      # chave_modelo(texto) -> modelo/marca
    correcoes: Mapping[int, CorrecaoItem]    # erp_produto_id -> correção
    ignorados: frozenset[int]                # erp_produto_id marcados "não é celular"

    @classmethod
    def padrao(cls) -> RegrasCadastroErp:    # tipos_celular={"celular"}, disponiveis={"disponivel para venda"}, resto vazio

@dataclass(frozen=True, slots=True)
class AparelhoTraduzido:
    sku: str; erp_produto_id: int; modelo: ModeloAparelho; capacidade: Capacidade; cor: str
    condicao: Condicao; preco: Dinheiro; quantidade: int; bateria_pct: int | None

@dataclass(frozen=True, slots=True)
class Pendente:
    item: ItemCadastro
    motivos: tuple[MotivoPendencia, ...]     # ordenados, sem repetição
    parcial: CorrecaoItem                    # o que já foi resolvido (modelo, marca, capacidade, condição, cor)
    assinatura: str                          # sha256 dos campos que a tradução lê

@dataclass(frozen=True, slots=True)
class Descartado:
    sku: str; motivo: MotivoDescarte; erp_produto_id: int | None

Traducao = AparelhoTraduzido | Pendente | Descartado

# decisões da loja (aplicadas por aplicar_decisao)
@dataclass(frozen=True, slots=True)
class Confirmar:  erp_produto_id: int; modelo: str; marca: str; capacidade: Capacidade; condicao: Condicao; cor: str | None
@dataclass(frozen=True, slots=True)
class NaoECelular: erp_produto_id: int
@dataclass(frozen=True, slots=True)
class VoltarParaFila: erp_produto_id: int
@dataclass(frozen=True, slots=True)
class ClassificarTipo: tipo: str; celular: bool
@dataclass(frozen=True, slots=True)
class ClassificarDisponibilidade: texto: str; a_venda: bool
@dataclass(frozen=True, slots=True)
class Corrigir: erp_produto_id: int; correcao: CorrecaoItem
Decisao = Confirmar | NaoECelular | VoltarParaFila | ClassificarTipo | ClassificarDisponibilidade | Corrigir

@dataclass(frozen=True, slots=True)
class SugestaoCadastro:
    modelo: str; marca: str | None; capacidade: Capacidade | None; condicao: Condicao | None; cor: str | None

class StatusSugestao(StrEnum):
    SUGERIDA = "sugerida"; INVALIDA = "invalida"; ERRO = "erro"; TETO = "teto"

class AlertaErp(StrEnum):
    NADA_IMPORTADO = "nada_importado"; QUEDA_FORTE = "queda_forte"; PENDENTES_ANTIGOS = "pendentes_antigos"

@dataclass(frozen=True, slots=True)
class TextoVisto:              # um tipo ou texto de disponibilidade visto na última leitura
    texto: str                 # como veio do ERP (para mostrar)
    quantidade: int
    parecem_celular: int
    exemplos: tuple[str, ...]  # até 3 descrições, sem IMEI

@dataclass(frozen=True, slots=True)
class VistosErp:
    tipos: tuple[TextoVisto, ...]
    disponibilidades: tuple[TextoVisto, ...]

@dataclass(frozen=True, slots=True)
class PendenteGuardado:
    pendente: Pendente
    sugestao: SugestaoCadastro | None
    status_sugestao: StatusSugestao | None
    criado_em: datetime
    sugerido_em: datetime | None
```

```python
# backend/app/application/cadastro_erp_portas.py
class RepositorioCadastroErp(Protocol):
    async def obter_regras(self, loja_id: UUID) -> RegrasCadastroErp: ...   # sem linha -> RegrasCadastroErp.padrao()
    async def salvar_regras(self, loja_id: UUID, regras: RegrasCadastroErp, *, em: datetime) -> None: ...
    async def registrar_leitura(self, loja_id: UUID, pendentes: Sequence[Pendente], vistos: VistosErp, *, em: datetime) -> None: ...
        # substitui a fila: mesmo erp_produto_id + mesma assinatura mantém criado_em e sugestão;
        # assinatura diferente zera a sugestão (mantém criado_em); quem não veio sai da fila
    async def obter_vistos(self, loja_id: UUID) -> VistosErp | None: ...
    async def listar_pendentes(self, loja_id: UUID) -> list[PendenteGuardado]: ...
    async def obter_pendente(self, loja_id: UUID, erp_produto_id: int) -> PendenteGuardado | None: ...
    async def remover_pendente(self, loja_id: UUID, erp_produto_id: int) -> bool: ...  # False = já resolvido
    async def pendentes_para_sugerir(self, limite: int) -> list[tuple[UUID, PendenteGuardado]]: ...
        # status None, ERRO ou TETO; mais antigos primeiro
    async def gravar_sugestao(self, loja_id: UUID, erp_produto_id: int, assinatura: str,
                              sugestao: SugestaoCadastro | None, status: StatusSugestao, *, em: datetime) -> None: ...
        # ignora se a assinatura já mudou; SUGERIDA e INVALIDA somam 1 no contador do dia (Brasília)
    async def sugestoes_no_dia(self, loja_id: UUID, dia: date) -> int: ...
    async def pendente_mais_antigo(self, loja_id: UUID) -> datetime | None: ...

class SugeridorCadastro(Protocol):
    async def sugerir(self, item: ItemCadastro, marcas: Sequence[str]) -> SugestaoCadastro | None: ...
        # sugestão crua (sem validar); None = a IA não soube; ErroLLM sobe
```

- `ConexaoErp` ganha `ultimo_bom_importados: int | None` e `ultimo_bom_em: datetime | None`;
  `registrar_sincronizacao(..., status="ok", relatorio)` passa a gravar `ultimo_bom_* = relatorio["importados"], em`.
- `LeituraUnidade.para_loja(filtro_loja: str | None, regras: RegrasCadastroErp) -> LeituraErp`; `LeituraErp` ganha
  `pendentes: tuple[Pendente, ...] = ()` e `vistos: VistosErp | None = None`.
- Relatório da sincronização (`conexao_erp.ultimo_relatorio`) ganha `pendentes: int`, `pendentes_por_motivo: {motivo: n}`
  e `queda_forte: bool`. Campos antigos iguais (o painel atual ignora os novos).
- Nenhuma rota HTTP nova nesta spec (vêm na spec das telas).

## Regras da tradução (`traduzir`, T2)
Ordem de decisão; o primeiro que casar vale.
1. `erp_produto_id` em `ignorados` → `Descartado(nao_e_celular)`.
2. `acessorio`, `peca` ou `servico` → `Descartado(nao_e_celular)` (como hoje).
3. Tipo normalizado em `tipos_celular` → segue; em `tipos_fora` → `Descartado(nao_e_celular)`; senão, se **parece
   celular** (`tem_imei`, ou marca de celular no nome, ou iPhone conhecido, e sem palavra de acessório da lista de
   `parser_sku`) → motivo `TIPO_NAO_CLASSIFICADO`; senão `Descartado(nao_e_celular)` em silêncio.
4. `quantidade <= 0` → `Descartado(sem_quantidade)`; preço `<= R$ 0,01` → `Descartado(sem_preco)` (antes de qualquer
   pendência: não há o que confirmar sem preço).
5. Disponibilidade normalizada em `disponiveis` → segue; em `indisponiveis` → `Descartado(indisponivel)`; senão motivo
   `DISPONIBILIDADE_NAO_CLASSIFICADA`.
6. Correção do item (`correcoes[id]`) entra por cima, **só se** `correcao.assinatura` for nula ou igual à do item.
7. Modelo e marca: correção → `modelos[chave_modelo(modelo_texto ou descricao)]` → ERP. O ERP é **certo** quando
   `ModeloAparelho.de(texto).conhecido` (iPhone, marca Apple), ou quando há `marca` e o texto do modelo é **limpo** ou o cadastro é estruturado (estado e capacidade em campo próprio do ERP) com marca do ERP ou nome começando com IPHONE, o caso que o mapeamento antigo importava (revisão do PR #481)
   (sem IMEI/número de 8+ dígitos, sem capacidade `\d+ ?(GB|TB)`, sem palavra de estado, sem RAM/ROM). Senão
   `MODELO_INCERTO`; sem marca nenhuma (nem `marca_do_nome`) também `MARCA_INCERTA`.
8. Capacidade: correção → `capacidade_texto` válido → `capacidades[capacidade_id]` → `capacidade_da_descricao` →
   `CAPACIDADE_INCERTA`. `capacidade_da_descricao`: armazenamentos `\d+ ?(GB|TB)` que não estejam colados a "RAM";
   "ROM" confirma; um valor distinto → ele; zero ou dois ou mais → `None`.
9. Condição: correção → `estado_texto` (lacrado/novo → novo; seminovo/"semi novo" → seminovo) → `estados[estado_id]` →
   `estado_da_descricao` ("Estado: X", ou uma única palavra de estado no texto) → `ESTADO_INCERTO`.
10. Cor: correção → `cor_texto` → cor da descrição (lista do `parser_sku`) → "não informada". Nunca gera pendência.
11. Com motivo → `Pendente(item, motivos, parcial, assinatura)`; sem motivo → `AparelhoTraduzido`.

Ajustes na implementação (EQ-299): `assinatura(item)` **não** inclui preço, quantidade nem bateria (a variação diária de
preço não pode invalidar correções e pendentes); `tem_imei` basta para "parece celular" (a palavra de acessório só barra
os sinais por nome); tipo vazio → `Descartado(nao_e_celular)` e disponibilidade vazia → `Descartado(indisponivel)`;
estado e capacidade pela descrição olham `modelo_texto` e `descricao` juntos (valor repetido conta uma vez); a
normalização é a mesma do mapeamento antigo, então "DISPONÍVEL." vira `disponivel.` (com o ponto).

`chave_modelo(texto)`: normaliza e remove IMEI e números de 8+ dígitos, capacidades, RAM/ROM, palavras de estado, cores
conhecidas, "IMEI", "ESTADO" e pontuação; mantém o resto na ordem ("MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI 35…" →
`motorola g6 plus`; "MOTO G6" ≠ "MOTO G6 PLUS"). `marca_do_nome(texto)`: lista fixa no domínio (`MARCAS_CELULAR`:
motorola/moto → Motorola, samsung/galaxy → Samsung, xiaomi/redmi/poco → Xiaomi, apple/iphone → Apple, lg → LG, realme,
asus, nokia, oppo, vivo, infinix, tecno, honor, huawei).

`aplicar_decisao(regras, decisao, item: ItemCadastro | None) -> RegrasCadastroErp` (puro):
- `Confirmar`: `modelos[chave_modelo(item)] = ModeloDaLoja(modelo, marca)`; se o item tem `estado_id` e não tem
  `estado_texto` → `estados[estado_id] = condicao`; se tem `capacidade_id` e não tem `capacidade_texto` →
  `capacidades[capacidade_id] = capacidade`; `correcoes[id] = CorrecaoItem(modelo, marca, capacidade, condicao, cor,
  assinatura do item)`.
- `NaoECelular` / `VoltarParaFila`: põe / tira de `ignorados`.
- `ClassificarTipo` / `ClassificarDisponibilidade`: põe no conjunto certo e tira do oposto.
- `Corrigir`: `correcoes[id]` (com a assinatura do item); se trouxer modelo e marca, atualiza `modelos[chave]` também
  (vale a decisão mais recente para os próximos).

## Validação, teto e alertas (T3)
- `validar_sugestao(bruta, marcas) -> SugestaoCadastro | None`: modelo vazio, com mais de 80 caracteres ou com número de
  8+ dígitos → `None` (sugestão inválida); marca fora de `marcas` (sem diferenciar caixa/acento) → `marca=None`;
  capacidade fora de `CAPACIDADES_CONHECIDAS` (8, 16, 32, 64, 128, 256, 512, 1024, 2048 GB) → `None` no campo; condição já
  é `Condicao` (o adaptador converte; texto fora de novo/seminovo vira `None`).
- `pode_sugerir(feitas_hoje, teto) -> bool`.
- `caiu_mais_da_metade(importados, ultimo_bom) -> bool`: `ultimo_bom` nulo ou 0 → `False`; senão `importados * 2 < ultimo_bom`.
- `avaliar_alertas(*, importados_ultima: int | None, queda_forte: bool, pendente_mais_antigo: datetime | None,
  agora: datetime) -> frozenset[AlertaErp]`: `NADA_IMPORTADO` se `importados_ultima == 0`; `QUEDA_FORTE` se `queda_forte`;
  `PENDENTES_ANTIGOS` se o mais antigo tem mais de 24 h.

## Sincronização e conferência (T6)
- `SincronizarEstoqueErp` recebe `RepositorioCadastroErp`; para cada loja: `regras = obter_regras`, `para_loja(filtro,
  regras)`, `registrar_leitura(pendentes, vistos)` **mesmo quando a leitura é rejeitada** (zero importados: o estoque fica
  como estava, mas a fila e os vistos atualizam, para a loja poder classificar). `queda_forte =
  caiu_mais_da_metade(importados, conexao.ultimo_bom_importados)` vai no relatório. Fila, vistos, estoque e status no
  mesmo commit.
- `InventarioMercadoPhone.para_loja(filtro, regras)`: `item_cadastro(bruto, marcas) -> ItemCadastro | None` (None =
  malformado) e `traduzir`; `AparelhoTraduzido` → `LinhaEstoqueLocal` (com `erp_produto_id`); conta os vistos (só itens
  da loja pelo filtro; exemplos sem IMEI).
- Conferência ao vivo (`conferencia.py`) recebe as regras da loja por uma função `async (loja_id) -> RegrasCadastroErp`.
  Só `Descartado(indisponivel | sem_quantidade)` remove o SKU do estoque; `Pendente` ou outro descarte → "não conferido"
  e o dado local fica (pendente nunca vira "vendido").
- `mapear_item` / `mapear_inventario` antigos saem; testes atuais do mapeamento migram para `item_cadastro` + `traduzir`
  com `RegrasCadastroErp.padrao()`.

## Casos de uso e comando (T7)
`application/cadastro_erp.py`, todos com `RepositorioCadastroErp`, `RepositorioEstoqueLocal`, relógio e commit:
- `ClassificarCadastro.executar(loja_id, decisao: ClassificarTipo | ClassificarDisponibilidade)` → salva as regras e
  re-traduz os pendentes guardados: os que viram aparelho entram no estoque (`atualizar_linha`) e saem da fila; os que
  viram descarte saem da fila.
- `ResolverPendente.executar(loja_id, erp_produto_id, decisao: Confirmar | NaoECelular)` → pendente sumido →
  `PendenteJaResolvido`; `Confirmar` re-traduz com as regras novas e, se der aparelho, `atualizar_linha` na hora; se ainda
  der pendente (dado que falta), devolve os motivos e não grava (`ConfirmacaoIncompleta`). Remove da fila e salva as regras
  no mesmo commit; re-traduz os outros pendentes (a regra nova pode resolver vários).
- `CorrigirItemImportado.executar(loja_id, sku, correcao)` → só item com `erp_produto_id`; preço e quantidade não são
  campos de `CorrecaoItem`; `atualizar_linha` com os campos corrigidos e `Corrigir` nas regras.
- `ConsultarCadastro.executar(loja_id) -> ResumoCadastro(regras, vistos, pendentes, alertas)` (alertas por
  `avaliar_alertas` com `ultimo_relatorio` e `pendente_mais_antigo`).

`scripts/cadastro_erp.py --email dono@loja.com` (roda na VPS, como `liberar_loja.py`; não fala com o ERP):
`--ver` (regras, tipos e disponibilidades vistos com contagem e exemplos, pendentes por motivo, alertas); `--tipo-celular
TEXTO`, `--tipo-fora TEXTO`, `--disponivel TEXTO`, `--indisponivel TEXTO` (repetíveis); `--pendentes` (lista com
sugestão); `--confirmar ERP_ID` (aceita a sugestão como está; recusa se faltar campo); `--confirmar-sugestoes` (todas as
sugestões completas, mostrando cada uma antes; pede `--sim`); `--nao-celular ERP_ID`. Saída 0 ok, 2 uso/loja sem
conexão.

## Sugestão da IA (T5 adaptador, T8 caso de uso e worker)
- `SugeridorCadastroLLM(llm: LLMPort)`: uma chamada por item, sistema curto ("converta o cadastro em modelo, marca,
  capacidade, estado e cor; não invente; deixe vazio o que não souber"), uma ferramenta `registrar_sugestao` com esquema
  `{modelo, marca, capacidade_gb, estado: novo|seminovo|null, cor}` lida de `resposta.chamadas`; sem chamada, tenta JSON no
  texto; senão `None`. Envia só campos do produto, **com IMEI e números de 8+ dígitos removidos**. `max_tokens=200`.
- Settings: `CADASTRO_ERP_MODELO` (padrão `claude-haiku-5-5`, precisa ter preço em `domain/precos.py`),
  `CADASTRO_ERP_TETO_DIARIO` (padrão 200). `criar_llm_cadastro(settings)` em `infra/llm.py` (mesmo provedor, modelo
  trocado). `.env.example` atualizado.
- `SugerirPendentes.executar(limite=50) -> int` (`application/sugerir_cadastro.py`): para cada pendente de
  `pendentes_para_sugerir`; `sugestoes_no_dia(hoje em Brasília) >= teto` → grava `TETO` sem chamar a IA; senão chama;
  `ErroLLM` → `ERRO` (tenta de novo na rodada seguinte); `validar_sugestao` → `SUGERIDA` ou `INVALIDA` (não repete).
  Marcas: `MARCAS_CELULAR` + marcas do ERP vistas.
- Worker: `sugerir_cadastro_erp_cron` a cada 5 min (`unique=True`, `timeout=300`), montado em `infra/sugestao_cadastro.py`.
- Custo: ~700 tokens de entrada e ~120 de saída por item; no Haiku 5.5 (US$ 0,10 / 0,50 por milhão) ≈ **US$ 0,00013 por
  item**. A Laviola inteira (~45 pendentes) < US$ 0,01; o teto de 200 itens/dia/loja ≈ US$ 0,03 por dia. Testes usam
  `FakeLLM` (CLAUDE.md §1.6); a chamada real só acontece em produção, como recurso do produto.

## Dados e migrations
Migration `0029_cadastro_erp` (`down_revision = "0028"`; planejada como 0028, renumerada porque a `0028_ia_pausada` da spec 044 entrou antes na `main`):
- `cadastro_erp_regras`: `loja_id` uuid PK FK `lojas` CASCADE; `regras` jsonb not null; `vistos` jsonb null; `vistos_em`
  timestamptz null; `sugestoes_dia` date null; `sugestoes_qtd` int not null default 0; `atualizado_em` timestamptz not null.
- `cadastro_erp_pendentes`: `id` uuid PK; `loja_id` FK CASCADE (indexada); `erp_produto_id` bigint; `sku` varchar(100);
  `assinatura` char(64); `item` jsonb; `motivos` jsonb; `parcial` jsonb; `sugestao` jsonb null; `status_sugestao`
  varchar(16) null (CHECK nos 4 valores); `criado_em` timestamptz; `sugerido_em` timestamptz null;
  `UNIQUE (loja_id, erp_produto_id)`.
- `conexao_erp`: `ultimo_bom_importados` int null, `ultimo_bom_em` timestamptz null. Preenchimento: a migration copia
  `ultimo_relatorio->>'importados'` de quem está com `ultimo_status = 'ok'`.
- Downgrade: dropa as duas tabelas e as duas colunas. Loja sem linha em `cadastro_erp_regras` = regras padrão (nada a
  migrar). Serialização jsonb das regras e do item: funções puras no repositório, com teste de ida e volta.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Laviola com ANDROID/IOS e "DISPONÍVEL." → iPhones entram, Androids incertos vão para a fila | `tests/unit/domain/test_cadastro_erp_traducao.py::test_laviola_com_regras` e `tests/unit/adapters/mercadophone/test_para_loja_regras.py::test_laviola_iphones_entram_androids_pendentes` | unit |
| Regressão do caso real (2026-12-15: 1013 descartados) | `tests/unit/domain/test_cadastro_erp_traducao.py::test_regressao_laviola_2026_12_15` (fixture `tests/fixtures/mercadophone/laviola_2026_12_15.json`, anonimizada: sem IMEI, sem `clienteId`/`fornecedor`) | unit |
| Confirmar entra na hora e vale para o mesmo modelo com outro IMEI/cor/capacidade | `tests/unit/application/test_cadastro_erp.py::test_confirmar_entra_no_estoque` e `::test_regra_vale_para_proximo_do_mesmo_modelo` | unit |
| Tipo não classificado que parece celular fica pendente; classificar resolve todos | `test_cadastro_erp_traducao.py::test_tipo_desconhecido_que_parece_celular`, `test_cadastro_erp.py::test_classificar_tipo_resolve_fila` | unit |
| Disponibilidade nova fica pendente; classificar resolve todos | `test_cadastro_erp_traducao.py::test_disponibilidade_nova`, `test_cadastro_erp.py::test_classificar_disponibilidade` | unit |
| Sugestão nunca mexe em preço/quantidade/disponibilidade; valores fora da lista descartados | `tests/unit/domain/test_cadastro_erp_validacao.py`, `tests/unit/application/test_sugerir_cadastro.py::test_sugestao_nao_altera_preco` | unit |
| Teto diário atingido → sem sugestão até o dia seguinte; confirmar à mão segue | `test_sugerir_cadastro.py::test_teto_diario`, `test_cadastro_erp.py::test_confirmar_sem_sugestao` | unit |
| Correção de importado aparece e sobrevive à sincronização; preço e quantidade fora | `test_cadastro_erp.py::test_corrigir_importado`, `test_cadastro_erp_traducao.py::test_correcao_sobrevive_e_cai_se_item_mudar` | unit |
| Loja demo: o que entrava continua igual | `tests/unit/adapters/mercadophone/test_para_loja_regras.py::test_padrao_igual_ao_mapeamento_antigo` (fixture sintética atual do mapeamento, regras padrão) | unit |
| Alertas: zero, queda ≥ 50 %, pendentes > 1 dia (cálculo; exibição na spec das telas) | `test_cadastro_erp_validacao.py::test_alertas`, `tests/unit/application/test_estoque_erp.py::test_queda_forte_no_relatorio` | unit |
| "Não é celular" não volta | `test_cadastro_erp_traducao.py::test_ignorado_nao_volta` | unit |
| Leitura rejeitada (zero) mantém estoque e atualiza fila e vistos | `test_estoque_erp.py::test_rejeitada_grava_fila_e_vistos` | unit |
| Conferência ao vivo não remove pendente | `tests/unit/adapters/mercadophone/test_conferencia.py::test_pendente_nao_e_vendido` | unit |
| Persistência: fila mantém sugestão com a mesma assinatura e zera com assinatura nova; contador do dia | `tests/integration/test_cadastro_erp_sql.py` | integration |
| Sugeridor lê a ferramenta, cai no JSON, remove IMEI do que envia | `tests/unit/adapters/llm/test_sugeridor_cadastro.py` | unit (FakeLLM) |
| Comando: `--ver`, classificar, `--confirmar`, `--confirmar-sugestoes` | `tests/unit/scripts/test_cadastro_erp_cli.py` | unit |
| Worker registra o cron da sugestão | `tests/unit/infra/test_worker_cadastro_erp.py` | unit |
| Telas, rotas HTTP e alertas visíveis (painel e Lojas) | — (spec das telas) | — |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Contratos: tipos do cadastro, portas e schema (migration 0029) | 1 | — | `backend/app/domain/cadastro_erp.py`, `backend/app/application/cadastro_erp_portas.py`, `backend/app/domain/conexao_erp.py`, `backend/app/adapters/outbound/db/models.py`, `backend/app/adapters/outbound/db/conexao_erp.py`, `backend/migrations/versions/0029_cadastro_erp.py`, testes de migration e de tipos | [EQ-297](https://otochpower.atlassian.net/browse/EQ-297) |
| T2 | Tradução no domínio (`traduzir`, extratores, `chave_modelo`, `marca_do_nome`, `aplicar_decisao`) + regressão da Laviola | 2 | T1 | `backend/app/domain/cadastro_erp_traducao.py`, `backend/tests/unit/domain/test_cadastro_erp_traducao.py`, `backend/tests/fixtures/mercadophone/laviola_2026_12_15.json` | [EQ-299](https://otochpower.atlassian.net/browse/EQ-299) |
| T3 | Validação da sugestão, teto e alertas no domínio | 2 | T1 | `backend/app/domain/cadastro_erp_validacao.py`, `backend/tests/unit/domain/test_cadastro_erp_validacao.py` | [EQ-300](https://otochpower.atlassian.net/browse/EQ-300) |
| T4 | Persistência: repositório SQL e em memória, `ultimo_bom` | 2 | T1 | `backend/app/adapters/outbound/db/cadastro_erp.py`, `backend/app/application/cadastro_erp_memoria.py`, `backend/app/adapters/outbound/db/conexao_erp.py`, `backend/tests/integration/test_cadastro_erp_sql.py` | [EQ-301](https://otochpower.atlassian.net/browse/EQ-301) |
| T5 | Sugeridor por LLM e settings | 2 | T1 | `backend/app/adapters/outbound/llm/sugeridor_cadastro.py`, `backend/app/infra/settings.py`, `backend/app/infra/llm.py`, `.env.example`, `backend/tests/unit/adapters/llm/test_sugeridor_cadastro.py` | [EQ-302](https://otochpower.atlassian.net/browse/EQ-302) |
| T6 | Mercado Phone com regras: item → `ItemCadastro`, sincronização com fila/vistos/queda, conferência ao vivo | 3 | T2, T3, T4 | `backend/app/adapters/outbound/mercadophone/{mapear,fonte,conferencia}.py`, `backend/app/application/estoque_erp.py`, `backend/app/application/config/memoria.py` (a conexão em memória passa a gravar o último bom), `backend/app/infra/composicao.py`, `backend/app/infra/mercadophone.py`, testes de mapeamento/fonte/conferência/estoque_erp | [EQ-303](https://otochpower.atlassian.net/browse/EQ-303) |
| T7 | Casos de uso (classificar, confirmar, corrigir, consultar) e comando `cadastro_erp.py` | 3 | T2, T3, T4 | `backend/app/application/cadastro_erp.py`, `backend/app/infra/cadastro_erp.py`, `backend/scripts/cadastro_erp.py`, `backend/tests/unit/application/test_cadastro_erp.py`, `backend/tests/unit/scripts/test_cadastro_erp_cli.py` | [EQ-304](https://otochpower.atlassian.net/browse/EQ-304) |
| T8 | Sugestão dos pendentes no worker | 3 | T3, T4, T5 | `backend/app/application/sugerir_cadastro.py`, `backend/app/infra/sugestao_cadastro.py`, `backend/app/infra/worker.py`, `backend/tests/unit/application/test_sugerir_cadastro.py`, `backend/tests/unit/infra/test_worker_cadastro_erp.py` | [EQ-305](https://otochpower.atlassian.net/browse/EQ-305) |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova) · migrations: T1 ·
`openapi.json` + cliente TS: ninguém (sem rota nova) · `adapters/outbound/db/conexao_erp.py`: T1 na onda 1, T4 na onda 2 ·
`infra/composicao.py`: só T6 (T7 e T8 montam nos seus `infra/*.py`).

## Riscos e decisões
- **A conferência ao vivo removeria aparelho da Laviola** se continuasse com as regras fixas (o item cru volta como "não é
  celular"). → T6 passa as regras da loja à conferência, e só indisponível/sem quantidade remove.
- **`chave_modelo` juntar modelos diferentes** ("MOTO G6" com "MOTO G6 PLUS") ou separar iguais. → só remove ruído
  conhecido e mantém todas as outras palavras; testes com pares reais da Laviola.
- **Mudança na loja demo**: itens hoje descartados por falta de estado/capacidade podem passar a entrar pela descrição. →
  teste de equivalência garante que tudo que entrava continua idêntico; o resto é a melhoria pedida. Conferir no smoke da
  VPS depois do deploy (só leitura).
- **Texto do ERP indo para a IA** (descrição pode ter texto estranho ou instruções). → a saída só vira sugestão, validada
  campo a campo pelo código e confirmada por uma pessoa; IMEI e números longos não são enviados.
- **Fila crescendo sem dono** até a spec das telas existir. → o comando resolve na VPS; o alerta de pendentes antigos já é
  calculado.
- **Correção por item presa a um cadastro velho**: a correção guarda a assinatura do item e deixa de valer se o item mudar
  no ERP (as regras gerais continuam).
- Regras em **jsonb** numa linha por loja — motivo: são poucas, lidas inteiras a cada sincronização, sem consulta por
  campo; mudam junto.
- Sugestão em **job separado** e não dentro da sincronização — motivo: a sincronização não pode ficar lenta nem falhar
  por causa da IA.
- **Sem empilhar**: a branch parte da `origin/main` só depois do merge das PRs abertas (040 e 041). A spec das telas depende desta e
  da 041 (painel do ERP em passo a passo).

## Fora do escopo técnico
- Rotas HTTP, telas, alertas no painel e badge na tela Lojas (spec das telas).
- Escrever no ERP; outros ERPs (o `ItemCadastro` é neutro e não impede).
- Aprender regras sozinho sem confirmação (ex.: deduzir `estados[id]` da descrição em lote).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Migration renumerada para 0029 no rebase (a 0028 ficou com a spec 044). Implementada (EQ-297, EQ-299 a EQ-305). Onda 2: ajustes da tradução registrados (assinatura sem preço/quantidade, IMEI basta, vazios descartados); T6 ganha `application/config/memoria.py` |
