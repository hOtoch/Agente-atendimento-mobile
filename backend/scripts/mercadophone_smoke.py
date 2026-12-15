"""Smoke do Mercado Phone de UMA loja: SO LEITURA, para a equipe diagnosticar pelo terminal.

    cd backend
    uv run python scripts/mercadophone_smoke.py --email dono@loja.com
    uv run python scripts/mercadophone_smoke.py --email dono@loja.com --unidade 4 \\
        --filtro-loja "Loja A" --filtro-loja "Loja B"
    uv run python scripts/mercadophone_smoke.py --email dono@loja.com --filtro-loja "Loja A" \\
        --conferir 3

`--email` acha a loja do dono e usa a chave que ELA guardou em Ajustes (cifrada no banco, aberta
com a `CHAVE_MESTRA_SEGREDOS` do `.env`). A unidade padrao e a da conexao salva da loja (sem
conexao, a primeira de `list_my_stores`).

O que faz: `list_my_stores` (as unidades da chave), le o inventario inteiro da unidade (uma vez)
e, para cada `--filtro-loja`, imprime quantos itens foram lidos, importados, de outra loja e
descartados por motivo, mais a duracao. Com `--conferir N`, confere ao vivo os N primeiros itens
importados (a mesma conferencia que o agente usa antes da proposta).

Nunca escreve nada no ERP: so usa ferramentas `list_*` (o teste do script garante). Nao grava nada
no banco. A chave nunca e impressa. Saida: 0 ok; 1 falha do ERP (unidade inexistente, ERP fora,
chave recusada); 2 uso ou configuracao (e-mail sem loja, loja sem chave, sem chave mestra).
Usa o banco das settings (`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.outbound.cripto.fernet import CofreFernet  # noqa: E402
from app.adapters.outbound.db.conexao_erp import RepositorioConexaoErpSql  # noqa: E402
from app.adapters.outbound.db.credencial_erp import RepositorioCredencialErpSql  # noqa: E402
from app.adapters.outbound.db.onboarding import SituacaoLojasSql  # noqa: E402
from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.adapters.outbound.mercadophone.cliente import (  # noqa: E402
    ClienteMercadoPhone,
    ErroMercadoPhone,
)
from app.adapters.outbound.mercadophone.conferencia import (  # noqa: E402
    ConferenciaItemMercadoPhone,
)
from app.adapters.outbound.mercadophone.fonte import FonteEstoqueMercadoPhone  # noqa: E402
from app.application.config.credencial_erp import (  # noqa: E402
    CofreIndisponivel,
    CredencialIlegivel,
)
from app.application.estoque_ao_vivo import SituacaoAoVivo  # noqa: E402
from app.application.estoque_erp import LeituraErp  # noqa: E402
from app.domain.cadastro_erp import RegrasCadastroErp  # noqa: E402
from app.domain.conexao_erp import ConexaoErp  # noqa: E402
from app.domain.credencial_erp import CredencialMercadoPhone, TipoCredencial  # noqa: E402
from app.domain.estoque import Condicao, ItemEstoque  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402

MENSAGEM_SEM_CHAVE = (
    "A loja ainda nao tem a chave do Mercado Phone. Cole a chave do Mercado Phone em Ajustes "
    "(painel da loja) e rode de novo. Este smoke so le dados (nao escreve nada no ERP)."
)
MENSAGEM_SEM_CHAVE_MESTRA = (
    "CHAVE_MESTRA_SEGREDOS ausente ou invalida: sem ela nao ha como abrir a chave da loja. "
    "Gere a chave mestra e ponha no .env antes."
)
MENSAGEM_CHAVE_ILEGIVEL = (
    "A chave guardada da loja nao abre com a chave mestra atual. Peca para o dono colar a chave "
    "de novo em Ajustes."
)
SEM_FILTRO = "(sem filtro)"

Saida = Callable[[str], None]


@dataclass(frozen=True, slots=True)
class ContaSmoke:
    """O que o smoke precisa da loja: a chave (None = ainda nao colou) e a unidade da conexao."""

    credencial: CredencialMercadoPhone | None
    unidade_padrao: int | None


ObterConta = Callable[[str], Awaitable[ContaSmoke | None]]
"""Acha a loja pelo e-mail do dono; None = nao existe loja com esse e-mail."""
FabricaCliente = Callable[[CredencialMercadoPhone], ClienteMercadoPhone]


def montar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Smoke do Mercado Phone de uma loja (so leitura): unidades, estoque, descartes."
    )
    parser.add_argument("--email", required=True, help="e-mail do dono da loja (usa a chave dela)")
    parser.add_argument(
        "--unidade",
        type=int,
        default=None,
        help="system_unit_id a ler (padrao: a da conexao salva da loja, senao a 1a de "
        "list_my_stores)",
    )
    parser.add_argument(
        "--filtro-loja",
        action="append",
        default=[],
        metavar="TEXTO",
        help="filtro de loja (campo obs antes de ' | '); repetivel; sem ele, nao filtra",
    )
    parser.add_argument(
        "--conferir",
        type=int,
        default=0,
        metavar="N",
        help="confere ao vivo N itens importados (so leitura, nada e gravado)",
    )
    parser.add_argument("--database-url", default=None)
    return parser


def _id_da_loja(loja: Any) -> int | None:
    if not isinstance(loja, Mapping):
        return None
    valor = loja.get("system_unit_id")
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


class _ConexaoUnica:
    """`RepositorioConexaoErp` de mentira, so para a conferencia ao vivo (nao grava nada)."""

    def __init__(self, conexao: ConexaoErp) -> None:
        self._conexao = conexao

    async def obter(self, loja_id: UUID) -> ConexaoErp | None:
        return self._conexao


def _item_de_linha(linha: Any) -> ItemEstoque:
    return ItemEstoque(
        sku=linha.sku,
        modelo=linha.modelo,
        capacidade=linha.capacidade,
        cor=linha.cor or None,
        condicao=linha.condicao,
        preco_pix=linha.preco_pix,
        quantidade=linha.quantidade,
        bateria_pct=linha.bateria_pct if linha.condicao is Condicao.SEMINOVO else None,
    )


def _imprimir_resumo(saida: Saida, rotulo: str, leitura: LeituraErp, duracao_s: float) -> None:
    saida(f"\nFiltro de loja: {rotulo}")
    saida(f"  lidos: {leitura.lidos}")
    saida(f"  importados: {len(leitura.linhas)}")
    saida(f"  outra loja: {leitura.outra_loja}")
    saida(f"  pendentes (esperam a loja): {len(leitura.pendentes)}")
    descartes = sorted(leitura.descartes.items(), key=lambda par: (-par[1], par[0].value))
    total = sum(n for _, n in descartes)
    saida(f"  descartados: {total}")
    for motivo, quantidade in descartes:
        saida(f"    {motivo.value}: {quantidade}")
    saida(f"  duracao do mapeamento: {duracao_s:.2f} s")


async def _conferir(
    saida: Saida,
    cliente: ClienteMercadoPhone,
    unidade: int,
    filtro: str | None,
    leitura: LeituraErp,
    quantidade: int,
) -> None:
    saida(f"\nConferencia ao vivo ({quantidade} itens, filtro {filtro or SEM_FILTRO}):")
    if not leitura.linhas:
        saida("  nenhum item importado para conferir.")
        return
    loja_id = uuid4()
    conexao = ConexaoErp(loja_id=loja_id, system_unit_id=unidade, filtro_loja=filtro, ativo=True)

    async def provedor(_loja_id: UUID) -> ClienteMercadoPhone:
        return cliente

    async def _regras_padrao(_loja_id: UUID) -> RegrasCadastroErp:
        return RegrasCadastroErp.padrao()

    conferencia = ConferenciaItemMercadoPhone(_ConexaoUnica(conexao), provedor, _regras_padrao)
    for posicao, linha in enumerate(leitura.linhas[:quantidade], start=1):
        inicio = time.perf_counter()
        resultado = await conferencia.conferir(loja_id, _item_de_linha(linha))
        duracao = time.perf_counter() - inicio
        situacao = resultado.situacao
        detalhe = situacao.value
        if situacao is SituacaoAoVivo.DISPONIVEL and resultado.linha is not None:
            igual = resultado.linha.preco_pix == linha.preco_pix
            detalhe += ", preco igual ao lido" if igual else ", PRECO MUDOU"
        saida(f"  {posicao}. sku {linha.sku}: {detalhe} ({duracao:.2f} s)")


async def executar(
    cliente: ClienteMercadoPhone,
    *,
    unidade: int | None,
    filtros: Sequence[str],
    conferir: int,
    saida: Saida = print,
    erro: Saida | None = None,
) -> int:
    """Roda o smoke. 0 = ok, 1 = falha (unidade inexistente, ERP fora...)."""
    erro = erro or (lambda texto: print(texto, file=sys.stderr))
    lojas_resposta = await cliente.chamar("list_my_stores", {})
    lojas = lojas_resposta.get("stores", lojas_resposta.get("items"))
    lojas = lojas if isinstance(lojas, list) else []
    ids = [i for i in (_id_da_loja(loja) for loja in lojas) if i is not None]
    if not ids:
        erro("A chave nao tem nenhuma unidade (list_my_stores veio vazio).")
        return 1

    saida(f"Unidades da chave: {len(ids)}")
    for loja in lojas:
        identificador = _id_da_loja(loja)
        nome = loja.get("name", "") if isinstance(loja, Mapping) else ""
        saida(f"  {identificador}: {nome}")

    escolhida = unidade if unidade is not None else ids[0]
    if escolhida not in ids:
        erro(f"A unidade {escolhida} nao esta entre as da chave: {ids}")
        return 1
    saida(f"\nUnidade {escolhida}: lendo o inventario inteiro (so leitura)...")

    inicio = time.perf_counter()
    inventario = await FonteEstoqueMercadoPhone(cliente).ler_unidade(escolhida)
    saida(f"Leitura completa em {time.perf_counter() - inicio:.1f} s.")

    primeira: tuple[str | None, LeituraErp] | None = None
    for filtro in filtros or [None]:
        inicio = time.perf_counter()
        leitura = inventario.para_loja(filtro, RegrasCadastroErp.padrao())
        _imprimir_resumo(saida, filtro or SEM_FILTRO, leitura, time.perf_counter() - inicio)
        if primeira is None:
            primeira = (filtro, leitura)

    if conferir > 0 and primeira is not None:
        await _conferir(saida, cliente, escolhida, primeira[0], primeira[1], conferir)
    return 0


def montar_cliente(
    http: httpx.AsyncClient, credencial: CredencialMercadoPhone, url: str | None = None
) -> ClienteMercadoPhone:
    """Cliente da loja: chave `mpk_` no header, token `mpl_` na query."""
    return ClienteMercadoPhone(
        http,
        url or get_settings().mercadophone_mcp_url,
        credencial.valor,
        via_header=credencial.tipo is TipoCredencial.CHAVE,
    )


def obter_conta_sql(database_url: str, chave_mestra: str | None) -> ObterConta:
    """Busca a loja do e-mail no banco; abre a chave com a chave mestra (so leitura, sem commit)."""

    async def obter(email: str) -> ContaSmoke | None:
        engine = criar_engine(database_url)
        try:
            async with criar_session_factory(engine)() as session:
                loja_id = await SituacaoLojasSql(session).por_email(email)
                if loja_id is None:
                    return None
                credencial = await RepositorioCredencialErpSql(
                    session, CofreFernet(chave_mestra)
                ).obter(loja_id)
                conexao = await RepositorioConexaoErpSql(session).obter(loja_id)
                return ContaSmoke(
                    credencial=credencial,
                    unidade_padrao=conexao.system_unit_id if conexao else None,
                )
        finally:
            await engine.dispose()

    return obter


async def rodar(
    args: argparse.Namespace, obter_conta: ObterConta, fabrica: FabricaCliente | None
) -> int:
    try:
        conta = await obter_conta(args.email)
    except CofreIndisponivel:
        print(MENSAGEM_SEM_CHAVE_MESTRA, file=sys.stderr)
        return 2
    except CredencialIlegivel:
        print(MENSAGEM_CHAVE_ILEGIVEL, file=sys.stderr)
        return 2
    if conta is None:
        print(f"Erro: nao ha loja com o e-mail {args.email.strip().lower()}.", file=sys.stderr)
        return 2
    if conta.credencial is None:
        print(MENSAGEM_SEM_CHAVE, file=sys.stderr)
        return 2
    unidade = args.unidade if args.unidade is not None else conta.unidade_padrao
    try:
        if fabrica is not None:
            cliente = fabrica(conta.credencial)
            return await executar(
                cliente, unidade=unidade, filtros=args.filtro_loja, conferir=args.conferir
            )
        async with httpx.AsyncClient() as http:
            cliente = montar_cliente(http, conta.credencial)
            return await executar(
                cliente, unidade=unidade, filtros=args.filtro_loja, conferir=args.conferir
            )
    except ErroMercadoPhone as exc:
        print(f"Falha ao falar com o Mercado Phone: {exc}", file=sys.stderr)
        return 1


def main(
    argv: Sequence[str] | None = None,
    *,
    obter_conta: ObterConta | None = None,
    cliente_factory: FabricaCliente | None = None,
) -> int:
    args = montar_parser().parse_args(argv)
    if obter_conta is None:
        config = get_settings()
        obter_conta = obter_conta_sql(
            args.database_url or config.database_url, config.chave_mestra_segredos
        )
    return asyncio.run(rodar(args, obter_conta, cliente_factory))


if __name__ == "__main__":
    raise SystemExit(main())
