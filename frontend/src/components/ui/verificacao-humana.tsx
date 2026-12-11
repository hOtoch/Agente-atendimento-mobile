"use client"

import { useEffect, useImperativeHandle, useRef, type Ref } from "react"

import { cn } from "@/lib/utils"

const URL_SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit"
const ID_SCRIPT = "script-turnstile"

type OpcoesTurnstile = {
  sitekey: string
  language: string
  theme: "auto" | "light" | "dark"
  callback: (token: string) => void
  "expired-callback": () => void
  "error-callback": () => void
}

type Turnstile = {
  render: (el: HTMLElement, opcoes: OpcoesTurnstile) => string
  reset: (idWidget?: string) => void
  remove: (idWidget?: string) => void
}

declare global {
  interface Window {
    turnstile?: Turnstile
  }
}

let carregamento: Promise<Turnstile> | null = null

/** Carrega o script da Cloudflare uma única vez (e reaproveita um `window.turnstile` que já exista). */
function carregarTurnstile(): Promise<Turnstile> {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  carregamento ??= new Promise<Turnstile>((resolver, rejeitar) => {
    const script = document.createElement("script")
    script.id = ID_SCRIPT
    script.src = URL_SCRIPT
    script.async = true
    script.defer = true
    script.onload = () => (window.turnstile ? resolver(window.turnstile) : rejeitar(new Error("turnstile ausente")))
    script.onerror = () => {
      carregamento = null
      script.remove()
      rejeitar(new Error("falha ao carregar o Turnstile"))
    }
    document.head.appendChild(script)
  })
  return carregamento
}

export type VerificacaoHumanaRef = {
  /** O token do Turnstile é de uso único: peça outro (e `onToken(null)` dispara na hora). */
  reiniciar: () => void
}

/**
 * Verificação humana (Cloudflare Turnstile, modo managed, em pt-br).
 * `onToken` recebe o token quando o widget aprova e `null` quando ele expira, falha ou é reiniciado.
 * Sem `siteKey` não renderiza nada (dev e testes).
 */
export function VerificacaoHumana({
  siteKey,
  onToken,
  tema = "auto",
  ref,
  className,
}: {
  siteKey?: string
  onToken: (token: string | null) => void
  /** `dark` no login, que vive num escopo escuro nos dois temas. */
  tema?: "auto" | "light" | "dark"
  ref?: Ref<VerificacaoHumanaRef>
  className?: string
}) {
  const alvo = useRef<HTMLDivElement>(null)
  const idWidget = useRef<string | null>(null)
  const aoReceber = useRef(onToken)

  useEffect(() => {
    aoReceber.current = onToken
  })

  useImperativeHandle(ref, () => ({
    reiniciar() {
      aoReceber.current(null)
      if (idWidget.current !== null) window.turnstile?.reset(idWidget.current)
    },
  }))

  useEffect(() => {
    if (!siteKey || !alvo.current) return
    const el = alvo.current
    let ativo = true
    function desenhar(turnstile: Turnstile) {
      if (!ativo) return
      idWidget.current = turnstile.render(el, {
        sitekey: siteKey as string,
        language: "pt-br",
        theme: tema,
        callback: (token) => aoReceber.current(token),
        "expired-callback": () => aoReceber.current(null),
        "error-callback": () => aoReceber.current(null),
      })
    }
    if (window.turnstile) desenhar(window.turnstile)
    else carregarTurnstile().then(desenhar, () => aoReceber.current(null))
    return () => {
      ativo = false
      if (idWidget.current !== null) window.turnstile?.remove(idWidget.current)
      idWidget.current = null
    }
  }, [siteKey, tema])

  if (!siteKey) return null
  return <div ref={alvo} data-slot="verificacao-humana" className={cn("flex justify-center", className)} />
}
