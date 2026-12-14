"""O `ci.yml` (spec 012): um disparo por push e só os jobs das pastas alteradas.

Só lê o YAML, sem rede. Atenção: no YAML 1.1 a chave `on` vira `True` no `safe_load`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[3]
CI = RAIZ / ".github" / "workflows" / "ci.yml"

# nome do job no YAML -> nome da saída do job `mudancas`
JOBS_PESADOS = {
    "backend": "backend",
    "frontend": "frontend",
    "erp-mock": "erp-mock",
    "infra": "infra",
}
NOMES = {
    "backend": "Backend",
    "frontend": "Frontend",
    "erp-mock": "ERP mock",
    "infra": "Infra",
}


@pytest.fixture(scope="module")
def ci() -> dict[str, Any]:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def _gatilhos(ci: dict[str, Any]) -> Any:
    return ci[True] if True in ci else ci["on"]


def test_dispara_so_em_push(ci: dict[str, Any]) -> None:
    gatilhos = _gatilhos(ci)
    assert set(gatilhos) == {"push"}


def test_concorrencia_cancela_a_rodada_anterior_da_mesma_ref_menos_na_main(
    ci: dict[str, Any],
) -> None:
    """Na main, cancelar o CI de um merge deixaria esse merge sem CD (o workflow_run sai
    "cancelled") e os jobs filtrados do push dele sem rodar; nas outras branches, o push
    novo substitui o antigo."""
    assert ci["concurrency"] == {
        "group": "ci-${{ github.ref }}",
        "cancel-in-progress": "${{ github.ref != 'refs/heads/main' }}",
    }


def test_job_mudancas_expoe_as_quatro_saidas(ci: dict[str, Any]) -> None:
    job = ci["jobs"]["mudancas"]
    assert set(job["outputs"]) == set(JOBS_PESADOS.values())
    for nome, valor in job["outputs"].items():
        assert valor == f"${{{{ steps.decidir.outputs['{nome}'] }}}}"
    checkout = next(p for p in job["steps"] if "actions/checkout" in str(p.get("uses", "")))
    assert checkout["with"]["fetch-depth"] == 0


def test_cada_job_depende_da_saida_de_mudancas(ci: dict[str, Any]) -> None:
    for job_id, saida in JOBS_PESADOS.items():
        job = ci["jobs"][job_id]
        assert job["name"] == NOMES[job_id]
        assert job["needs"] == "mudancas"
        assert job["if"] == f"needs.mudancas.outputs['{saida}'] == 'true'"


def test_so_existem_mudancas_e_os_quatro_jobs(ci: dict[str, Any]) -> None:
    assert set(ci["jobs"]) == {"mudancas", *JOBS_PESADOS}


def _passo_decidir(ci: dict[str, Any]) -> dict[str, Any]:
    return next(p for p in ci["jobs"]["mudancas"]["steps"] if p.get("id") == "decidir")


def test_base_da_branch_e_o_merge_base(ci: dict[str, Any]) -> None:
    script = _passo_decidir(ci)["run"]
    assert "git merge-base origin/main HEAD" in script
    assert "github.event.before" in script or "EVENT_BEFORE" in script


def test_na_main_a_base_e_o_before_do_push(ci: dict[str, Any]) -> None:
    passo = _passo_decidir(ci)
    assert passo["env"]["EVENT_BEFORE"] == "${{ github.event.before }}"
    assert "refs/heads/main" in passo["run"]


def test_comando_do_decisor_usa_base_e_head(ci: dict[str, Any]) -> None:
    script = _passo_decidir(ci)["run"]
    assert "python3 backend/scripts/mudancas.py ci" in script
    assert '--base "$BASE"' in script
    assert '--head "${{ github.sha }}"' in script or '--head "$GITHUB_SHA"' in script


def _passos_do_backend(ci: dict[str, Any]) -> list[dict[str, Any]]:
    return ci["jobs"]["backend"]["steps"]


def test_backend_roda_o_eval_de_passo_falso_e_nada_dos_evals_antigos(ci: dict[str, Any]) -> None:
    """EQ-222 (spec 035): o roteiro da Power e o eval geral saem; o CI roda so o eval de passo."""
    comandos = [str(p.get("run", "")) for p in _passos_do_backend(ci)]
    assert "uv run python -m evals.passo --modo fake" in comandos
    todos = "\n".join(comandos)
    assert "evals.rodar" not in todos
    assert "evals.roteiro" not in todos
