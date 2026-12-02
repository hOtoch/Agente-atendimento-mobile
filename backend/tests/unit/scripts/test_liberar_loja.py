"""`scripts/liberar_loja.py`: comandos da equipe sobre `CasosLiberacao` com fakes (sem banco)."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime
from types import ModuleType
from uuid import UUID, uuid4

import pytest

from app.application.onboarding.casos_de_uso import CasosLiberacao
from app.application.onboarding.memoria import (
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.onboarding import (
    CanalAtendimento,
    Condicao,
    Erp,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    Marca,
    Objetivo,
    RespostasNegocio,
    SituacaoAgente,
)
from tests.unit.scripts.carregar import BACKEND


def carregar_liberar() -> ModuleType:
    if "liberar_loja" in sys.modules:
        return sys.modules["liberar_loja"]
    spec = importlib.util.spec_from_file_location(
        "liberar_loja", BACKEND / "scripts" / "liberar_loja.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["liberar_loja"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


script = carregar_liberar()

RESPOSTAS = RespostasNegocio(
    atendimentos_mes=FaixaAtendimentos.DE_100_A_500,
    vendedores=FaixaVendedores.DE_2_A_5,
    condicao=Condicao.AMBOS,
    marcas=frozenset({Marca.APPLE, Marca.XIAOMI}),
    aceita_troca=True,
    ticket_medio=FaixaTicket.DE_1500_A_3000,
    erp=Erp.OUTRO,
    erp_outro="Sistema X",
    canais=frozenset({CanalAtendimento.WHATSAPP, CanalAtendimento.LOJA_FISICA}),
    objetivos=frozenset({Objetivo.FORA_DO_HORARIO}),
    desafio="Responder rapido",
)


class Cenario:
    def __init__(self) -> None:
        self.situacoes = SituacaoLojasEmMemoria()
        self.repositorio = RepositorioOnboardingEmMemoria()
        self.casos = CasosLiberacao(self.situacoes, self.repositorio)

    def loja(
        self,
        nome: str,
        email: str,
        situacao: SituacaoAgente,
        enviado_em: datetime | None = None,
    ) -> UUID:
        loja_id = uuid4()
        self.situacoes.adicionar(loja_id, nome, email, situacao, enviado_em)
        return loja_id

    async def rodar(self, *argv: str) -> int:
        args = script.criar_parser().parse_args(list(argv))
        codigo: int = await script.rodar(args, self.casos)
        return codigo

    def situacao(self, loja_id: UUID) -> SituacaoAgente:
        return self.situacoes.lojas[loja_id].situacao


@pytest.fixture
def cenario() -> Cenario:
    return Cenario()


async def test_liberar(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    loja = cenario.loja("Loja X", "dono@x.com", SituacaoAgente.AGUARDANDO_LIBERACAO)
    codigo = await cenario.rodar("--liberar", "--email", "Dono@X.com")
    assert codigo == 0
    assert cenario.situacao(loja) is SituacaoAgente.LIBERADO
    assert "Liberado" in capsys.readouterr().out


async def test_liberar_sem_envio_recusa_e_explica_forcar(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    loja = cenario.loja("Loja X", "dono@x.com", SituacaoAgente.AGUARDANDO_ONBOARDING)
    codigo = await cenario.rodar("--liberar", "--email", "dono@x.com")
    assert codigo == 2
    assert cenario.situacao(loja) is SituacaoAgente.AGUARDANDO_ONBOARDING
    assert "--forcar" in capsys.readouterr().err


async def test_liberar_sem_envio_com_forcar(cenario: Cenario) -> None:
    loja = cenario.loja("Loja X", "dono@x.com", SituacaoAgente.AGUARDANDO_ONBOARDING)
    codigo = await cenario.rodar("--liberar", "--email", "dono@x.com", "--forcar")
    assert codigo == 0
    assert cenario.situacao(loja) is SituacaoAgente.LIBERADO


async def test_suspender(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    loja = cenario.loja("Loja X", "dono@x.com", SituacaoAgente.LIBERADO)
    codigo = await cenario.rodar("--suspender", "--email", "dono@x.com")
    assert codigo == 0
    assert cenario.situacao(loja) is SituacaoAgente.SUSPENSO
    assert "Suspenso" in capsys.readouterr().out


async def test_suspender_loja_nao_liberada_sai_2(cenario: Cenario) -> None:
    loja = cenario.loja("Loja X", "dono@x.com", SituacaoAgente.AGUARDANDO_LIBERACAO)
    codigo = await cenario.rodar("--suspender", "--email", "dono@x.com")
    assert codigo == 2
    assert cenario.situacao(loja) is SituacaoAgente.AGUARDANDO_LIBERACAO


@pytest.mark.parametrize("comando", [["--liberar"], ["--suspender"], ["--ver"]])
async def test_email_inexistente_sai_1(
    cenario: Cenario, comando: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.loja("Loja X", "dono@x.com", SituacaoAgente.LIBERADO)
    codigo = await cenario.rodar(*comando, "--email", "outro@x.com")
    assert codigo == 1
    assert "outro@x.com" in capsys.readouterr().err


async def test_listar(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    # 12:30 UTC = 09:30 em Sao Paulo
    cenario.loja(
        "Loja A",
        "a@a.com",
        SituacaoAgente.AGUARDANDO_LIBERACAO,
        datetime(2026, 12, 1, 12, 30, tzinfo=UTC),
    )
    cenario.loja("Loja B", "b@b.com", SituacaoAgente.AGUARDANDO_ONBOARDING)
    cenario.loja("Loja C", "c@c.com", SituacaoAgente.LIBERADO)
    cenario.loja("Loja D", "d@d.com", SituacaoAgente.SUSPENSO)
    assert await cenario.rodar("--listar") == 0
    saida = capsys.readouterr().out
    linhas = {linha.split()[1]: linha for linha in saida.splitlines() if linha.startswith("Loja")}
    assert "a@a.com" in linhas["A"] and "Aguardando liberação" in linhas["A"]
    assert "01/12/2026 09:30" in linhas["A"]
    assert "Aguardando onboarding" in linhas["B"] and "—" in linhas["B"]
    assert "Liberado" in linhas["C"]
    assert "Suspenso" in linhas["D"]
    assert "Loja" in saida.splitlines()[0] and "Situação" in saida.splitlines()[0]


async def test_listar_sem_lojas(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    assert await cenario.rodar("--listar") == 0
    assert "Nenhuma loja" in capsys.readouterr().out


async def test_ver_imprime_situacao_e_respostas_em_portugues(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    loja = cenario.loja(
        "Loja X",
        "dono@x.com",
        SituacaoAgente.AGUARDANDO_LIBERACAO,
        datetime(2026, 12, 1, 12, 30, tzinfo=UTC),
    )
    await cenario.repositorio.salvar_negocio(loja, RESPOSTAS)
    assert await cenario.rodar("--ver", "--email", "dono@x.com") == 0
    saida = capsys.readouterr().out
    for esperado in (
        "Loja X",
        "dono@x.com",
        "Aguardando liberação",
        "01/12/2026 09:30",
        "Sobre o seu negócio",
        "Quantos atendimentos por mês chegam no WhatsApp?",
        "100 a 500",
        "2 a 5",
        "novos e seminovos",
        "Apple, Xiaomi",
        "Aceita aparelho usado na troca?",
        "Sim",
        "R$ 1.500 a 3.000",
        "Sistema X",
        "WhatsApp, loja física",
        "atender fora do horário",
        "Responder rapido",
    ):
        assert esperado in saida, esperado
    assert "ate_100" not in saida and "de_100_a_500" not in saida


async def test_ver_sem_respostas_marca_traco(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.loja("Loja X", "dono@x.com", SituacaoAgente.AGUARDANDO_ONBOARDING)
    assert await cenario.rodar("--ver", "--email", "dono@x.com") == 0
    saida = capsys.readouterr().out
    assert "Aguardando onboarding" in saida
    assert "Quantos vendedores atendem clientes?: —" in saida


def test_acoes_sao_exclusivas_e_obrigatorias() -> None:
    parser = script.criar_parser()
    with pytest.raises(SystemExit) as saida:
        parser.parse_args([])
    assert saida.value.code == 2
    with pytest.raises(SystemExit) as saida:
        parser.parse_args(["--liberar", "--suspender", "--email", "a@a.com"])
    assert saida.value.code == 2


@pytest.mark.parametrize("comando", ["--liberar", "--suspender", "--ver"])
def test_email_obrigatorio_fora_da_listagem(comando: str) -> None:
    with pytest.raises(SystemExit) as saida:
        script.analisar([comando])
    assert saida.value.code == 2


def test_forcar_so_com_liberar() -> None:
    with pytest.raises(SystemExit) as saida:
        script.analisar(["--suspender", "--email", "a@a.com", "--forcar"])
    assert saida.value.code == 2
