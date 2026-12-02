from uuid import uuid4

from app.application.auth.casos_de_uso import identidade_de
from app.application.auth.memoria import MemoriaUsuarios
from app.domain.onboarding import SituacaoAgente


async def test_identidade_traz_a_situacao_da_loja() -> None:
    memoria = MemoriaUsuarios()
    loja = uuid4()
    memoria.adicionar_loja(loja, "Loja X")
    padrao = memoria.adicionar(loja, "a@a.com", "h")
    assert identidade_de(padrao).situacao_agente is SituacaoAgente.LIBERADO

    memoria.definir_situacao(loja, SituacaoAgente.AGUARDANDO_ONBOARDING)
    usuario = await memoria.obter_por_email("a@a.com")
    assert usuario is not None
    assert identidade_de(usuario).situacao_agente is SituacaoAgente.AGUARDANDO_ONBOARDING
