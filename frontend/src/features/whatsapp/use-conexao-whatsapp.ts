"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import type { Cliente } from "@/features/onboarding/grades"
import type { EstadoConexao } from "@/lib/api"

/** Status a cada 3 s; QR novo a cada 20 s (ele expira); depois de 120 s sem leitura, pausa. */
export const INTERVALO_STATUS_MS = 3000
export const INTERVALO_QR_MS = 20000
export const LIMITE_QR_MS = 120000

type Status = { estado: EstadoConexao; numero: string | null }
type Conectando = { estado: EstadoConexao; qr: string | null }

export type Conexao = {
  /** `null` = carregando. */
  estado: EstadoConexao | null
  numero: string | null
  qr: string | null
  /** Passou `LIMITE_QR_MS` sem leitura: a renovação parou e a tela mostra "Gerar novo QR". */
  qrExpirou: boolean
  indisponivel: boolean
  /** Conectando ou desvinculando. */
  ocupado: boolean
  /** Também serve para "Gerar novo QR" e "Tentar de novo". */
  conectar: () => Promise<void>
  /** `true` = desvinculou. */
  desvincular: () => Promise<boolean>
}

/** `null` = a API ou a Evolution não respondeu (502, rede caída). */
async function buscarStatus(cliente: Cliente, lojaId: string): Promise<Status | null> {
  try {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/whatsapp/status", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? { estado: data.status, numero: data.numero } : null
  } catch {
    return null
  }
}

/** Cria a instância (se preciso) e traz o QR; `null` = Evolution indisponível. */
async function buscarConexao(cliente: Cliente, lojaId: string): Promise<Conectando | null> {
  try {
    const { data, response } = await cliente.POST("/lojas/{loja_id}/whatsapp/conectar", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? { estado: data.status, qr: data.qr_base64 ?? null } : null
  } catch {
    return null
  }
}

async function enviarDesvincular(cliente: Cliente, lojaId: string): Promise<Status | null> {
  try {
    const { data, response } = await cliente.POST("/lojas/{loja_id}/whatsapp/desvincular", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? { estado: data.status, numero: data.numero } : null
  } catch {
    return null
  }
}

/**
 * O estado da conexão do WhatsApp da loja. Ao montar lê o status; com "conectando" já pede o QR. Enquanto
 * espera a leitura acompanha o status e renova o QR; passados `LIMITE_QR_MS` desde o último Conectar da pessoa,
 * para (evita a aba esquecida gerando QR sem fim) e marca `qrExpirou`.
 */
export function useConexaoWhatsapp(cliente: Cliente, lojaId: string, onMudou?: () => void): Conexao {
  const [estado, setEstado] = useState<EstadoConexao | null>(null)
  const [numero, setNumero] = useState<string | null>(null)
  const [qr, setQrEstado] = useState<string | null>(null)
  const [qrExpirou, setQrExpirou] = useState(false)
  const [indisponivel, setIndisponivel] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [acompanhando, setAcompanhando] = useState(false)
  // Sobe a cada Conectar / Gerar novo QR da pessoa: reinicia os relógios do acompanhamento.
  const [rodada, setRodada] = useState(0)
  const montado = useRef(true)
  const temQr = useRef(false)
  const estadoAtual = useRef<EstadoConexao | null>(null)
  const aoMudar = useRef(onMudou)

  useEffect(() => {
    aoMudar.current = onMudou
  })

  const definirQr = useCallback((valor: string | null) => {
    temQr.current = valor !== null
    setQrEstado(valor)
  }, [])

  const aplicarStatus = useCallback(
    (status: Status | null) => {
      if (!montado.current) return
      setIndisponivel(status === null)
      if (status === null) return
      const anterior = estadoAtual.current
      estadoAtual.current = status.estado
      setEstado(status.estado)
      setNumero(status.estado === "conectado" ? status.numero : null)
      if (status.estado === "conectado") {
        definirQr(null)
        setQrExpirou(false)
        setAcompanhando(false)
        if (anterior !== null && anterior !== "conectado") aoMudar.current?.()
      }
    },
    [definirQr],
  )

  const conectar = useCallback(async (): Promise<void> => {
    setOcupado(true)
    const conexao = await buscarConexao(cliente, lojaId)
    if (!montado.current) return
    setOcupado(false)
    setIndisponivel(conexao === null)
    if (conexao === null) return
    if (conexao.estado === "conectado") {
      aplicarStatus(await buscarStatus(cliente, lojaId))
      return
    }
    estadoAtual.current = conexao.estado
    setEstado(conexao.estado)
    setNumero(null)
    definirQr(conexao.qr)
    setQrExpirou(false)
    setAcompanhando(true)
    setRodada((r) => r + 1)
  }, [cliente, lojaId, aplicarStatus, definirQr])

  const desvincular = useCallback(async (): Promise<boolean> => {
    setOcupado(true)
    const status = await enviarDesvincular(cliente, lojaId)
    if (!montado.current) return status !== null
    setOcupado(false)
    if (status === null) return false
    estadoAtual.current = status.estado
    setEstado(status.estado)
    setNumero(null)
    definirQr(null)
    setQrExpirou(false)
    setAcompanhando(false)
    setIndisponivel(false)
    aoMudar.current?.()
    return true
  }, [cliente, lojaId, definirQr])

  useEffect(() => {
    montado.current = true
    let ativo = true
    void (async () => {
      const status = await buscarStatus(cliente, lojaId)
      if (!ativo) return
      aplicarStatus(status)
      if (status?.estado === "conectando") await conectar()
    })()
    return () => {
      ativo = false
      montado.current = false
    }
  }, [cliente, lojaId, aplicarStatus, conectar])

  useEffect(() => {
    if (!acompanhando) return
    let ativo = true
    let consultando = false
    let renovando = false
    const intervalos: ReturnType<typeof setInterval>[] = []

    const renovar = async () => {
      if (renovando || !ativo) return
      renovando = true
      try {
        const conexao = await buscarConexao(cliente, lojaId)
        if (!ativo || !montado.current) return
        setIndisponivel(conexao === null)
        if (conexao === null) return
        if (conexao.estado === "conectado") {
          const status = await buscarStatus(cliente, lojaId)
          if (ativo) aplicarStatus(status)
          return
        }
        estadoAtual.current = conexao.estado
        setEstado(conexao.estado)
        definirQr(conexao.qr)
      } finally {
        renovando = false
      }
    }

    const expirar = setTimeout(() => {
      ativo = false
      intervalos.forEach(clearInterval)
      definirQr(null)
      setQrExpirou(true)
      setAcompanhando(false)
    }, LIMITE_QR_MS)

    const idStatus = setInterval(async () => {
      if (consultando || !ativo) return
      consultando = true
      try {
        const status = await buscarStatus(cliente, lojaId)
        if (!ativo) return
        aplicarStatus(status)
        // sem QR ainda (instância recém-criada): tenta de novo já neste ciclo
        if (status !== null && status.estado !== "conectado" && !temQr.current) await renovar()
      } finally {
        consultando = false
      }
    }, INTERVALO_STATUS_MS)

    const idQr = setInterval(() => void renovar(), INTERVALO_QR_MS)
    intervalos.push(idStatus, idQr)

    return () => {
      ativo = false
      clearTimeout(expirar)
      intervalos.forEach(clearInterval)
    }
  }, [acompanhando, rodada, cliente, lojaId, aplicarStatus, definirQr])

  return { estado, numero, qr, qrExpirou, indisponivel, ocupado, conectar, desvincular }
}
