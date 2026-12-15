"""`scripts/perfil_atendimento.py`: comando da equipe sobre `CasosPerfilEquipe` (spec 045).

Casos de uso em memoria: nenhum banco e nenhuma chamada paga. O comando so consulta e derruba:
nao testa nem aprova (o perfil vale na hora desde a spec 045).
"""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType
from uuid import UUID, uuid4

import pytest

from app.application.onboarding.memoria import SituacaoLojasEmMemoria
from app.domain.onboarding import SituacaoAgente
from app.domain.perfil_atendimento import TEXTO_ACEITE, SituacaoPerfil, VersaoPerfil
from tests.unit.application.perfil_atendimento.apoio import Ambiente
from tests.unit.scripts.carregar import BACKEND


def carregar_script() -> ModuleType:
    if "perfil_atendimento_cli" in sys.modules:
        return sys.modules["perfil_atendimento_cli"]
    spec = importlib.util.spec_from_file_location(
        "perfil_atendimento_cli", BACKEND / "scripts" / "perfil_atendimento.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["perfil_atendimento_cli"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


script = carregar_script()


class Cenario:
    def __init__(self) -> None:
        self.amb = Ambiente()
        self.situacoes = SituacaoLojasEmMemoria()
        self.situacoes.adicionar(self.amb.loja, "Loja X", "dono@x.com", SituacaoAgente.LIBERADO)

    async def enviar(self) -> VersaoPerfil:
        v = (await self.amb.enviar()).vigente
        assert v is not None
        return v

    async def rodar(self, *argv: str) -> int:
        args = script.analisar(list(argv))
        codigo: int = await script.rodar(args, self.amb.equipe, self.situacoes)
        return codigo


@pytest.fixture
def cenario() -> Cenario:
    return Cenario()


# --- uso ---------------------------------------------------------------------------------------


def test_recusar_sem_motivo_e_erro_de_uso_codigo_2() -> None:
    with pytest.raises(SystemExit) as exc:
        script.analisar(["--recusar", "--email", "dono@x.com"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "argv",
    [
        ["--ver"],
        ["--recusar", "--motivo", "x"],
        ["--ver", "--email", "a@x.com", "--motivo", "x"],
        ["--recusar", "--email", "a@x.com", "--motivo", "x", "--versao", "2"],
        ["--mensagem", "nao-e-uuid"],
        ["--mensagem", str(uuid4()), "--email", "a@x.com"],
        ["--listar"],
        ["--testar", "--email", "a@x.com"],
        ["--aprovar", "--email", "a@x.com"],
        ["--ver", "--email", "a@x.com", "--confirmo-custo"],
    ],
)
def test_combinacoes_invalidas_saem_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        script.analisar(argv)
    assert exc.value.code == 2


# --- ver ---------------------------------------------------------------------------------------


async def test_ver_mostra_aceite(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    v = await cenario.enviar()
    codigo = await cenario.rodar("--ver", "--email", "Dono@X.com")
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "Loja X" in saida and f"v{v.numero}" in saida and "aprovado" in saida
    assert "Enviada por: dono@x.com" in saida
    assert "Em uso desde: 04/12/2026 12:00" in saida  # o horario de Brasilia
    assert "Aceite em: 04/12/2026 12:00" in saida
    assert f"Texto aceito: {TEXTO_ACEITE}" in saida
    assert "Opa, tudo certo?" in saida and "Qualquer coisa chama aqui" in saida  # o formulario
    assert "Esse aqui tá saindo muito" in saida and "Rapport: sim" in saida
    assert "# Voz da loja" in saida  # o texto exato do prompt
    assert "teste" not in saida.lower()  # o teste automatico saiu


async def test_ver_versao_sem_aceite_diz_que_e_anterior_a_regra(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.amb.criar(SituacaoPerfil.APROVADO, com_aceite=False)
    assert await cenario.rodar("--ver", "--email", "dono@x.com") == 0
    saida = capsys.readouterr().out
    assert "sem aceite (versão anterior à regra)" in saida
    assert "Enviada por: —" in saida


async def test_ver_com_versao_mostra_a_antiga_e_a_recusada(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.enviar()
    await cenario.enviar()
    assert await cenario.rodar("--ver", "--email", "dono@x.com", "--versao", "1") == 0
    saida = capsys.readouterr().out
    assert "Versão: v1" in saida and "substituido" in saida
    await cenario.amb.equipe.derrubar(cenario.amb.loja, "brindes demais")
    assert await cenario.rodar("--ver", "--email", "dono@x.com", "--versao", "2") == 0
    saida = capsys.readouterr().out
    assert "recusado" in saida and "brindes demais" in saida


async def test_ver_sem_perfil_em_uso_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await cenario.rodar("--ver", "--email", "dono@x.com") == 1
    assert "perfil em uso" in capsys.readouterr().err


async def test_ver_versao_inexistente_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.enviar()
    assert await cenario.rodar("--ver", "--email", "dono@x.com", "--versao", "9") == 1
    assert "v9" in capsys.readouterr().err


@pytest.mark.parametrize("comando", [["--ver"], ["--recusar", "--motivo", "x"]])
async def test_email_inexistente_sai_1(
    cenario: Cenario, comando: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.enviar()
    codigo = await cenario.rodar(*comando, "--email", "outro@x.com")
    assert codigo == 1
    assert "outro@x.com" in capsys.readouterr().err


# --- recusar (derrubar) ------------------------------------------------------------------------


async def test_recusar_derruba_e_restaura_a_anterior(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.enviar()
    await cenario.enviar()
    codigo = await cenario.rodar("--recusar", "--email", "dono@x.com", "--motivo", "tom errado")
    assert codigo == 0
    assert "derrubado" in capsys.readouterr().out
    versoes = {v.numero: v for v in await cenario.amb.repo.versoes(cenario.amb.loja)}
    assert versoes[2].situacao is SituacaoPerfil.RECUSADO
    assert versoes[2].motivo_recusa == "tom errado"
    assert versoes[1].situacao is SituacaoPerfil.APROVADO


async def test_recusar_sem_anterior_volta_ao_padrao(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.enviar()
    assert await cenario.rodar("--recusar", "--email", "dono@x.com", "--motivo", "x") == 0
    assert "padrão" in capsys.readouterr().out


async def test_recusar_sem_perfil_em_uso_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await cenario.rodar("--recusar", "--email", "dono@x.com", "--motivo", "x") == 1
    assert "perfil" in capsys.readouterr().err


# --- mensagem ----------------------------------------------------------------------------------


async def test_mensagem_mostra_a_versao(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primeira = await cenario.enviar()
    await cenario.enviar()  # hoje vale a v2, mas a mensagem saiu com a v1
    mensagem: UUID = uuid4()
    cenario.amb.repo.registrar_mensagem(mensagem, primeira.id)
    codigo = await cenario.rodar("--mensagem", str(mensagem))
    saida = capsys.readouterr().out
    assert codigo == 0
    assert str(mensagem) in saida and "Loja X" in saida
    assert "Versão: v1" in saida and "substituido" in saida
    assert f"Texto aceito: {TEXTO_ACEITE}" in saida
    assert "Esse aqui tá saindo muito" in saida  # o formulario daquela versao
    assert "Enviada por: dono@x.com" in saida


async def test_mensagem_sem_perfil(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    mensagem = uuid4()
    cenario.amb.repo.registrar_mensagem(mensagem, None)
    assert await cenario.rodar("--mensagem", str(mensagem)) == 0
    assert "sem perfil" in capsys.readouterr().out


async def test_mensagem_inexistente_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await cenario.rodar("--mensagem", str(uuid4())) == 1
    assert "não encontrada" in capsys.readouterr().err
