"""Carrega scripts de `scripts/` como modulo (scripts/ nao e pacote)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

BACKEND = Path(__file__).resolve().parents[3]


def carregar_custos() -> ModuleType:
    if "custos" in sys.modules:
        return sys.modules["custos"]
    spec = importlib.util.spec_from_file_location("custos", BACKEND / "scripts" / "custos.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["custos"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def carregar_script(nome: str) -> ModuleType:
    """`scripts/<nome>.py` como modulo (registrado em `sys.modules` com o proprio nome)."""
    if nome in sys.modules:
        return sys.modules[nome]
    spec = importlib.util.spec_from_file_location(nome, BACKEND / "scripts" / f"{nome}.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo
