"""Cadastro do ERP de uma loja: regras e fila de pendentes, pelo terminal (roda na VPS).

    cd backend
    uv run python scripts/cadastro_erp.py --email dono@loja.com --ver
    uv run python scripts/cadastro_erp.py --email dono@loja.com --pendentes
    uv run python scripts/cadastro_erp.py --email dono@loja.com \\
        --tipo-celular ANDROID --tipo-celular IOS
    uv run python scripts/cadastro_erp.py --email dono@loja.com \\
        --disponivel "DISPONIVEL." --indisponivel RESERVADO
    uv run python scripts/cadastro_erp.py --email dono@loja.com --confirmar 1234
    uv run python scripts/cadastro_erp.py --email dono@loja.com --confirmar-sugestoes [--sim]
    uv run python scripts/cadastro_erp.py --email dono@loja.com --nao-celular 1234

Nao fala com o ERP: trabalha so com o que a ultima sincronizacao guardou.
- `--ver`: regras da loja, tipos e textos de disponibilidade vistos no ERP (com contagem e
  exemplos), pendentes por motivo e alertas;
- `--tipo-celular`, `--tipo-fora`, `--disponivel`, `--indisponivel` (repetiveis): ensinam um tipo
  ou um texto de disponibilidade e resolvem toda a fila que dependia dele;
- `--pendentes`: a fila, com a sugestao da IA e a situacao dela;
- `--confirmar ERP_ID`: aceita a sugestao da IA como esta (recusa se faltar campo);
- `--confirmar-sugestoes`: confirma todas as sugestoes completas, mostrando cada uma. Sem `--sim`
  so lista o que faria;
- `--nao-celular ERP_ID`: tira o item da fila e o ignora nas proximas leituras.
As mudancas rodam antes das listagens; cada acao fecha a propria transacao.
Saida 0 ok; 2 uso errado, e-mail sem loja, loja sem conexao com o ERP, ou item que nao da para
resolver. Usa o banco das settings (`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.application.cadastro_erp import (  # noqa: E402
    CasosCadastroErp,
    ConfirmacaoIncompleta,
    LojaSemConexaoErp,
    PendenteJaResolvido,
    ResultadoCadastro,
    ResumoCadastro,
)
from app.domain.cadastro_erp import (  # noqa: E402
    AlertaErp,
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    MotivoPendencia,
    NaoECelular,
    PendenteGuardado,
    StatusSugestao,
    TextoVisto,
)
from app.domain.cadastro_erp_traducao import normalizar_texto  # noqa: E402
from app.infra.cadastro_erp import montar_casos_cadastro_erp  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402

SEM_VALOR = "—"

ROTULOS_MOTIVO: dict[MotivoPendencia, str] = {
    MotivoPendencia.TIPO_NAO_CLASSIFICADO: "tipo não classificado",
    MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA: "disponibilidade não classificada",
    MotivoPendencia.MODELO_INCERTO: "modelo incerto",
    MotivoPendencia.MARCA_INCERTA: "marca incerta",
    MotivoPendencia.CAPACIDADE_INCERTA: "capacidade incerta",
    MotivoPendencia.ESTADO_INCERTO: "estado incerto",
}
ROTULOS_ALERTA: dict[AlertaErp, str] = {
    AlertaErp.NADA_IMPORTADO: "a última leitura não importou nenhum aparelho",
    AlertaErp.QUEDA_FORTE: "a última leitura trouxe menos da metade do que vinha entrando",
    AlertaErp.PENDENTES_ANTIGOS: "há pendentes esperando há mais de 1 dia",
}
ROTULOS_SUGESTAO: dict[StatusSugestao | None, str] = {
    None: "sem sugestão (ainda não analisado)",
    StatusSugestao.SUGERIDA: "sugerida",
    StatusSugestao.INVALIDA: "sugestão inválida (descartada)",
    StatusSugestao.ERRO: "sem sugestão (erro da IA, tenta de novo)",
    StatusSugestao.TETO: "sem sugestão (teto diário da IA)",
}
# precisam ser classificados antes: confirmar o modelo sozinho nao resolve
_PRECISAM_CLASSIFICAR = (
    MotivoPendencia.TIPO_NAO_CLASSIFICADO,
    MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA,
)
_DICA_CLASSIFICAR = (
    "Classifique antes com --tipo-celular/--tipo-fora (tipo) ou --disponivel/--indisponivel "
    "(disponibilidade)."
)


def _motivos(motivos: Sequence[MotivoPendencia]) -> str:
    return ", ".join(ROTULOS_MOTIVO[m] for m in motivos)


def _descricao(g: PendenteGuardado) -> str:
    item = g.pendente.item
    texto = " ".join((item.modelo_texto or item.descricao or SEM_VALOR).split())
    return texto if len(texto) <= 70 else texto[:67] + "..."


def _sugestao_txt(g: PendenteGuardado) -> str:
    s = g.sugestao
    if s is None:
        return SEM_VALOR
    partes = [
        s.modelo,
        s.marca or "marca ?",
        str(s.capacidade) if s.capacidade is not None else "capacidade ?",
        s.condicao.value if s.condicao is not None else "estado ?",
        s.cor or "cor ?",
    ]
    return " | ".join(partes)


def _tabela(cabecalho: Sequence[str], linhas: Sequence[Sequence[str]]) -> str:
    larguras = [max(len(c[i]) for c in [cabecalho, *linhas]) for i in range(len(cabecalho))]
    return "\n".join(
        "  ".join(celula.ljust(larguras[i]) for i, celula in enumerate(linha)).rstrip()
        for linha in [cabecalho, *linhas]
    )


def _imprimir_vistos(
    titulo: str, vistos: Sequence[TextoVisto], situacao: dict[str, str], padrao: str
) -> None:
    print(f"\n{titulo}:")
    if not vistos:
        print("  nenhum")
        return
    linhas = [
        [
            v.texto,
            str(v.quantidade),
            str(v.parecem_celular),
            situacao.get(normalizar_texto(v.texto), padrao),
            "; ".join(v.exemplos) or SEM_VALOR,
        ]
        for v in vistos
    ]
    cabecalho = ["Texto", "Itens", "Parecem celular", "Situação", "Exemplos"]
    for linha in _tabela(cabecalho, linhas).splitlines():
        print("  " + linha)


def _imprimir_ver(email: str, resumo: ResumoCadastro) -> None:
    regras = resumo.regras
    print(f"Cadastro do ERP de {email}")
    print("\nRegras da loja:")
    print(f"  Tipos que são celular: {', '.join(sorted(regras.tipos_celular)) or SEM_VALOR}")
    print(f"  Tipos que não são: {', '.join(sorted(regras.tipos_fora)) or SEM_VALOR}")
    print(f"  Disponibilidade = à venda: {', '.join(sorted(regras.disponiveis)) or SEM_VALOR}")
    print(
        f"  Disponibilidade = fora de venda: {', '.join(sorted(regras.indisponiveis)) or SEM_VALOR}"
    )
    print(
        f"  Modelos confirmados: {len(regras.modelos)}; correções por item: "
        f"{len(regras.correcoes)}; itens ignorados: {len(regras.ignorados)}"
    )
    if resumo.vistos is None:
        print("\nNenhuma leitura do ERP guardada ainda (espere a próxima sincronização).")
    else:
        tipos = {t: "celular" for t in regras.tipos_celular} | {
            t: "fora" for t in regras.tipos_fora
        }
        _imprimir_vistos("Tipos vistos no ERP", resumo.vistos.tipos, tipos, "NÃO CLASSIFICADO")
        dispon = {t: "à venda" for t in regras.disponiveis} | {
            t: "fora de venda" for t in regras.indisponiveis
        }
        _imprimir_vistos(
            "Disponibilidades vistas no ERP",
            resumo.vistos.disponibilidades,
            dispon,
            "NÃO CLASSIFICADA",
        )
    total = len(resumo.pendentes)
    print(f"\nPendentes: {total}")
    por_motivo: Counter[MotivoPendencia] = Counter(
        m for g in resumo.pendentes for m in g.pendente.motivos
    )
    for motivo in MotivoPendencia:
        if por_motivo[motivo]:
            print(f"  {ROTULOS_MOTIVO[motivo]}: {por_motivo[motivo]}")
    print("\nAlertas:")
    if not resumo.alertas:
        print("  nenhum")
    for alerta in AlertaErp:
        if alerta in resumo.alertas:
            print(f"  - {ROTULOS_ALERTA[alerta]}")


def _imprimir_pendentes(pendentes: Sequence[PendenteGuardado]) -> None:
    if not pendentes:
        print("Nenhum pendente.")
        return
    for g in pendentes:
        item = g.pendente.item
        print(f"{item.erp_produto_id}  {item.sku}  {_descricao(g)}")
        print(f"    motivos: {_motivos(g.pendente.motivos)}")
        print(f"    sugestão: {_sugestao_txt(g)}  [{ROTULOS_SUGESTAO[g.status_sugestao]}]")


def _faltando(g: PendenteGuardado) -> list[str]:
    """Campos que a sugestao (e o que ja estava certo no item) nao preenchem."""
    s, parcial = g.sugestao, g.pendente.parcial
    if s is None or g.status_sugestao is not StatusSugestao.SUGERIDA:
        return ["sugestão"]
    campos = {
        "modelo": s.modelo or parcial.modelo,
        "marca": s.marca or parcial.marca,
        "capacidade": s.capacidade or parcial.capacidade,
        "estado": s.condicao or parcial.condicao,
    }
    return [nome for nome, valor in campos.items() if not valor]


def _confirmacao(g: PendenteGuardado) -> Confirmar:
    """A decisao que aceita a sugestao como esta (o que faltar vem do que ja estava certo)."""
    s, parcial = g.sugestao, g.pendente.parcial
    assert s is not None
    modelo = s.modelo or parcial.modelo
    marca = s.marca or parcial.marca
    capacidade = s.capacidade or parcial.capacidade
    condicao = s.condicao or parcial.condicao
    assert modelo and marca and capacidade is not None and condicao is not None
    return Confirmar(
        erp_produto_id=g.pendente.item.erp_produto_id,
        modelo=modelo,
        marca=marca,
        capacidade=capacidade,
        condicao=condicao,
        cor=s.cor or parcial.cor,
    )


def _resumo_resultado(r: ResultadoCadastro) -> str:
    return (
        f"entraram no estoque: {r.entraram}; saíram da fila: {r.descartados}; "
        f"ainda pendentes: {r.pendentes}"
    )


@dataclass(slots=True)
class _Execucao:
    casos: CasosCadastroErp
    email: str
    loja_id: UUID
    erros: int = 0

    def erro(self, mensagem: str) -> None:
        print(f"Erro: {mensagem}", file=sys.stderr)
        self.erros += 1


async def _classificar(ex: _Execucao, args: argparse.Namespace) -> None:
    decisoes = (
        [ClassificarTipo(t, celular=True) for t in args.tipo_celular]
        + [ClassificarTipo(t, celular=False) for t in args.tipo_fora]
        + [ClassificarDisponibilidade(t, a_venda=True) for t in args.disponivel]
        + [ClassificarDisponibilidade(t, a_venda=False) for t in args.indisponivel]
    )
    for decisao in decisoes:
        resultado = await ex.casos.classificar.executar(ex.loja_id, decisao)
        if isinstance(decisao, ClassificarTipo):
            texto = f"tipo {decisao.tipo!r} {'é celular' if decisao.celular else 'não é celular'}"
        else:
            texto = (
                f"disponibilidade {decisao.texto!r} "
                f"{'está à venda' if decisao.a_venda else 'está fora de venda'}"
            )
        print(f"Regra salva: {texto}. {_resumo_resultado(resultado)}.")


async def _confirmar_um(ex: _Execucao, g: PendenteGuardado) -> bool:
    item = g.pendente.item
    erp_id = item.erp_produto_id
    faltando = _faltando(g)
    if faltando:
        ex.erro(f"item {erp_id} ({item.sku}): falta {', '.join(faltando)} na sugestão da IA.")
        return False
    try:
        resultado = await ex.casos.resolver.executar(ex.loja_id, erp_id, _confirmacao(g))
    except PendenteJaResolvido:
        print(f"Item {erp_id}: já resolvido por uma confirmação anterior.")
        return True
    except ConfirmacaoIncompleta as exc:
        extra = (
            f" {_DICA_CLASSIFICAR}" if any(m in _PRECISAM_CLASSIFICAR for m in exc.motivos) else ""
        )
        ex.erro(
            f"item {erp_id} ({item.sku}) ainda ficaria pendente: {_motivos(exc.motivos)}.{extra}"
        )
        return False
    print(f"Confirmado {erp_id} ({item.sku}): {_sugestao_txt(g)}. {_resumo_resultado(resultado)}.")
    return True


async def _por_id(ex: _Execucao, erp_id: int) -> PendenteGuardado | None:
    resumo = await ex.casos.consultar.executar(ex.loja_id)
    for g in resumo.pendentes:
        if g.pendente.item.erp_produto_id == erp_id:
            return g
    ex.erro(f"o item {erp_id} não está na fila de pendentes (já resolvido?).")
    return None


async def _nao_celular(ex: _Execucao, erp_id: int) -> None:
    try:
        await ex.casos.resolver.executar(ex.loja_id, erp_id, NaoECelular(erp_id))
    except PendenteJaResolvido:
        ex.erro(f"o item {erp_id} não está na fila de pendentes (já resolvido?).")
        return
    print(f"Item {erp_id} marcado como não é celular.")


async def _confirmar_sugestoes(ex: _Execucao, sim: bool) -> None:
    resumo = await ex.casos.consultar.executar(ex.loja_id)
    prontas: list[PendenteGuardado] = []
    puladas = 0
    for g in resumo.pendentes:
        if _faltando(g):
            puladas += 1
        elif any(m in _PRECISAM_CLASSIFICAR for m in g.pendente.motivos):
            puladas += 1
            print(
                f"Pulado {g.pendente.item.erp_produto_id} ({g.pendente.item.sku}): "
                f"{_motivos(g.pendente.motivos)}. {_DICA_CLASSIFICAR}"
            )
        else:
            prontas.append(g)
    if not prontas:
        print(
            f"Nenhuma sugestão completa para confirmar ({puladas} pendente(s) sem sugestão usável)."
        )
        return
    print(f"Sugestões completas: {len(prontas)} (puladas: {puladas}).")
    for g in prontas:
        item = g.pendente.item
        print(f"  {item.erp_produto_id}  {item.sku}  {_descricao(g)}\n      -> {_sugestao_txt(g)}")
    if not sim:
        print("Nada foi alterado. Rode de novo com --sim para confirmar todas.")
        return
    for g in prontas:
        await _confirmar_um(ex, g)


async def rodar(args: argparse.Namespace, casos: CasosCadastroErp) -> int:
    """Executa as acoes pedidas (mudancas antes das listagens). Devolve o codigo de saida."""
    email = args.email.strip().lower()
    loja_id = await casos.lojas.por_email(email)
    if loja_id is None:
        print(f"Erro: nenhuma loja com o e-mail {email}.", file=sys.stderr)
        return 2
    if await casos.conexoes.obter(loja_id) is None:
        print(
            f"Erro: a loja de {email} ainda não tem conexão com o ERP configurada.",
            file=sys.stderr,
        )
        return 2
    ex = _Execucao(casos, email, loja_id)
    try:
        await _classificar(ex, args)
        for erp_id in args.nao_celular:
            await _nao_celular(ex, erp_id)
        for erp_id in args.confirmar:
            guardado = await _por_id(ex, erp_id)
            if guardado is not None:
                await _confirmar_um(ex, guardado)
        if args.confirmar_sugestoes:
            await _confirmar_sugestoes(ex, args.sim)
        if args.pendentes or args.ver:
            resumo = await casos.consultar.executar(loja_id)
            if args.pendentes:
                _imprimir_pendentes(resumo.pendentes)
            if args.ver:
                _imprimir_ver(email, resumo)
    except LojaSemConexaoErp:  # pragma: no cover - conferida acima
        print("Erro: a loja não tem conexão com o ERP.", file=sys.stderr)
        return 2
    return 2 if ex.erros else 0


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Regras e fila de pendentes do cadastro do ERP de uma loja."
    )
    parser.add_argument("--email", required=True, help="e-mail do dono da loja")
    parser.add_argument("--ver", action="store_true", help="regras, vistos, pendentes e alertas")
    parser.add_argument("--pendentes", action="store_true", help="lista a fila com a sugestão")
    parser.add_argument(
        "--tipo-celular", action="append", default=[], metavar="TEXTO", help="tipo que é celular"
    )
    parser.add_argument(
        "--tipo-fora", action="append", default=[], metavar="TEXTO", help="tipo que não é celular"
    )
    parser.add_argument(
        "--disponivel", action="append", default=[], metavar="TEXTO", help="texto = à venda"
    )
    parser.add_argument(
        "--indisponivel",
        action="append",
        default=[],
        metavar="TEXTO",
        help="texto = fora de venda",
    )
    parser.add_argument(
        "--confirmar",
        action="append",
        default=[],
        type=int,
        metavar="ERP_ID",
        help="aceita a sugestão da IA para o item",
    )
    parser.add_argument(
        "--confirmar-sugestoes",
        action="store_true",
        help="confirma todas as sugestões completas (sem --sim só lista)",
    )
    parser.add_argument("--sim", action="store_true", help="com --confirmar-sugestoes: confirma")
    parser.add_argument(
        "--nao-celular",
        action="append",
        default=[],
        type=int,
        metavar="ERP_ID",
        help="tira o item da fila e o ignora",
    )
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos e confere as combinacoes (erro de uso sai com codigo 2)."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    if args.sim and not args.confirmar_sugestoes:
        parser.error("--sim só vale junto com --confirmar-sugestoes")
    acoes = (
        args.ver,
        args.pendentes,
        args.tipo_celular,
        args.tipo_fora,
        args.disponivel,
        args.indisponivel,
        args.confirmar,
        args.confirmar_sugestoes,
        args.nao_celular,
    )
    if not any(acoes):
        parser.error("informe ao menos uma ação (--ver, --pendentes, --tipo-celular, ...)")
    return args


async def executar(argv: Sequence[str] | None = None, database_url: str | None = None) -> int:
    args = analisar(argv)
    url = database_url or args.database_url or get_settings().database_url
    engine = criar_engine(url)
    try:
        async with criar_session_factory(engine)() as session:
            try:
                codigo = await rodar(args, montar_casos_cadastro_erp(session))
                await session.rollback()  # leituras e o que sobrou sem commit
                return codigo
            except BaseException:
                await session.rollback()
                raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
