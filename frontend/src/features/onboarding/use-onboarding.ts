"use client"

import { useCallback, useEffect, useState } from "react"

import type { Cliente } from "./grades"
import type { EstadoOnboarding } from "./passos"

async function buscarEstado(cliente: Cliente, lojaId: string): Promise<EstadoOnboarding | null> {
  try {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/onboarding", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? data : null
  } catch {
    return null
  }
}

/**
 * Estado do onboarding (`GET /onboarding`): abas, progresso e pendências de envio.
 * `recarregar` busca de novo (depois de salvar uma grade, trocar de aba...); `aplicar` usa o
 * estado que um `PUT`/`POST` já devolveu, sem nova ida à API.
 */
export function useOnboarding(cliente: Cliente, lojaId: string) {
  const [estado, setEstado] = useState<EstadoOnboarding | null>(null)
  const [falha, setFalha] = useState(false)
  const [versao, setVersao] = useState(0)

  useEffect(() => {
    let ativo = true
    void buscarEstado(cliente, lojaId).then((resultado) => {
      if (!ativo) return
      // Falha depois de já ter carregado: mantém o último estado em vez de esvaziar a tela.
      if (resultado) setEstado(resultado)
      setFalha(resultado === null)
    })
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, versao])

  const recarregar = useCallback(() => setVersao((v) => v + 1), [])
  const aplicar = useCallback((novo: EstadoOnboarding) => {
    setEstado(novo)
    setFalha(false)
  }, [])
  return { estado, falha, recarregar, aplicar }
}
