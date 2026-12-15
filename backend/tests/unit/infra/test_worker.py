"""O worker nao tem mais o teste automatico do perfil de atendimento (spec 045)."""

from __future__ import annotations

from app.infra import worker


def test_worker_sem_job_de_teste_de_perfil() -> None:
    funcoes = {f.name for f in worker.WorkerSettings.functions}  # type: ignore[attr-defined]
    crons = {c.name for c in worker.WorkerSettings.cron_jobs}  # type: ignore[attr-defined]
    assert "testar_perfil_atendimento" not in funcoes
    assert "varrer_testes_perfil" not in crons
    assert not hasattr(worker, "testar_perfil_atendimento")
    assert not hasattr(worker, "varrer_testes_perfil")
    assert {"vigia", "executar_rodada_eval"} <= funcoes  # o resto segue registrado


def test_a_fila_do_teste_de_perfil_saiu_da_infra() -> None:
    from app.infra import composicao, perfil_atendimento

    assert not hasattr(perfil_atendimento, "FilaTesteArq")
    assert not hasattr(perfil_atendimento, "FUNCAO_TESTAR_PERFIL")
    assert not hasattr(composicao, "criar_teste_de_perfil")
    assert not hasattr(composicao, "criar_varredura_de_testes")
