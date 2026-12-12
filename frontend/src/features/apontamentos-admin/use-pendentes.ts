"use client"

import { useEffect, useState } from "react"

import { api } from "@/lib/api"

/** Evento que a tela da fila dispara ao gravar uma decisão: o contador do menu busca de novo. */
export const EVENTO_PENDENTES = "apontamentos-admin:pendentes-mudaram"

export function avisarMudancaDePendentes() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(EVENTO_PENDENTES))
}

/**
 * Total de apontamentos que esperam decisão (contador do menu do admin). `null` enquanto não há número
 * (não é admin, carregando ou falha: o menu fica sem contador). Busca ao trocar de rota e quando uma
 * decisão é gravada; `rota` só serve de gatilho.
 */
export function usePendentes(ativo: boolean, rota: string): number | null {
  const [total, setTotal] = useState<number | null>(null)
  const [versao, setVersao] = useState(0)

  useEffect(() => {
    if (!ativo) return
    const aoMudar = () => setVersao((v) => v + 1)
    window.addEventListener(EVENTO_PENDENTES, aoMudar)
    return () => window.removeEventListener(EVENTO_PENDENTES, aoMudar)
  }, [ativo])

  useEffect(() => {
    if (!ativo) return
    let vigente = true
    api
      .GET("/admin/apontamentos/pendentes")
      .then(({ data }) => {
        if (vigente) setTotal(data?.total ?? null)
      })
      .catch(() => {
        if (vigente) setTotal(null)
      })
    return () => {
      vigente = false
    }
  }, [ativo, rota, versao])

  return ativo ? total : null
}
