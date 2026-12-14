"""`TestadorPerfilRoteiro`: o teste automatico do perfil e o `--testar` da equipe, que sao o
mesmo `testar_perfil` dos casos de passo (`evals.passo.teste_perfil`; LLM real, teto de custo).
Traduz o resultado para o dominio e transforma o que e falha nossa (sem chave, modelo sem preco,
erro da LLM) em `ErroTeste`. O nome da classe vem do roteiro da Power, que a regua substituiu.

O `evals` so e importado na hora de testar: a API nao carrega os casos, so o worker.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import TYPE_CHECKING

from app.application.llm import ErroLLM, LLMPort
from app.application.perfil_atendimento.portas import ErroTeste
from app.domain.perfil_atendimento import PerfilAtendimento, ResultadoTeste
from app.domain.precos import PRECOS

if TYPE_CHECKING:
    from evals.passo.caso import CasoPasso

FabricaLLM = Callable[[str], LLMPort]


class TestadorPerfilRoteiro:
    """Implementa `TestadorPerfil`. `fabrica_llm`, `resolver_modelos` e `casos` existem para os
    testes trocarem a LLM e os casos por falsos; o padrao e o do `--testar` (`fabrica_real`,
    `resolver_modelos(None, None, None)` e todos os casos de passo)."""

    __test__ = False  # nao e classe de teste do pytest

    def __init__(
        self,
        fabrica_llm: FabricaLLM | None = None,
        *,
        resolver_modelos: Callable[[], tuple[str, str, str]] | None = None,
        casos: Sequence[CasoPasso] | None = None,
    ) -> None:
        self._fabrica = fabrica_llm
        self._resolver = resolver_modelos
        self._casos = casos

    def modelos(self) -> tuple[str, str, str]:
        """Agente, cliente simulado e juiz."""
        if self._resolver is not None:
            return self._resolver()
        from evals.passo.runner import resolver_modelos

        return resolver_modelos(None, None, None)

    @property
    def casos(self) -> Sequence[CasoPasso]:
        if self._casos is not None:
            return self._casos
        from evals.passo.caso import carregar_casos

        return carregar_casos()

    async def testar(self, perfil: PerfilAtendimento, teto_us: Decimal) -> ResultadoTeste:
        from evals.passo.runner import ChaveAusente, fabrica_real
        from evals.passo.teste_perfil import ClassificacaoCaso, testar_perfil

        modelos = self.modelos()
        modelo_agente, _cliente, modelo_juiz = modelos
        sem_preco = [m for m in dict.fromkeys((modelo_agente, modelo_juiz)) if m not in PRECOS]
        if sem_preco:
            raise ErroTeste(
                "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco)
            )
        try:
            r = await testar_perfil(
                perfil,
                self._fabrica or fabrica_real,
                teto_us,
                casos=self.casos,
                modelos=modelos,
            )
        except (ChaveAusente, ErroLLM) as exc:
            raise ErroTeste(str(exc)) from exc
        detalhes = r.para_dict()
        completo = r.completo
        if completo and not any(c.classificacao is ClassificacaoCaso.OK for c in r.casos):
            # Nenhum caso passou, nem no padrao: a LLM do agente caiu (o caso registra o erro e
            # a rodada segue). Sem isso, "ja falhava no padrao" em todos os casos aprovaria o
            # perfil.
            completo = False
            detalhes["completo"] = False
            detalhes["interrompido"] = "nenhum caso passou: o teste não vale (falha da LLM?)"
        return ResultadoTeste(
            completo=completo,
            controle_ok=r.controle_ok,
            # o dominio descreve o motivo por caso do roteiro (`MOTIVO_POR_CASO`)
            quebrados=tuple(r.quebrados_para_o_dono),
            custo_usd=r.custo_usd,
            detalhes=detalhes,
        )
