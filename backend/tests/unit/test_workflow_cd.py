"""`.github/workflows/cd.yml`: deploy automatico no merge e botao manual (spec 012).

So le o YAML (`yaml.safe_load`): nada aqui roda o workflow, fala com a VPS ou chama a LLM.
Atencao: o PyYAML le a chave `on` como `True` (YAML 1.1), por isso `_gatilhos()`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

CD = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "cd.yml"


@pytest.fixture(scope="module")
def wf() -> dict[str, Any]:
    dados = yaml.safe_load(CD.read_text(encoding="utf-8"))
    assert isinstance(dados, dict)
    return dados


def _gatilhos(wf: dict[str, Any]) -> dict[str, Any]:
    return wf.get("on", wf.get(True))  # type: ignore[no-any-return]


def _job(wf: dict[str, Any]) -> dict[str, Any]:
    jobs = wf["jobs"]
    assert len(jobs) == 1
    return next(iter(jobs.values()))  # type: ignore[no-any-return]


def _passo(wf: dict[str, Any], trecho: str) -> dict[str, Any]:
    achados = [p for p in _job(wf)["steps"] if trecho in p.get("name", "")]
    assert len(achados) == 1, f"passo com '{trecho}': {len(achados)}"
    return achados[0]  # type: ignore[no-any-return]


def _comandos(wf: dict[str, Any]) -> str:
    return "\n".join(p.get("run", "") for p in _job(wf)["steps"])


def test_gatilho_workflow_run_so_com_sucesso_na_main(wf: dict[str, Any]) -> None:
    run = _gatilhos(wf)["workflow_run"]
    assert run["workflows"] == ["CI"]
    assert run["types"] == ["completed"]
    assert run["branches"] == ["main"]
    cond = _job(wf)["if"]
    assert "github.event.workflow_run.conclusion == 'success'" in cond
    # o botao manual nao tem workflow_run: a condicao precisa deixa-lo passar
    assert "workflow_dispatch" in cond


def test_so_dois_gatilhos(wf: dict[str, Any]) -> None:
    assert set(_gatilhos(wf)) == {"workflow_run", "workflow_dispatch"}


def test_dispatch_tem_ref_e_roteiro(wf: dict[str, Any]) -> None:
    inputs = _gatilhos(wf)["workflow_dispatch"]["inputs"]
    assert inputs["ref"]["type"] == "string"
    assert inputs["ref"]["default"] == "main"
    assert inputs["roteiro"]["type"] == "choice"
    assert inputs["roteiro"]["options"] == ["automatico", "forcar", "pular"]
    assert inputs["roteiro"]["default"] == "automatico"


def test_decisao_recebe_manual_so_no_botao(wf: dict[str, Any]) -> None:
    passo = _passo(wf, "Decidir")
    run = passo["run"]
    assert 'mudancas.py" cd' in run or "mudancas.py cd" in run
    assert "--manual" in run
    assert "--publicado" in run and "--novo" in run and "--roteiro" in run
    # --manual so quando o evento e o botao
    assert "workflow_dispatch" in run or "workflow_dispatch" in str(passo.get("env", {}))


def test_decisor_vem_do_commit_do_workflow_nao_do_alvo(wf: dict[str, Any]) -> None:
    """Revisão do PR #266 (2026-12-06): o botão com um commit anterior à M24 (voltar de versão)
    fazia checkout do alvo e rodava o mudancas.py dele, que não existe; o deploy falhava.
    O decisor vem sempre do commit do workflow ($GITHUB_SHA, a main)."""
    run = _passo(wf, "Decidir")["run"]
    assert 'git show "$GITHUB_SHA:backend/scripts/mudancas.py" > "$RUNNER_TEMP/mudancas.py"' in run
    assert 'python3 "$RUNNER_TEMP/mudancas.py" cd' in run
    assert "python3 backend/scripts/mudancas.py" not in _comandos(wf)


def test_fila_sem_cancelar(wf: dict[str, Any]) -> None:
    assert wf["concurrency"] == {"group": "cd-producao", "cancel-in-progress": False}


def test_ambiente_producao_e_permissoes_minimas(wf: dict[str, Any]) -> None:
    assert _job(wf)["environment"] == "producao"
    assert wf["permissions"] == {"contents": "read"}


def test_checkout_do_sha_exato_com_historico(wf: dict[str, Any]) -> None:
    checkout = next(
        p for p in _job(wf)["steps"] if str(p.get("uses", "")).startswith("actions/checkout")
    )
    assert checkout["with"]["fetch-depth"] == 0
    assert "workflow_run.head_sha" in str(checkout["with"]["ref"])
    assert "inputs.ref" in str(checkout["with"]["ref"])


def test_botao_resolve_o_ref_para_sha(wf: dict[str, Any]) -> None:
    run = _comandos(wf)
    assert "git rev-parse" in run


def test_eval_de_passo_nao_bloqueia_e_avisa(wf: dict[str, Any]) -> None:
    passo = _passo(wf, "Eval de passo")
    assert passo["if"] == "steps.decisao.outputs.roteiro == 'true'"
    run = passo["run"]
    assert "python -m evals.passo" in run
    assert "evals.roteiro" not in run and "evals.rodar" not in run
    assert "--modo real" in run
    assert "--teto-us 1.00" in run
    assert "--confirmo-custo" in run
    assert '--saida "$RUNNER_TEMP/eval"' in run
    # nao derruba o deploy: o passo captura o codigo e termina em 0, ou usa continue-on-error
    nao_bloqueia = passo.get("continue-on-error") is True or "|| codigo=$?" in run
    assert nao_bloqueia
    assert "::warning" in run
    for codigo in ("reprovou", "chave", "confirmar", "teto"):
        assert codigo in run
    assert "US\\$ 1,00" in run  # o aviso do teto fala o valor novo
    # chave da LLM so neste passo
    assert passo["env"]["ANTHROPIC_API_KEY"] == "${{ secrets.ROTEIRO_ANTHROPIC_API_KEY }}"
    # com LLM_PROVIDER=openai o eval usa a chave propria da OpenAI (2026-12-14)
    assert passo["env"]["OPENAI_API_KEY"] == "${{ secrets.ROTEIRO_OPENAI_API_KEY }}"
    assert "ROTEIRO_OPENAI_API_KEY" in run  # o aviso de "sem chave" cita as duas
    for var in ("LLM_PROVIDER", "LLM_MODEL", "LLM_FALLBACK_MODEL"):
        assert passo["env"][var] == "${{ vars." + var + " }}"


def test_input_roteiro_fala_do_eval_de_passo(wf: dict[str, Any]) -> None:
    """O nome do input fica (`roteiro`, quem usa o botao nao quebra); a descricao muda."""
    descricao = _gatilhos(wf)["workflow_dispatch"]["inputs"]["roteiro"]["description"]
    assert "eval de passo" in descricao.lower()
    assert "Roteiro da Power" not in descricao


def test_resumo_le_o_relatorio_do_eval_de_passo(wf: dict[str, Any]) -> None:
    run = _passo(wf, "Resumo")["run"]
    assert '"$RUNNER_TEMP/eval"' in run
    assert "$RUNNER_TEMP/roteiro" not in run
    for chave in ("aprovados", "total_cenarios", "total_rodada_usd"):
        assert chave in run
    assert "Eval de passo" in run and "Roteiro da Power" not in run


def test_chave_da_llm_so_no_passo_do_eval(wf: dict[str, Any]) -> None:
    for passo in _job(wf)["steps"]:
        if "Eval de passo" in passo.get("name", ""):
            continue
        assert "ROTEIRO_ANTHROPIC_API_KEY" not in str(passo)
        assert "ROTEIRO_OPENAI_API_KEY" not in str(passo)


def test_so_implanta_quando_a_decisao_manda(wf: dict[str, Any]) -> None:
    for trecho in ("Build do painel", "Pacotes", "Enviar", "Conferir pelo dominio"):
        assert _passo(wf, trecho)["if"] == "steps.decisao.outputs.implantar == 'true'"


def test_nada_implantavel_vira_resumo_sem_erro(wf: dict[str, Any]) -> None:
    run = _comandos(wf)
    assert "nada implant" in run.lower()


def test_build_do_painel_confere_o_bundle(wf: dict[str, Any]) -> None:
    run = _passo(wf, "Build do painel")["run"]
    assert "NEXT_PUBLIC_API_URL=/api" in run or "NEXT_PUBLIC_API_URL: /api" in str(
        _passo(wf, "Build do painel")
    )
    assert "npm ci" in _comandos(wf)
    assert "npm run build" in run
    conferencia = _passo(wf, "Conferir o bundle")["run"]
    assert "localhost:8000" in conferencia
    assert ".next/static" in conferencia
    node = [p for p in _job(wf)["steps"] if str(p.get("uses", "")).startswith("actions/setup-node")]
    assert node and node[0]["with"]["node-version"] == 24


def test_chave_publica_do_turnstile_chega_ao_build_do_painel(wf: dict[str, Any]) -> None:
    """Spec 027: a chave publica (variavel, nao segredo, do ambiente `producao`) vai no JS."""
    passo = _passo(wf, "Build do painel")
    esperado = "${{ vars.NEXT_PUBLIC_TURNSTILE_SITE_KEY }}"
    assert passo["env"]["NEXT_PUBLIC_TURNSTILE_SITE_KEY"] == esperado
    assert "secrets." not in str(passo)
    assert "npm run build" in passo["run"]


def test_pacotes_e_envio_so_com_os_dois_pedidos_do_receptor(wf: dict[str, Any]) -> None:
    pacotes = _passo(wf, "Pacotes")["run"]
    assert "git archive --format=tar.gz -o app.tar.gz" in pacotes
    assert "--exclude .next/cache" in pacotes and "--exclude .next/dev" in pacotes
    assert "next.tar.gz" in pacotes
    envio = _passo(wf, "Enviar")["run"]
    assert "tar -cf - app.tar.gz next.tar.gz" in envio
    assert re.search(r'implantar "?\$\{?SHA\}?"? "?\$\{?DOMINIO\}?"?', envio)
    # todo ssh do workflow fala so `versao` ou `implantar`
    for passo in _job(wf)["steps"]:
        for linha in passo.get("run", "").splitlines():
            if re.match(r"\s*(\S+=\$\()?ssh\b", linha) or "| ssh" in linha:
                assert re.search(r'"(versao|implantar [^"]*)"', linha), linha
    assert "scp" not in _comandos(wf)


def test_ssh_estrito_e_chave_protegida(wf: dict[str, Any]) -> None:
    run = _comandos(wf)
    assert "chmod 600" in run
    assert "BatchMode=yes" in run
    assert "StrictHostKeyChecking=yes" in run
    assert "known_hosts" in run
    assert "DEPLOY_KNOWN_HOSTS" in str(_passo(wf, "SSH"))


def test_conferencia_pelo_dominio(wf: dict[str, Any]) -> None:
    run = _passo(wf, "Conferir pelo dominio")["run"]
    assert "curl -fsS" in run
    assert "/api/health" in run and "/login" in run


def test_resumo_sempre_roda(wf: dict[str, Any]) -> None:
    passo = _passo(wf, "Resumo")
    assert passo["if"] == "always()"
    assert "GITHUB_STEP_SUMMARY" in passo["run"]
    assert "total_rodada_usd" in passo["run"]


def test_segredos_nunca_aparecem_em_run(wf: dict[str, Any]) -> None:
    # segredo so via env do passo, nunca interpolado no script (nem ecoado)
    for passo in _job(wf)["steps"]:
        assert "secrets." not in passo.get("run", "")
        assert "inputs." not in passo.get("run", "")
        assert "github.event." not in passo.get("run", "")
        assert 'echo "$DEPLOY_SSH_KEY"' not in passo.get("run", "") or "> " in passo["run"]
    texto = CD.read_text(encoding="utf-8")
    assert "set -x" not in texto


def test_deploy_ps1_nao_existe() -> None:
    """O CD substituiu o `deploy.ps1` (spec 012): o script e o clone de deploy em D:\\ saem."""
    raiz = CD.parents[2]
    assert not (raiz / "infra" / "prod" / "deploy.ps1").exists()
