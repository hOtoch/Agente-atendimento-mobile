"""Sincronizacao do estoque do ERP para o `estoque_local` (o agente continua lendo o banco).

`FonteEstoqueErp` e a porta que um ERP implementa: ler o inventario inteiro de uma unidade (uma
vez por rodada) e aplicar o filtro de cada loja que aponta para ela. `SincronizarEstoqueErp` so
substitui o estoque quando a leitura inteira deu certo; qualquer falha mantem o ultimo estoque
bom e grava o motivo em `ultimo_status`/`ultimo_relatorio` da conexao (`erro`, ou
`chave_recusada` quando o ERP recusou a chave da loja).

Cadastro por loja (spec 042): a leitura e traduzida pelas regras da loja (`RepositorioCadastroErp`);
o que ficou em duvida vira fila de pendentes e o que o ERP usa de tipo e disponibilidade vira os
"vistos". Fila e vistos sao gravados tambem quando a leitura e rejeitada (zero importados), para a
loja poder classificar; tudo no mesmo commit do estoque e do status.

Formato do relatorio (JSON gravado na conexao):
- ok: `lidos`, `importados`, `outra_loja`, `descartados`, `por_motivo`, `pendentes`,
  `pendentes_por_motivo`, `queda_forte` (importados abaixo de metade do ultimo bom), `duracao_s` e,
  so quando houver, `mesclados` (itens iguais somados) e `cores_desconhecidas` (cor -> linhas);
- erro: `erro` (mensagem), `duracao_s` e, conforme o caso, `retentavel`, `codigo` e os contadores.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.application.cadastro_erp_portas import RepositorioCadastroErp
from app.application.catalogo_estoque import normalizar_catalogo
from app.application.config.modelos import LinhaEstoqueLocal
from app.application.config.portas import RepositorioConexaoErp, RepositorioEstoqueLocal
from app.application.estoque import EstoqueIndisponivel
from app.application.relogio import RelogioPort
from app.application.taxas_erp import ResultadoTaxasErp, SincronizarTaxasErp
from app.domain.cadastro_erp import MotivoPendencia, Pendente, RegrasCadastroErp, VistosErp
from app.domain.cadastro_erp_validacao import caiu_mais_da_metade
from app.domain.conexao_erp import ConexaoErp, UnidadeErp, sincronizacao_vencida
from app.domain.oferta import MotivoDescarte

log = logging.getLogger(__name__)

STATUS_OK = "ok"
STATUS_ERRO = "erro"
STATUS_CHAVE_RECUSADA = "chave_recusada"
"""`ultimo_status` da conexao quando o ERP recusou a chave da loja."""


class ErpChaveRecusada(EstoqueIndisponivel):
    """O ERP recusou a chave (401 ou `invalid_key`): so colar outra resolve, retry nao ajuda."""

    retentavel = False


MENSAGEM_CHAVE_RECUSADA = "O Mercado Phone recusou a chave. Gere uma nova e cole aqui."
MENSAGEM_ERP_FORA = "Não foi possível falar com o Mercado Phone agora."
MENSAGEM_SEM_UNIDADES = (
    "Essa chave não tem nenhuma loja liberada. No Mercado Phone, marque a loja ao criar a chave."
)
MENSAGEM_UNIDADE_AUSENTE = "A loja escolhida não está nesta chave."

CODIGO_ERP_INDISPONIVEL = "erp_indisponivel"
CODIGO_SEM_UNIDADES = "sem_unidades"
CODIGO_UNIDADE_AUSENTE = "unidade_ausente"


class LojaSemChaveErp(Exception):
    """A loja ainda nao colou a chave do Mercado Phone: o ERP dela esta desligado."""

    def __init__(self, loja_id: UUID | None = None) -> None:
        super().__init__(f"loja {loja_id} sem chave do ERP")
        self.loja_id = loja_id


class ConexaoErpNaoConfigurada(Exception):
    """A loja ainda nao configurou a conexao com o ERP."""


@dataclass(frozen=True, slots=True)
class LeituraErp:
    """Estoque de UMA loja, ja mapeado, mais o que ficou de fora e por que."""

    linhas: tuple[LinhaEstoqueLocal, ...]
    lidos: int
    """Itens que o ERP devolveu para a unidade (de todas as lojas)."""
    outra_loja: int = 0
    descartes: Mapping[MotivoDescarte, int] = field(default_factory=dict)
    pendentes: tuple[Pendente, ...] = ()
    """Itens em duvida que esperam a confirmacao da loja (nao entram no estoque)."""
    vistos: VistosErp | None = None
    """Tipos e disponibilidades que o ERP da loja usa (para ela classificar)."""


class LeituraUnidade(Protocol):
    """Inventario inteiro de uma unidade, lido uma vez; cada loja aplica o filtro e as regras."""

    def para_loja(self, filtro_loja: str | None, regras: RegrasCadastroErp) -> LeituraErp: ...


class FonteEstoqueErp(Protocol):
    async def ler_unidade(self, system_unit_id: int) -> LeituraUnidade:
        """Le todas as paginas. Levanta `EstoqueIndisponivel` se qualquer uma falhar."""
        ...

    async def ler(self, conexao: ConexaoErp) -> LeituraErp:
        """Atalho: `ler_unidade` da conexao + o filtro dela."""
        ...

    async def unidade_existe(self, system_unit_id: int) -> bool:
        """A unidade esta entre as da chave? Levanta `EstoqueIndisponivel` se o ERP falhar."""
        ...

    async def listar_unidades(self) -> list[UnidadeErp]:
        """As unidades a que a chave tem acesso, por nome. Levanta `EstoqueIndisponivel`."""
        ...


class FontesErpPorLoja(Protocol):
    """Uma fonte do ERP por loja, com a chave DA LOJA."""

    async def para_loja(self, loja_id: UUID) -> FonteEstoqueErp | None:
        """A fonte da loja, ou None se ela ainda nao colou a chave."""
        ...


@dataclass(frozen=True, slots=True)
class ResultadoSincronizacao:
    loja_id: UUID
    status: str
    relatorio: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ResultadoTeste:
    """Resposta do "Testar conexao": as unidades da chave e se a unidade salva esta entre elas.

    `codigo` e None quando deu certo; senao `chave_recusada`, `erp_indisponivel`, `sem_unidades`
    ou `unidade_ausente`. `unidade_salva_presente` e None quando nao ha unidade salva.
    """

    ok: bool
    mensagem: str
    codigo: str | None = None
    unidades: tuple[UnidadeErp, ...] = ()
    unidade_salva_presente: bool | None = None


Acao = Callable[[], Awaitable[None]]


async def _nada() -> None:
    return None


class _LeituraRejeitada(Exception):
    """Leitura que deu certo mas nao deve substituir o estoque (vazia, filtro errado)."""

    def __init__(self, mensagem: str, relatorio: dict[str, Any], leitura: LeituraErp) -> None:
        super().__init__(mensagem)
        self.relatorio = relatorio
        self.leitura = leitura


class SincronizarEstoqueErp:
    """Sincroniza uma loja (`sincronizar`) ou todas as vencidas (`sincronizar_vencidas`).

    `commit`/`rollback` fecham a transacao de cada loja: o estoque novo e o status entram juntos;
    na falha, desfaz a tentativa e confirma so o status de erro. Cada loja le o ERP com a chave
    dela (`FontesErpPorLoja`); loja sem chave e pulada na rodada e recusada no manual.

    `taxas` (spec 038): depois do estoque de cada conexao, qualquer que seja o resultado dele, as
    taxas da maquininha sao sincronizadas; a falha de um lado nunca afeta o outro. O resultado
    entra no relatorio devolvido (`taxas: {status, avisos}`), nao no `ultimo_relatorio` gravado.
    """

    def __init__(
        self,
        conexoes: RepositorioConexaoErp,
        estoque: RepositorioEstoqueLocal,
        fontes: FontesErpPorLoja,
        cadastro: RepositorioCadastroErp,
        *,
        relogio: RelogioPort,
        agora: Callable[[], datetime],
        commit: Acao | None = None,
        rollback: Acao | None = None,
        taxas: SincronizarTaxasErp | None = None,
    ) -> None:
        self._taxas = taxas
        self._conexoes = conexoes
        self._estoque = estoque
        self._fontes = fontes
        self._cadastro = cadastro
        self._relogio = relogio
        self._agora = agora
        self._commit = commit or _nada
        self._rollback = rollback or _nada

    # --- testar -------------------------------------------------------------------------------

    async def testar(self, loja_id: UUID, system_unit_id: int | None) -> ResultadoTeste:
        """Lista as unidades da chave da loja; `system_unit_id` e a unidade salva, se houver.

        So a chave e necessaria: a conexao salva nao. `LojaSemChaveErp` se a loja nao tem chave.
        Nao grava nada.
        """
        fonte = await self._fontes.para_loja(loja_id)
        if fonte is None:
            raise LojaSemChaveErp(loja_id)
        try:
            unidades = tuple(await fonte.listar_unidades())
        except ErpChaveRecusada:
            return ResultadoTeste(False, MENSAGEM_CHAVE_RECUSADA, STATUS_CHAVE_RECUSADA)
        except EstoqueIndisponivel:
            return ResultadoTeste(False, MENSAGEM_ERP_FORA, CODIGO_ERP_INDISPONIVEL)
        if not unidades:
            return ResultadoTeste(False, MENSAGEM_SEM_UNIDADES, CODIGO_SEM_UNIDADES)
        if system_unit_id is None:
            return ResultadoTeste(True, "Conexão ok.", None, unidades, None)
        if any(u.system_unit_id == system_unit_id for u in unidades):
            mensagem = f"Conexão ok: a unidade {system_unit_id} está na chave do ERP."
            return ResultadoTeste(True, mensagem, None, unidades, True)
        return ResultadoTeste(
            False, MENSAGEM_UNIDADE_AUSENTE, CODIGO_UNIDADE_AUSENTE, unidades, False
        )

    # --- sincronizar --------------------------------------------------------------------------

    async def sincronizar(self, conexao: ConexaoErp) -> ResultadoSincronizacao:
        """Sincroniza agora (nao exige `ativo`; ele so vale para o cron).

        `LojaSemChaveErp` se a loja nao tem chave (nada e gravado).
        """
        fonte = await self._fontes.para_loja(conexao.loja_id)
        if fonte is None:
            raise LojaSemChaveErp(conexao.loja_id)
        inicio, em = self._relogio.agora(), self._agora()
        try:
            unidade = await fonte.ler_unidade(conexao.system_unit_id)
        except Exception as exc:
            return await self._com_taxas(conexao, await self._falhar(conexao, exc, inicio, em))
        return await self._com_taxas(conexao, await self._aplicar(conexao, unidade, inicio, em))

    async def sincronizar_vencidas(self) -> list[ResultadoSincronizacao]:
        """Rodada do cron: as conexoes ativas cujo intervalo venceu.

        Cada loja le com a fonte (a chave) dela; lojas que dividem a MESMA fonte e a mesma unidade
        compartilham uma leitura so. Loja sem chave e pulada, sem erro e sem mexer no status.
        """
        agora = self._agora()
        grupos: dict[tuple[int, int], tuple[FonteEstoqueErp, int, list[ConexaoErp]]] = {}
        for conexao in await self._conexoes.listar_ativas():
            if not sincronizacao_vencida(conexao, agora):
                continue
            try:
                fonte = await self._fontes.para_loja(conexao.loja_id)
            except Exception:
                log.exception("nao foi possivel obter a fonte do ERP da loja %s", conexao.loja_id)
                continue
            if fonte is None:
                log.debug("loja %s sem chave do ERP: sincronizacao pulada", conexao.loja_id)
                continue
            chave = (conexao.system_unit_id, id(fonte))
            if chave not in grupos:
                grupos[chave] = (fonte, conexao.system_unit_id, [])
            grupos[chave][2].append(conexao)
        resultados: list[ResultadoSincronizacao] = []
        for fonte, unidade_id, conexoes in grupos.values():
            inicio, em = self._relogio.agora(), self._agora()
            try:
                unidade = await fonte.ler_unidade(unidade_id)
            except Exception as exc:
                for conexao in conexoes:
                    falhou = await self._falhar(conexao, exc, inicio, em)
                    resultados.append(await self._com_taxas(conexao, falhou))
                continue
            for conexao in conexoes:
                aplicado = await self._aplicar(conexao, unidade, inicio, em)
                resultados.append(await self._com_taxas(conexao, aplicado))
        return resultados

    # --- internos -----------------------------------------------------------------------------

    async def _com_taxas(
        self, conexao: ConexaoErp, resultado: ResultadoSincronizacao
    ) -> ResultadoSincronizacao:
        """Sincroniza as taxas da conexao e poe o resultado no relatorio devolvido."""
        if self._taxas is None:
            return resultado
        try:
            taxas = await self._taxas.sincronizar(conexao)
        except Exception as exc:  # o contrato e nao propagar; isto e so a rede de seguranca
            log.exception("erro inesperado nas taxas do ERP da loja %s", conexao.loja_id)
            aviso = f"Não foi possível ler as taxas do ERP: {type(exc).__name__}"
            taxas = ResultadoTaxasErp(conexao.loja_id, "erro", (aviso,))
        relatorio = {
            **resultado.relatorio,
            "taxas": {"status": taxas.status, "avisos": list(taxas.avisos)},
        }
        return replace(resultado, relatorio=relatorio)

    async def _aplicar(
        self, conexao: ConexaoErp, unidade: LeituraUnidade, inicio: float, em: datetime
    ) -> ResultadoSincronizacao:
        try:
            regras = await self._cadastro.obter_regras(conexao.loja_id)
            leitura = unidade.para_loja(conexao.filtro_loja, regras)
            linhas, relatorio = self._preparar(leitura, inicio, conexao.ultimo_bom_importados)
            await self._registrar_leitura(conexao.loja_id, leitura, em)
            await self._estoque.substituir(conexao.loja_id, linhas)
            await self._conexoes.registrar_sincronizacao(
                conexao.loja_id, em=em, status=STATUS_OK, relatorio=relatorio
            )
            await self._commit()
        except Exception as exc:
            return await self._falhar(conexao, exc, inicio, em)
        return ResultadoSincronizacao(conexao.loja_id, STATUS_OK, relatorio)

    async def _registrar_leitura(self, loja_id: UUID, leitura: LeituraErp, em: datetime) -> None:
        """Fila de pendentes e vistos da leitura (sem vistos, grava vazio; a fila vale igual)."""
        vistos = leitura.vistos if leitura.vistos is not None else VistosErp((), ())
        await self._cadastro.registrar_leitura(loja_id, leitura.pendentes, vistos, em=em)

    def _preparar(
        self, leitura: LeituraErp, inicio: float, ultimo_bom: int | None
    ) -> tuple[list[LinhaEstoqueLocal], dict[str, Any]]:
        linhas, duplicados = _sem_duplicados(leitura.linhas)
        catalogo = normalizar_catalogo(linhas)
        linhas = catalogo.linhas
        por_motivo: Counter[MotivoDescarte] = Counter(leitura.descartes)
        if duplicados:
            por_motivo[MotivoDescarte.SKU_DUPLICADO] += duplicados
        relatorio: dict[str, Any] = {
            "lidos": leitura.lidos,
            "importados": len(linhas),
            "outra_loja": leitura.outra_loja,
            "descartados": sum(por_motivo.values()),
            "por_motivo": {motivo.value: n for motivo, n in por_motivo.items()},
            "pendentes": len(leitura.pendentes),
            "pendentes_por_motivo": _pendentes_por_motivo(leitura.pendentes),
            "queda_forte": caiu_mais_da_metade(len(linhas), ultimo_bom),
            "duracao_s": self._duracao(inicio),
            **catalogo.para_relatorio(),
        }
        if leitura.lidos == 0:
            raise _LeituraRejeitada(
                "O ERP não devolveu nenhum item para a unidade; estoque anterior mantido.",
                relatorio,
                leitura,
            )
        if not linhas:
            if leitura.pendentes:
                mensagem = (
                    f"Nenhum item entrou no estoque: {len(leitura.pendentes)} aguardam a "
                    "confirmação da loja; estoque anterior mantido."
                )
            else:
                mensagem = (
                    "Nenhum item da leitura é desta loja ou ofertável (confira o filtro da "
                    "loja); estoque anterior mantido."
                )
            raise _LeituraRejeitada(mensagem, relatorio, leitura)
        return linhas, relatorio

    async def _falhar(
        self, conexao: ConexaoErp, exc: Exception, inicio: float, em: datetime
    ) -> ResultadoSincronizacao:
        relatorio: dict[str, Any]
        status = STATUS_ERRO
        leitura_rejeitada: LeituraErp | None = None
        if isinstance(exc, _LeituraRejeitada):
            relatorio = {**exc.relatorio, "erro": str(exc)}
            leitura_rejeitada = exc.leitura
        elif isinstance(exc, ErpChaveRecusada):
            # a chave da loja foi recusada (revogada, errada): o texto do ERP nao vai ao painel
            status = STATUS_CHAVE_RECUSADA
            relatorio = {
                "erro": MENSAGEM_CHAVE_RECUSADA,
                "retentavel": False,
                "codigo": STATUS_CHAVE_RECUSADA,
                "duracao_s": self._duracao(inicio),
            }
        elif isinstance(exc, EstoqueIndisponivel):
            relatorio = {
                "erro": _mensagem_de_falha(exc),
                "retentavel": exc.retentavel,
                "duracao_s": self._duracao(inicio),
            }
            codigo = getattr(exc, "codigo", None)
            if codigo is not None:
                relatorio["codigo"] = str(codigo)
        else:
            log.exception("erro inesperado ao sincronizar a loja %s", conexao.loja_id)
            relatorio = {
                "erro": "Erro inesperado ao sincronizar; estoque anterior mantido.",
                "duracao_s": self._duracao(inicio),
            }
        # desfaz o que a tentativa tenha feito (o estoque so troca no caminho feliz) e confirma
        # apenas o status de erro
        await self._rollback()
        if leitura_rejeitada is not None:
            # estoque fica como estava, mas a fila e os vistos atualizam (a loja precisa deles)
            await self._registrar_leitura(conexao.loja_id, leitura_rejeitada, em)
        await self._conexoes.registrar_sincronizacao(
            conexao.loja_id, em=em, status=status, relatorio=relatorio
        )
        await self._commit()
        return ResultadoSincronizacao(conexao.loja_id, status, relatorio)

    def _duracao(self, inicio: float) -> float:
        return round(self._relogio.agora() - inicio, 3)


def _pendentes_por_motivo(pendentes: Sequence[Pendente]) -> dict[str, int]:
    """Quantos pendentes tem cada motivo (um item com dois motivos conta nos dois)."""
    contagem: Counter[MotivoPendencia] = Counter(m for p in pendentes for m in p.motivos)
    return {motivo.value: n for motivo, n in contagem.items()}


def _sem_duplicados(
    linhas: Sequence[LinhaEstoqueLocal],
) -> tuple[list[LinhaEstoqueLocal], int]:
    """Mantem a primeira linha de cada SKU (a constraint `loja_sku` nao aceita repeticao)."""
    vistos: set[str] = set()
    unicas: list[LinhaEstoqueLocal] = []
    for linha in linhas:
        if linha.sku in vistos:
            continue
        vistos.add(linha.sku)
        unicas.append(linha)
    return unicas, len(linhas) - len(unicas)


def _mensagem_de_falha(exc: EstoqueIndisponivel) -> str:
    texto = str(exc) or type(exc).__name__
    if exc.retentavel:
        return f"ERP indisponível no momento: {texto}"
    return f"O ERP recusou a conexão: {texto}"
