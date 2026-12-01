"use client"

import { useCallback, useSyncExternalStore } from "react"

/** `localStorage`: "1" = barra recolhida; ausente = expandida. */
export const CHAVE_BARRA_RECOLHIDA = "equaitor:barra-recolhida"

const EVENTO = "equaitor:barra-mudou"

// Só vale quando o storage está bloqueado: aí a escolha dura até recarregar.
let memoria = false

function ler(): boolean {
  try {
    return localStorage.getItem(CHAVE_BARRA_RECOLHIDA) === "1"
  } catch {
    return memoria
  }
}

function assinar(aviso: () => void): () => void {
  window.addEventListener(EVENTO, aviso)
  window.addEventListener("storage", aviso)
  return () => {
    window.removeEventListener(EVENTO, aviso)
    window.removeEventListener("storage", aviso)
  }
}

/** Estado da barra lateral recolhida, lembrado no navegador. No servidor (e na hidratação) é "expandida". */
export function useBarraRecolhida(): { recolhida: boolean; alternar: () => void } {
  const recolhida = useSyncExternalStore(assinar, ler, () => false)

  const alternar = useCallback(() => {
    const proxima = !ler()
    memoria = proxima
    try {
      if (proxima) localStorage.setItem(CHAVE_BARRA_RECOLHIDA, "1")
      else localStorage.removeItem(CHAVE_BARRA_RECOLHIDA)
    } catch {
      // storage bloqueado: vale só até recarregar.
    }
    window.dispatchEvent(new Event(EVENTO))
  }, [])

  return { recolhida, alternar }
}
