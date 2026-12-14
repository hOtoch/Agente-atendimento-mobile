"""SHIM temporario (EQ-222): o executor do eval geral saiu; sobrou so o que o teste automatico do
perfil de atendimento ainda importa daqui (`ChaveAusente`, `FabricaLLM`, `fabrica_real`, agora em
`evals/passo/llm.py`). O orquestrador apaga este arquivo quando a EQ-221 (que move o teste do
perfil para `evals/passo/`) entrar na `main`."""

from evals.passo.llm import ChaveAusente, FabricaLLM, chave_faltando, fabrica_real

__all__ = ["ChaveAusente", "FabricaLLM", "chave_faltando", "fabrica_real"]
