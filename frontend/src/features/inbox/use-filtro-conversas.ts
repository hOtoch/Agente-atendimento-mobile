"use client"

import { useCallback, useSyncExternalStore } from "react"

import { FILTRO_TODAS, type FiltroConversas } from "./regras"

/** `localStorage`: o filtro do gerente na Lista, por loja (`todas`, `minhas` ou o id de um vendedor). */
export const chaveFiltroConversas = (lojaId: string) => `equaitor:conversas-filtro:${lojaId}`

const EVENTO = "equaitor:conversas-filtro-mudou"

// Só vale quando o storage está bloqueado: aí a escolha dura até recarregar.
const memoria = new Map<string, string>()

function ler(lojaId: string): string {
  try {
    return localStorage.getItem(chaveFiltroConversas(lojaId)) ?? FILTRO_TODAS
  } catch {
    return memoria.get(lojaId) ?? FILTRO_TODAS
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

/** Filtro da Lista lembrado no navegador. No servidor (e na hidratação) é "todas". */
export function useFiltroConversas(lojaId: string): [FiltroConversas, (filtro: FiltroConversas) => void] {
  const filtro = useSyncExternalStore(
    assinar,
    () => ler(lojaId),
    () => FILTRO_TODAS,
  )

  const escolher = useCallback(
    (novo: FiltroConversas) => {
      memoria.set(lojaId, novo)
      try {
        if (novo === FILTRO_TODAS) localStorage.removeItem(chaveFiltroConversas(lojaId))
        else localStorage.setItem(chaveFiltroConversas(lojaId), novo)
      } catch {
        // storage bloqueado: vale só até recarregar.
      }
      window.dispatchEvent(new Event(EVENTO))
    },
    [lojaId],
  )

  return [filtro, escolher]
}
