"""`get_verificador_humano`: sem TURNSTILE_SECRET a verificacao fica desligada."""

from app.adapters.outbound.auth.turnstile import TurnstileCloudflare
from app.infra.dependencias import get_verificador_humano
from app.infra.settings import Settings


def test_sem_segredo_nao_verifica() -> None:
    assert get_verificador_humano(Settings(turnstile_secret="")) is None


def test_com_segredo_devolve_o_turnstile() -> None:
    assert isinstance(get_verificador_humano(Settings(turnstile_secret="s")), TurnstileCloudflare)
