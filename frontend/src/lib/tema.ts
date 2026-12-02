"use client"

import { useCallback, useLayoutEffect, useSyncExternalStore } from "react"

import { aplicarTema, CHAVE_TEMA, CONSULTA_ESCURO, EVENTO_TEMA, temaInicial, type Tema } from "./tema-base"

export { aplicarTema, CHAVE_TEMA, SCRIPT_TEMA, temaInicial, type Tema } from "./tema-base"

function lerSalvo(): string | null {
  try {
    return localStorage.getItem(CHAVE_TEMA)
  } catch {
    return null
  }
}

function sistemaEscuro(): boolean {
  try {
    return typeof window.matchMedia === "function" && window.matchMedia(CONSULTA_ESCURO).matches
  } catch {
    return false
  }
}

function assinar(aviso: () => void): () => void {
  window.addEventListener(EVENTO_TEMA, aviso)
  return () => window.removeEventListener(EVENTO_TEMA, aviso)
}

function temaAtual(): Tema {
  return document.documentElement.classList.contains("dark") ? "escuro" : "claro"
}

/**
 * Tema da página. A fonte da verdade é o `<html>` (o `SCRIPT_TEMA` já o ajustou antes da pintura);
 * o storage só guarda a escolha explícita. Com o storage bloqueado, segue o sistema e alterna em memória.
 */
export function useTema(): { tema: Tema; alternar: () => void } {
  const tema = useSyncExternalStore<Tema>(assinar, temaAtual, () => "claro")

  // Sem o script (testes) ou depois do remonte do modo dev, que limpa os atributos do <html>.
  useLayoutEffect(() => {
    if (!document.documentElement.dataset.tema) {
      aplicarTema(temaInicial(lerSalvo(), sistemaEscuro()))
    }
  }, [])

  const alternar = useCallback(() => {
    const proximo: Tema = temaAtual() === "escuro" ? "claro" : "escuro"
    aplicarTema(proximo)
    try {
      localStorage.setItem(CHAVE_TEMA, proximo)
    } catch {
      // storage bloqueado: a escolha vale só até recarregar.
    }
  }, [])

  return { tema, alternar }
}
