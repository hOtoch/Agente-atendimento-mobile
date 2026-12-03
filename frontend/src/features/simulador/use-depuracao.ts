"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import type { Cliente } from "@/features/inbox/use-inbox"

import { obterDepuracao, type Depuracao } from "./api"

export type StatusDepuracao = "vazio" | "carregando" | "pronto" | "erro"

/** A IA grava o rastro logo depois de enviar a resposta: busca de novo após este tempo e mais uma vez no segundo. */
const ATRASOS_APOS_RESPOSTA_MS = [800, 3000] as const

export type EstadoDepuracao = {
  status: StatusDepuracao
  dados: Depuracao | null
  /** Busca agora (botão Atualizar / Tentar de novo). */
  atualizar: () => void
  /** Chegou uma resposta pelo SSE: agenda as buscas que apanham o rastro novo. */
  sinalizarResposta: () => void
}

type Resultado = { chave: string; status: "pronto" | "vazio" | "erro"; dados: Depuracao | null }

/** Depuração da sessão do Simulador: rastro, ficha, estado e custo, sempre da busca mais recente. */
export function useDepuracao(lojaId: string, sessao: string | null, cliente?: Cliente): EstadoDepuracao {
  const chave = sessao ? `${lojaId}/${sessao}` : null
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const sequencia = useRef(0)
  const timers = useRef<ReturnType<typeof setTimeout>[]>([])
  const alvo = useRef({ lojaId, sessao, chave, cliente })
  const ultimo = useRef<Resultado | null>(null)

  const limparTimers = useCallback(() => {
    timers.current.forEach(clearTimeout)
    timers.current = []
  }, [])

  const buscar = useCallback((lojaAlvo: string, sessaoAlvo: string, chaveAlvo: string, clienteAlvo?: Cliente) => {
    const minha = ++sequencia.current
    const guardar = (r: Resultado) => {
      if (minha !== sequencia.current) return // fora de ordem ou de sessão antiga
      ultimo.current = r
      setResultado(r)
    }
    obterDepuracao(lojaAlvo, sessaoAlvo, clienteAlvo)
      .then((d) => {
        const semLead = d.lead_id === null || d.lead_id === undefined
        guardar({ chave: chaveAlvo, status: semLead ? "vazio" : "pronto", dados: semLead ? null : d })
      })
      .catch(() => guardar({ chave: chaveAlvo, status: "erro", dados: null }))
  }, [])

  useEffect(() => {
    alvo.current = { lojaId, sessao, chave, cliente }
    limparTimers()
    sequencia.current++ // descarta o que estava em voo da sessão anterior
    if (sessao && chave) buscar(lojaId, sessao, chave, cliente)
    return limparTimers
  }, [lojaId, sessao, chave, cliente, buscar, limparTimers])

  const atualizar = useCallback(() => {
    const { lojaId: l, sessao: s, chave: k, cliente: c } = alvo.current
    if (!s || !k) return
    // Com a depuração na tela a atualização é silenciosa; sem ela (erro/vazio), volta ao carregando.
    if (ultimo.current?.status !== "pronto") {
      ultimo.current = null
      setResultado(null)
    }
    buscar(l, s, k, c)
  }, [buscar])

  const sinalizarResposta = useCallback(() => {
    if (!alvo.current.sessao) return
    limparTimers()
    timers.current = ATRASOS_APOS_RESPOSTA_MS.map((atraso) => setTimeout(atualizar, atraso))
  }, [atualizar, limparTimers])

  const atual = chave !== null && resultado?.chave === chave ? resultado : null
  const status: StatusDepuracao = chave === null ? "vazio" : (atual?.status ?? "carregando")
  return { status, dados: atual?.dados ?? null, atualizar, sinalizarResposta }
}
