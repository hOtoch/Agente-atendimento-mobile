"""Pendencia humana de uma conversa para quem esta logado (spec 047).

Pura, sem IO. O atendente deixa a aba Conversas aberta: o que espera um humano precisa saltar
aos olhos. A pendencia depende de quem olha, porque o "visto" e por login (abrir no celular vale
no computador; o gerente abrir a conversa da Ana nao a tira do Nova dela).

- `nova`: a conversa e do vendedor do login e ele ainda nao a abriu depois da atribuicao;
- `nao_vistas`: mensagens do cliente depois do ultimo visto (so nas conversas dele);
- `aguardando_sem_vendedor`: a IA chamou um vendedor e ninguem assumiu (vale para todos);
- `nova_do_vendedor`: so para o gerente, o vendedor dono (com login) ainda nao abriu.

Atribuicao anterior a esta spec (`atribuido_em` nulo) conta como vista: ninguem comeca o dia com
dezenas de "Nova" do passado. O admin geral tem sempre a pendencia vazia.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.acesso import Papel

DONO_VENDEDOR = "vendedor"


@dataclass(frozen=True, slots=True)
class Pendencia:
    nova: bool
    """Atribuida ao vendedor do login, sem visto dele depois da atribuicao."""
    nao_vistas: int
    """Mensagens do cliente depois do ultimo visto do login (so nas atribuidas a ele)."""
    aguardando_sem_vendedor: bool
    """`dono == vendedor` e nenhum vendedor atribuido."""
    nova_do_vendedor: bool
    """So para o gerente: o vendedor dono (com login) ainda nao abriu."""

    @classmethod
    def vazia(cls) -> Pendencia:
        return cls(nova=False, nao_vistas=0, aguardando_sem_vendedor=False, nova_do_vendedor=False)


def _sem_visto_apos(atribuido_em: datetime | None, visto: datetime | None) -> bool:
    """A atribuicao existe e o login nao abriu a conversa depois dela."""
    if atribuido_em is None:
        return False
    return visto is None or visto < atribuido_em


def pendencia_de(
    *,
    papel: Papel,
    vendedor_do_login: UUID | None,
    dono: str,
    vendedor_do_lead: UUID | None,
    atribuido_em: datetime | None,
    visto_do_login: datetime | None,
    visto_do_dono: datetime | None,
    dono_tem_login: bool,
    mensagens_cliente: Sequence[datetime],
    admin: bool = False,
) -> Pendencia:
    """A pendencia da conversa para o login que pede.

    `visto_do_login` e o visto de quem pede; `visto_do_dono`, o do login do vendedor atribuido
    (so o gerente usa). `mensagens_cliente` sao os instantes das mensagens do cliente.
    """
    if admin:
        return Pendencia.vazia()
    aguardando = dono == DONO_VENDEDOR and vendedor_do_lead is None
    minha = vendedor_do_login is not None and vendedor_do_lead == vendedor_do_login

    nova = nao_vistas = 0
    if minha:
        nova = int(_sem_visto_apos(atribuido_em, visto_do_login))
        marcos = [m for m in (atribuido_em, visto_do_login) if m is not None]
        if marcos:  # sem atribuicao nem visto: tudo conta como visto
            marco = max(marcos)
            nao_vistas = sum(1 for m in mensagens_cliente if m > marco)

    nova_do_vendedor = (
        papel is Papel.GERENTE
        and vendedor_do_lead is not None
        and not minha
        and dono_tem_login
        and _sem_visto_apos(atribuido_em, visto_do_dono)
    )
    return Pendencia(
        nova=bool(nova),
        nao_vistas=nao_vistas,
        aguardando_sem_vendedor=aguardando,
        nova_do_vendedor=nova_do_vendedor,
    )


def precisa_de_voce(p: Pendencia) -> bool:
    """Entra no bloco "Precisa de voce" (e no numero do menu); `nova_do_vendedor` nao entra."""
    return p.nova or p.nao_vistas > 0 or p.aguardando_sem_vendedor
