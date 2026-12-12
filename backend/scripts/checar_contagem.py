"""Checagem pos-teste de carga: o que o k6 enviou x o que esta no banco.

    cd backend
    uv run python scripts/checar_contagem.py --k6-json ../infra/k6/saida/eventos.json \\
        --database-url postgresql+asyncpg://... --loja-id <uuid> --prefixo carga-

Compara os ids de WhatsApp unicos que o k6 mandou (metrica `msg_enviada`, uma por requisicao)
com `mensagens.id_externo` (`<loja>:<id>`) das mensagens de entrada. Falha (codigo 1) se:

- perdida: o webhook respondeu 2xx e a mensagem nao esta no banco;
- duplicada: o mesmo id aparece mais de uma vez no banco (inclusive apos reentrega);
- inesperada: ha no banco um id com o prefixo do teste que o k6 nunca enviou.

Requisicao sem 2xx (5xx, timeout) nao e perda: a Evolution reenviaria; fica em `rejeitadas`.
Tambem confere, por lead (so os do teste), que:

- toda mensagem do cliente tem resposta: uma saida ou um handoff (evento `handoff`) gravado
  na mesma hora ou depois dela. A rajada de mensagens simultaneas (cenario k6
  `primeiras_simultaneas`) pode ser respondida por uma saida so, depois do debounce;
- existe uma conversa so por lead (primeiras mensagens simultaneas do mesmo contato nao
  criam conversas duplicadas).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

METRICA = "msg_enviada"


@dataclass(frozen=True, slots=True)
class Envio:
    """Uma requisicao do k6 ao webhook."""

    id_wa: str
    status: int
    resultado: str


@dataclass(slots=True)
class Relatorio:
    requisicoes: int = 0
    enviados_unicos: int = 0
    reentregas: int = 0
    aceitos: int = 0
    no_banco: int = 0
    perdidas: list[str] = field(default_factory=list)
    duplicadas: list[str] = field(default_factory=list)
    inesperadas: list[str] = field(default_factory=list)
    rejeitadas: list[str] = field(default_factory=list)
    conversas_sem_resposta: int | None = None

    @property
    def ok(self) -> bool:
        return not (self.perdidas or self.duplicadas or self.inesperadas)


@dataclass(frozen=True, slots=True)
class MensagemDoLead:
    """Mensagem gravada no banco (`direcao` e `entrada` ou `saida`)."""

    lead_id: str
    conversa_id: str
    direcao: str
    criado_em: datetime


@dataclass(frozen=True, slots=True)
class HandoffDoLead:
    """Evento `handoff`: a conversa passou para a equipe."""

    lead_id: str
    criado_em: datetime


@dataclass(slots=True)
class RelatorioRespostas:
    leads: int = 0
    mensagens_cliente: int = 0
    sem_resposta: dict[str, int] = field(default_factory=dict)
    """lead -> quantas mensagens do cliente ficaram sem saida nem handoff depois delas."""
    leads_com_varias_conversas: dict[str, int] = field(default_factory=dict)
    """lead -> quantas conversas ele tem (deveria ser 1)."""

    @property
    def ok(self) -> bool:
        return not (self.sem_resposta or self.leads_com_varias_conversas)


def checar_respostas(
    mensagens: Iterable[MensagemDoLead], handoffs: Iterable[HandoffDoLead]
) -> RelatorioRespostas:
    """Toda mensagem do cliente tem resposta e cada lead tem uma conversa so.

    Funcao pura. "Resposta" = uma saida ou um handoff do mesmo lead com `criado_em` igual ou
    posterior ao da mensagem (igual: o handoff de midia nao suportada nasce na mesma transacao).
    """
    entradas: dict[str, list[datetime]] = {}
    respostas: dict[str, list[datetime]] = {}
    conversas: dict[str, set[str]] = {}
    for m in mensagens:
        conversas.setdefault(m.lead_id, set()).add(m.conversa_id)
        if m.direcao == "entrada":
            entradas.setdefault(m.lead_id, []).append(m.criado_em)
        elif m.direcao == "saida":
            respostas.setdefault(m.lead_id, []).append(m.criado_em)
    for h in handoffs:
        respostas.setdefault(h.lead_id, []).append(h.criado_em)

    r = RelatorioRespostas(
        leads=len(conversas), mensagens_cliente=sum(len(v) for v in entradas.values())
    )
    for lead, instantes in sorted(entradas.items()):
        ultima_resposta = max(respostas.get(lead, []), default=None)
        faltam = sum(1 for t in instantes if ultima_resposta is None or ultima_resposta < t)
        if faltam:
            r.sem_resposta[lead] = faltam
    r.leads_com_varias_conversas = {
        lead: len(ids) for lead, ids in sorted(conversas.items()) if len(ids) > 1
    }
    return r


def formatar_respostas(r: RelatorioRespostas) -> str:
    linhas = [
        f"leads do teste ............. {r.leads}",
        f"mensagens do cliente ....... {r.mensagens_cliente}",
        f"sem resposta ............... {sum(r.sem_resposta.values())}",
        f"leads com varias conversas . {len(r.leads_com_varias_conversas)}",
    ]
    for nome, dados in (
        ("leads com mensagem sem resposta", r.sem_resposta),
        ("leads com varias conversas", r.leads_com_varias_conversas),
    ):
        if dados:
            itens = [f"{lead} ({n})" for lead, n in list(dados.items())[:20]]
            linhas.append(f"{nome}: {', '.join(itens)}{' ...' if len(dados) > 20 else ''}")
    linhas.append(
        "RESPOSTAS: OK (toda mensagem respondida, uma conversa por lead)"
        if r.ok
        else "RESPOSTAS: FALHOU"
    )
    return "\n".join(linhas)


def _aceita(envio: Envio) -> bool:
    return 200 <= envio.status < 300


def comparar(envios: Iterable[Envio], ids_no_banco: Sequence[str]) -> Relatorio:
    lista = list(envios)
    enviados = {e.id_wa for e in lista}
    aceitos = {e.id_wa for e in lista if _aceita(e)}
    banco = Counter(ids_no_banco)
    r = Relatorio(
        requisicoes=len(lista),
        enviados_unicos=len(enviados),
        reentregas=len(lista) - len(enviados),
        aceitos=len(aceitos),
        no_banco=len(banco),
    )
    r.perdidas = sorted(aceitos - banco.keys())
    r.duplicadas = sorted(i for i, n in banco.items() if n > 1)
    r.inesperadas = sorted(banco.keys() - enviados)
    r.rejeitadas = sorted(enviados - aceitos - banco.keys())
    return r


def ler_eventos_k6(linhas: Iterable[str]) -> list[Envio]:
    """Le o NDJSON de `k6 --out json=...` e devolve um `Envio` por ponto de `msg_enviada`."""
    envios: list[Envio] = []
    for linha in linhas:
        linha = linha.strip()
        if not linha:
            continue
        try:
            evento = json.loads(linha)
        except ValueError:
            continue
        if evento.get("type") != "Point" or evento.get("metric") != METRICA:
            continue
        tags = evento.get("data", {}).get("tags", {})
        try:
            status = int(tags.get("status", 0))
        except (TypeError, ValueError):
            status = 0
        envios.append(
            Envio(
                id_wa=str(tags.get("id_wa", "")),
                status=status,
                resultado=str(tags.get("resultado", "")),
            )
        )
    return envios


def formatar(r: Relatorio) -> str:
    linhas = [
        f"requisicoes do k6 .......... {r.requisicoes}",
        f"ids unicos enviados ........ {r.enviados_unicos}",
        f"reentregas (mesmo id) ...... {r.reentregas}",
        f"ids aceitos (2xx) .......... {r.aceitos}",
        f"ids no banco ............... {r.no_banco}",
        f"rejeitadas (sem 2xx) ....... {len(r.rejeitadas)}",
        f"perdidas ................... {len(r.perdidas)}",
        f"duplicadas ................. {len(r.duplicadas)}",
        f"inesperadas ................ {len(r.inesperadas)}",
    ]
    if r.conversas_sem_resposta is not None:
        linhas.append(f"conversas sem resposta ..... {r.conversas_sem_resposta}")
    for nome, ids in (
        ("perdidas", r.perdidas),
        ("duplicadas", r.duplicadas),
        ("inesperadas", r.inesperadas),
    ):
        if ids:
            linhas.append(f"{nome}: {', '.join(ids[:20])}{' ...' if len(ids) > 20 else ''}")
    linhas.append(
        "RESULTADO: OK (nenhuma perdida, nenhuma duplicada)" if r.ok else "RESULTADO: FALHOU"
    )
    return "\n".join(linhas)


def executar(
    arquivo_k6: Path,
    ids_no_banco: Sequence[str],
    conversas_sem_resposta: int | None = None,
    respostas: RelatorioRespostas | None = None,
) -> int:
    with arquivo_k6.open(encoding="utf-8") as f:
        envios = ler_eventos_k6(f)
    relatorio = comparar(envios, ids_no_banco)
    relatorio.conversas_sem_resposta = conversas_sem_resposta
    print(formatar(relatorio))
    ok = relatorio.ok
    if respostas is not None:
        print(formatar_respostas(respostas))
        ok = ok and respostas.ok
    return 0 if ok else 1


async def ler_do_banco(
    database_url: str, loja_id: str, prefixo: str
) -> tuple[list[str], int, RelatorioRespostas]:
    """`(ids de WhatsApp de entrada, conversas sem resposta, relatorio de respostas por lead)`."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    padrao = f"{loja_id}:{prefixo}%"
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            linhas = await conn.execute(
                text(
                    "SELECT id_externo FROM mensagens "
                    "WHERE canal = 'whatsapp' AND direcao = 'entrada' AND id_externo LIKE :p"
                ),
                {"p": padrao},
            )
            ids = [str(i).split(":", 1)[1] for (i,) in linhas]
            sem_resposta = await conn.execute(
                text(
                    "SELECT count(*) FROM conversas c WHERE EXISTS ("
                    "  SELECT 1 FROM mensagens m WHERE m.conversa_id = c.id "
                    "AND m.id_externo LIKE :p"
                    ") AND (SELECT m2.direcao FROM mensagens m2 WHERE m2.conversa_id = c.id "
                    "       ORDER BY m2.criado_em DESC LIMIT 1) = 'entrada'"
                ),
                {"p": padrao},
            )
            # Leads do teste: os que tem alguma entrada com o prefixo. Depois, todas as
            # mensagens deles (as saidas nao carregam o prefixo) e os handoffs.
            msgs = await conn.execute(
                text(
                    "SELECT c.lead_id, m.conversa_id, m.direcao, m.criado_em "
                    "FROM mensagens m JOIN conversas c ON c.id = m.conversa_id "
                    "WHERE c.lead_id IN ("
                    "  SELECT c2.lead_id FROM conversas c2 JOIN mensagens m2 "
                    "  ON m2.conversa_id = c2.id WHERE m2.id_externo LIKE :p)"
                ),
                {"p": padrao},
            )
            mensagens = [
                MensagemDoLead(str(lead), str(conversa), str(direcao), criado_em)
                for lead, conversa, direcao, criado_em in msgs
            ]
            ev = await conn.execute(
                text(
                    "SELECT e.lead_id, e.criado_em FROM eventos e WHERE e.tipo = 'handoff' "
                    "AND e.lead_id IN ("
                    "  SELECT c2.lead_id FROM conversas c2 JOIN mensagens m2 "
                    "  ON m2.conversa_id = c2.id WHERE m2.id_externo LIKE :p)"
                ),
                {"p": padrao},
            )
            handoffs = [HandoffDoLead(str(lead), criado_em) for lead, criado_em in ev]
            return ids, int(sem_resposta.scalar_one()), checar_respostas(mensagens, handoffs)
    finally:
        await engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--k6-json", type=Path, required=True, help="saida `k6 --out json=...`")
    p.add_argument("--database-url", required=True)
    p.add_argument("--loja-id", required=True)
    p.add_argument("--prefixo", required=True, help="prefixo dos ids de WhatsApp do teste")
    a = p.parse_args(argv)
    ids, sem_resposta, respostas = asyncio.run(ler_do_banco(a.database_url, a.loja_id, a.prefixo))
    return executar(a.k6_json, ids, sem_resposta, respostas)


if __name__ == "__main__":
    sys.exit(main())
