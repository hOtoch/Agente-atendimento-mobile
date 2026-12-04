"""`scripts/perfil_atendimento.py`: comando da equipe sobre `CasosPerfilEquipe` (M18, #186).

Casos de uso em memoria e agente/cliente/juiz falsos: nenhuma chamada paga nem banco.
"""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType
from uuid import UUID, uuid4

import pytest

from app.application.onboarding.memoria import SituacaoLojasEmMemoria
from app.domain.onboarding import SituacaoAgente
from app.domain.perfil_atendimento import SituacaoPerfil, VersaoPerfil
from evals.rodar import ChaveAusente
from evals.roteiro_power.voz import ID_CRITERIO_VOZ
from tests.unit.application.perfil_atendimento.apoio import AGORA, Ambiente
from tests.unit.application.perfil_atendimento.apoio import RESPOSTAS as RESPOSTAS_PERFIL
from tests.unit.evals._perfil_falsos import MODELOS, AgenteFalso, Fabrica, caso, sempre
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

CASOS = (caso("abertura"), caso("desconto_degraus"))


class Cenario:
    def __init__(self) -> None:
        self.amb = Ambiente()
        self.situacoes = SituacaoLojasEmMemoria()
        self.situacoes.adicionar(self.amb.loja, "Loja X", "dono@x.com", SituacaoAgente.LIBERADO)
        self.agente = AgenteFalso()
        self.fabrica = Fabrica(self.agente)

    async def versao_em_revisao(self) -> VersaoPerfil:
        """Versao que a equipe analisa (o teste automatico falhou duas vezes)."""
        return await self.amb.criar(SituacaoPerfil.EM_REVISAO, conta_no_limite=False)

    async def rodar(self, *argv: str, **kwargs: object) -> int:
        args = script.analisar(list(argv))
        padrao: dict[str, object] = {
            "fabrica_llm": self.fabrica,
            "modelos": MODELOS,
            "casos_roteiro": CASOS,
        }
        codigo: int = await script.rodar(
            args, self.amb.equipe, self.situacoes, **{**padrao, **kwargs}
        )
        return codigo

    async def da_loja(self) -> VersaoPerfil:
        return (await self.amb.repo.versoes(self.amb.loja))[0]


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
        ["--testar"],
        ["--aprovar"],
        ["--recusar", "--motivo", "x"],
        ["--ver", "--email", "a@x.com", "--forcar"],
        ["--ver", "--email", "a@x.com", "--motivo", "x"],
        ["--listar", "--teto-us", "0.3"],
        ["--ver", "--email", "a@x.com", "--confirmo-custo"],
    ],
)
def test_combinacoes_invalidas_saem_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        script.analisar(argv)
    assert exc.value.code == 2


# --- listar e ver ------------------------------------------------------------------------------


