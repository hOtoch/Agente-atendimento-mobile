"""Pendencia humana de uma conversa para quem esta logado (spec 047, EQ-338).

Tabela do PRD: Nova (atribuida e nunca aberta), nao vistas (mensagens do cliente depois do
ultimo visto), aguardando sem vendedor e "Nova (Ana)" do gerente. O visto e por login.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.acesso import Papel
from app.domain.pendencia import Pendencia, pendencia_de, precisa_de_voce

ANA = uuid4()
BRUNO = uuid4()
T0 = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)


def _min(n: int) -> datetime:
    return T0 + timedelta(minutes=n)


def _ana(**kw: object) -> Pendencia:
    """A Ana (vendedora) olhando uma conversa dela, com o padrao de uma conversa com a IA."""
    base: dict[str, object] = {
        "papel": Papel.VENDEDOR,
        "vendedor_do_login": ANA,
        "dono": "ia",
        "vendedor_do_lead": ANA,
        "atribuido_em": _min(0),
        "visto_do_login": None,
        "visto_do_dono": None,
        "dono_tem_login": True,
        "mensagens_cliente": [],
    }
    base.update(kw)
    return pendencia_de(**base)  # type: ignore[arg-type]


def test_atribuida_e_nunca_aberta_e_nova() -> None:
    p = _ana()
    assert p.nova and p.nao_vistas == 0 and not p.aguardando_sem_vendedor
    assert precisa_de_voce(p)


def test_depois_de_abrir_deixa_de_ser_nova_e_sai_do_bloco() -> None:
    p = _ana(visto_do_login=_min(5))
    assert not p.nova
    assert not precisa_de_voce(p)


def test_conta_mensagens_do_cliente_depois_do_visto() -> None:
    p = _ana(visto_do_login=_min(5), mensagens_cliente=[_min(1), _min(6), _min(7), _min(8)])
    assert p.nao_vistas == 3 and not p.nova
    assert precisa_de_voce(p)


def test_mensagem_no_mesmo_instante_do_visto_conta_como_vista() -> None:
    assert _ana(visto_do_login=_min(5), mensagens_cliente=[_min(5)]).nao_vistas == 0


def test_nova_sem_visto_conta_so_as_mensagens_depois_da_atribuicao() -> None:
    p = _ana(mensagens_cliente=[_min(-30), _min(-1), _min(2), _min(3)])
    assert p.nova and p.nao_vistas == 2


def test_reatribuida_depois_do_visto_volta_a_ser_nova_sem_contar_o_passado() -> None:
    """Abriu, a conversa saiu dela e voltou: Nova de novo e so o que veio depois conta."""
    p = _ana(atribuido_em=_min(20), visto_do_login=_min(5), mensagens_cliente=[_min(10), _min(21)])
    assert p.nova and p.nao_vistas == 1


def test_visto_de_outro_login_nao_conta() -> None:
    """O gerente ou o admin abrir a conversa da Ana nao a tira do Nova dela (so o visto da Ana).

    O chamador passa o visto do login de quem pede; o visto do dono so alimenta o gerente.
    """
    p = _ana(visto_do_login=None, visto_do_dono=_min(9))
    assert p.nova


def test_atribuicao_antiga_conta_como_vista() -> None:
    """Sem `atribuido_em` (antes da spec) ninguem comeca o dia com dezenas de Nova."""
    p = _ana(atribuido_em=None)
    assert not p.nova and p.nao_vistas == 0
    assert not precisa_de_voce(p)


def test_atribuicao_antiga_conta_so_depois_do_primeiro_visto() -> None:
    p = _ana(
        atribuido_em=None,
        visto_do_login=_min(5),
        mensagens_cliente=[_min(-100), _min(4), _min(6)],
    )
    assert p.nao_vistas == 1 and not p.nova


def test_atribuicao_antiga_sem_visto_nao_conta_mensagem_nenhuma() -> None:
    assert _ana(atribuido_em=None, mensagens_cliente=[_min(50)]).nao_vistas == 0


def test_conversa_da_ia_sem_vendedor_nao_pede_nada() -> None:
    p = _ana(vendedor_do_lead=None, atribuido_em=None, mensagens_cliente=[_min(3)])
    assert p == Pendencia.vazia()
    assert not precisa_de_voce(p)


def test_conversa_de_outro_vendedor_nao_pede_nada_ao_vendedor() -> None:
    p = _ana(vendedor_do_lead=BRUNO, dono="vendedor", mensagens_cliente=[_min(3)])
    assert p == Pendencia.vazia()


@pytest.mark.parametrize("papel", [Papel.VENDEDOR, Papel.GERENTE])
def test_aguardando_vendedor_sem_ninguem_pede_a_todos(papel: Papel) -> None:
    p = _ana(papel=papel, dono="vendedor", vendedor_do_lead=None, atribuido_em=None)
    assert p.aguardando_sem_vendedor and not p.nova and p.nao_vistas == 0
    assert precisa_de_voce(p)


def test_aguardando_vale_para_o_login_sem_vendedor_ligado() -> None:
    p = _ana(
        papel=Papel.GERENTE,
        vendedor_do_login=None,
        dono="vendedor",
        vendedor_do_lead=None,
        atribuido_em=None,
    )
    assert p.aguardando_sem_vendedor


def test_devolvida_para_a_ia_segue_dela_so_com_mensagem_nao_vista() -> None:
    aberta = _ana(dono="ia", visto_do_login=_min(5))
    assert not precisa_de_voce(aberta)
    nova_msg = _ana(dono="ia", visto_do_login=_min(5), mensagens_cliente=[_min(6)])
    assert nova_msg.nao_vistas == 1 and precisa_de_voce(nova_msg)


def test_ia_fechou_o_acordo_e_avisou_a_ana_segue_nova_ate_ela_abrir() -> None:
    assert _ana(dono="ia").nova


# --- o gerente ------------------------------------------------------------------------------


def _gerente(**kw: object) -> Pendencia:
    base: dict[str, object] = {
        "papel": Papel.GERENTE,
        "vendedor_do_login": None,
        "dono": "vendedor",
        "vendedor_do_lead": BRUNO,
        "atribuido_em": _min(0),
        "visto_do_login": None,
        "visto_do_dono": None,
        "dono_tem_login": True,
        "mensagens_cliente": [_min(3)],
    }
    base.update(kw)
    return pendencia_de(**base)  # type: ignore[arg-type]


def test_gerente_ve_nova_do_vendedor_mas_nao_precisa_de_voce() -> None:
    p = _gerente()
    assert p.nova_do_vendedor
    assert not p.nova and p.nao_vistas == 0
    assert not precisa_de_voce(p)


def test_nova_do_vendedor_some_quando_o_vendedor_abre() -> None:
    assert not _gerente(visto_do_dono=_min(4)).nova_do_vendedor


def test_nova_do_vendedor_volta_se_reatribuida_depois_do_visto_dele() -> None:
    assert _gerente(atribuido_em=_min(10), visto_do_dono=_min(4)).nova_do_vendedor


def test_vendedor_sem_login_nao_gera_nova_do_vendedor() -> None:
    assert not _gerente(dono_tem_login=False).nova_do_vendedor


def test_atribuicao_antiga_nao_gera_nova_do_vendedor() -> None:
    assert not _gerente(atribuido_em=None).nova_do_vendedor


def test_nova_do_vendedor_e_so_do_gerente() -> None:
    p = _ana(vendedor_do_lead=BRUNO, dono="vendedor")
    assert not p.nova_do_vendedor


def test_gerente_com_vendedor_ligado_ve_as_dele_como_o_vendedor() -> None:
    p = _gerente(vendedor_do_login=BRUNO, mensagens_cliente=[_min(2)])
    assert p.nova and p.nao_vistas == 1 and not p.nova_do_vendedor
    assert precisa_de_voce(p)


def test_gerente_aguardando_sem_vendedor_conta() -> None:
    assert precisa_de_voce(_gerente(dono="vendedor", vendedor_do_lead=None))


# --- admin --------------------------------------------------------------------------------


def test_admin_tem_a_pendencia_vazia() -> None:
    p = _ana(admin=True, dono="vendedor", vendedor_do_lead=None)
    assert p == Pendencia.vazia()
    assert not precisa_de_voce(p)