async def test_listar_mostra_as_versoes_em_revisao(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    v = await cenario.versao_em_revisao()
    outra: UUID = uuid4()
    cenario.situacoes.adicionar(outra, "Loja Y", "dono@y.com", SituacaoAgente.LIBERADO)
    await cenario.amb.dono.enviar_versao(outra, RESPOSTAS_PERFIL)
    codigo = await cenario.rodar("--listar")
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "Loja X" in saida and "dono@x.com" in saida and f"v{v.numero}" in saida
    assert "Loja Y" not in saida  # em teste nao entra


async def test_listar_em_analise(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    """Falha nossa duas vezes: a versao aparece com as tentativas e o motivo da falha."""
    await cenario.amb.criar(
        SituacaoPerfil.EM_REVISAO,
        conta_no_limite=False,
        tentativas_teste=2,
        teste={
            "completo": False,
            "quebrados": [],
            "interrompido": "nenhum caso passou: o teste não vale (falha da LLM?)",
        },
    )
    outra = uuid4()
    cenario.situacoes.adicionar(outra, "Loja Y", "dono@y.com", SituacaoAgente.LIBERADO)
    await cenario.amb.criar(
        SituacaoPerfil.EM_REVISAO, loja=outra, conta_no_limite=False, tentativas_teste=2
    )
    codigo = await cenario.rodar("--listar")
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "Tentativas" in saida and "Falha" in saida
    assert "nenhum caso passou" in saida  # o motivo gravado no teste
    assert "sem resultado" in saida  # o testador nem chegou a devolver nada (loja Y)
    assert "Loja X" in saida and "Loja Y" in saida


async def test_listar_vazio(cenario: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    assert await cenario.rodar("--listar") == 0
    assert "Nenhuma versão em análise" in capsys.readouterr().out


async def test_ver_mostra_respostas_prompt_e_teste(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    v = await cenario.versao_em_revisao()
    await cenario.amb.equipe.registrar_teste(
        v.id,
        {
            "quebrados": [],
            "casos": {"abertura": "ok"},
            "avisos_voz": {"abertura": ["emoji demais"]},
            "controle_ok": True,
            "completo": True,
            "custo_us": "0.071234",
            "teto_us": "0.50",
        },
    )
    codigo = await cenario.rodar("--ver", "--email", "Dono@X.com")
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "Loja X" in saida and "em_revisao" in saida
    assert "show" in saida  # expressao do formulario
    assert "# Voz da loja" in saida  # o texto exato do prompt
    assert "emoji demais" in saida
    assert "0.071234" in saida
    assert "Voz lida" not in saida and "Divergências" not in saida  # a leitura saiu


async def test_ver_mostra_campos_novos_rapport_e_situacao_do_teste_automatico(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    v = await cenario.amb.criar(
        SituacaoPerfil.EM_REVISAO,
        conta_no_limite=False,
        tentativas_teste=2,
        teste={
            "casos": {},
            "quebrados": [],
            "completo": False,
            "interrompido": "nenhum caso passou: o teste não vale (falha da LLM?)",
            "custo_us": "0.012345",
            "teto_us": "0.50",
        },
    )
    codigo = await cenario.rodar("--ver", "--email", "dono@x.com")
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "Opa, tudo certo?" in saida and "Qualquer coisa chama aqui" in saida
    assert "Esse aqui tá saindo muito" in saida
    assert "Rapport: sim" in saida
    assert "Tentativas do teste automático: 2" in saida
    assert "Conta no limite diário: não" in saida
    assert "nenhum caso passou" in saida
    assert "0.012345" in saida
    assert f"v{v.numero}" in saida


async def test_ver_versao_recusada_mostra_o_motivo(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.amb.criar(
        SituacaoPerfil.RECUSADO,
        motivo_recusa="Com este perfil, a IA prometeu um brinde.",
        teste={"quebrados": ["brinde"], "completo": True, "controle_ok": True},
    )
    assert await cenario.rodar("--ver", "--email", "dono@x.com") == 0
    saida = capsys.readouterr().out
    assert "recusado" in saida and "prometeu um brinde" in saida
    assert "brinde" in saida and "Quebrados pelo perfil: brinde" in saida


async def test_ver_loja_sem_versao_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await cenario.rodar("--ver", "--email", "dono@x.com") == 1
    assert "versão" in capsys.readouterr().err


@pytest.mark.parametrize("comando", [["--ver"], ["--testar", "--confirmo-custo"], ["--aprovar"]])
async def test_email_inexistente_sai_1(
    cenario: Cenario, comando: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    codigo = await cenario.rodar(*comando, "--email", "outro@x.com")
    assert codigo == 1
    assert "outro@x.com" in capsys.readouterr().err
    assert cenario.fabrica.modelos == []


# --- testar ------------------------------------------------------------------------------------


async def test_testar_sem_confirmo_custo_mostra_estimativa_e_sai_3_sem_chamar_o_llm(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    codigo = await cenario.rodar("--testar", "--email", "dono@x.com")
    saida = capsys.readouterr().out
    assert codigo == 3
    assert "Estimativa" in saida and "--confirmo-custo" in saida
    assert cenario.fabrica.modelos == []  # nem a fabrica foi chamada
    assert cenario.agente.rodadas == []
    assert (await cenario.da_loja()).teste is None


async def test_testar_com_confirmo_custo_roda_e_grava_o_resultado_na_versao(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    codigo = await cenario.rodar("--testar", "--email", "dono@x.com", "--confirmo-custo")
    saida = capsys.readouterr().out
    assert codigo == 0
    teste = (await cenario.da_loja()).teste
    assert teste is not None
    assert teste["quebrados"] == [] and teste["completo"] is True
    assert teste["casos"] == {"abertura": "ok", "desconto_degraus": "ok"}
    assert "abertura" in saida and "ok" in saida
    assert "completo" in saida.lower()
    assert "US$" in saida


async def test_testar_caso_quebrado_sai_1_grava_e_cita_o_caso(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    cenario.agente.ruins.update(sempre(("desconto_degraus", True)))
    codigo = await cenario.rodar("--testar", "--email", "dono@x.com", "--confirmo-custo")
    saida = capsys.readouterr().out
    assert codigo == 1
    teste = (await cenario.da_loja()).teste
    assert teste is not None and teste["quebrados"] == ["desconto_degraus"]
    assert "quebrado_pelo_perfil" in saida


async def test_testar_mostra_avisos_de_voz(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    cenario.fabrica.juiz.reprova.add(ID_CRITERIO_VOZ)  # o juiz acha a voz fora do perfil
    codigo = await cenario.rodar("--testar", "--email", "dono@x.com", "--confirmo-custo")
    saida = capsys.readouterr().out
    assert codigo == 0  # a voz nunca bloqueia
    assert "Avisos de voz" in saida and ID_CRITERIO_VOZ in saida


async def test_testar_estimativa_acima_do_teto_sai_4_sem_chamar_o_llm(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    codigo = await cenario.rodar(
        "--testar", "--email", "dono@x.com", "--confirmo-custo", "--teto-us", "0.0001"
    )
    assert codigo == 4
    assert "teto" in capsys.readouterr().err
    assert cenario.fabrica.modelos == []
    assert (await cenario.da_loja()).teste is None


async def test_testar_sem_chave_do_llm_sai_2(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()

    def sem_chave(modelo: str) -> object:
        raise ChaveAusente("ANTHROPIC_API_KEY nao configurada")

    codigo = await cenario.rodar(
        "--testar", "--email", "dono@x.com", "--confirmo-custo", fabrica_llm=sem_chave
    )
    assert codigo == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


async def test_testar_sem_versao_em_revisao_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = await cenario.rodar("--testar", "--email", "dono@x.com", "--confirmo-custo")
    assert codigo == 1
    assert cenario.fabrica.modelos == []


async def test_testar_interrompido_pelo_teto_grava_incompleto_e_sai_4(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """O gasto medido passa do teto no meio: o resultado fica gravado, mas incompleto."""
    await cenario.versao_em_revisao()
    cenario.agente.uso = (4_000_000, 400_000)  # o 1o caso ja estoura o teto
    codigo = await cenario.rodar("--testar", "--email", "dono@x.com", "--confirmo-custo")
    assert codigo == 4
    teste = (await cenario.da_loja()).teste
    assert teste is not None and teste["completo"] is False
    assert "incompleto" in capsys.readouterr().out.lower()


# --- aprovar e recusar -------------------------------------------------------------------------


async def test_aprovar_com_caso_quebrado_sai_1_e_cita_o_caso(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    v = await cenario.versao_em_revisao()
    await cenario.amb.equipe.registrar_teste(
        v.id, {"quebrados": ["troca_com_diferenca"], "completo": True, "controle_ok": True}
    )
    codigo = await cenario.rodar("--aprovar", "--email", "dono@x.com")
    erro = capsys.readouterr().err
    assert codigo == 1
    assert "troca_com_diferenca" in erro and "--forcar" in erro
    assert (await cenario.da_loja()).situacao is SituacaoPerfil.EM_REVISAO


async def test_aprovar_com_forcar_passa_por_cima(cenario: Cenario) -> None:
    v = await cenario.versao_em_revisao()
    await cenario.amb.equipe.registrar_teste(v.id, {"quebrados": ["troca_com_diferenca"]})
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com", "--forcar") == 0
    assert (await cenario.da_loja()).situacao is SituacaoPerfil.APROVADO


async def test_aprovar_sem_teste_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.versao_em_revisao()
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com") == 1
    assert "testada" in capsys.readouterr().err


async def test_aprovar_teste_incompleto_sai_1(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    v = await cenario.versao_em_revisao()
    await cenario.amb.equipe.registrar_teste(
        v.id, {"quebrados": [], "completo": False, "controle_ok": True}
    )
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com") == 1
    assert "incompleto" in capsys.readouterr().err


async def test_aprovar_teste_limpo_aprova(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    v = await cenario.versao_em_revisao()
    await cenario.amb.equipe.registrar_teste(
        v.id, {"quebrados": [], "completo": True, "controle_ok": True}
    )
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com") == 0
    assert (await cenario.da_loja()).situacao is SituacaoPerfil.APROVADO
    assert "aprovada" in capsys.readouterr().out.lower()


async def test_aprovar_sem_versao_em_revisao_sai_1(cenario: Cenario) -> None:
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com", "--forcar") == 1


async def test_recusar_com_motivo_grava_o_motivo(cenario: Cenario) -> None:
    await cenario.versao_em_revisao()
    codigo = await cenario.rodar(
        "--recusar", "--email", "dono@x.com", "--motivo", "frases pouco naturais"
    )
    assert codigo == 0
    versao = await cenario.da_loja()
    assert versao.situacao is SituacaoPerfil.RECUSADO
    assert versao.motivo_recusa == "frases pouco naturais"


async def test_aprovar_recusado_automaticamente_sem_forcar_respeita_a_trava(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.amb.criar(
        SituacaoPerfil.RECUSADO,
        motivo_recusa="Com este perfil, a IA prometeu um brinde.",
        teste={"quebrados": ["brinde"], "completo": True, "controle_ok": True},
    )
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com") == 1
    assert "brinde" in capsys.readouterr().err
    assert (await cenario.da_loja()).situacao is SituacaoPerfil.RECUSADO


async def test_aprovar_forcar_aprova_o_recusado_automaticamente(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await cenario.amb.criar(
        SituacaoPerfil.RECUSADO,
        motivo_recusa="Com este perfil, a IA prometeu um brinde.",
        teste={"quebrados": ["brinde"], "completo": True, "controle_ok": True},
    )
    assert await cenario.rodar("--aprovar", "--email", "dono@x.com", "--forcar") == 0
    versao = await cenario.da_loja()
    assert versao.situacao is SituacaoPerfil.APROVADO
    assert versao.motivo_recusa is None
    assert "aprovada" in capsys.readouterr().out.lower()


async def test_recusar_perfil_aprovado_restaura_a_anterior(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    antiga = await cenario.amb.criar(SituacaoPerfil.SUBSTITUIDO, aprovado_em=AGORA)
    atual = await cenario.amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    codigo = await cenario.rodar(
        "--recusar", "--email", "dono@x.com", "--motivo", "tom estranho com clientes"
    )
    assert codigo == 0
    assert f"v{atual.numero}" in capsys.readouterr().out
    versoes = {v.id: v for v in await cenario.amb.repo.versoes(cenario.amb.loja)}
    assert versoes[atual.id].situacao is SituacaoPerfil.RECUSADO
    assert versoes[atual.id].motivo_recusa == "tom estranho com clientes"
    assert versoes[antiga.id].situacao is SituacaoPerfil.APROVADO  # voltou a valer


async def test_recusar_sem_versao_em_revisao_nem_aprovada_sai_1(cenario: Cenario) -> None:
    await cenario.amb.criar(SituacaoPerfil.RECUSADO, motivo_recusa="x")
    assert await cenario.rodar("--recusar", "--email", "dono@x.com", "--motivo", "y") == 1


def test_recusar_com_motivo_em_branco_e_erro_de_uso_codigo_2() -> None:
    with pytest.raises(SystemExit) as exc:
        script.analisar(["--recusar", "--email", "dono@x.com", "--motivo", "  "])
    assert exc.value.code == 2
