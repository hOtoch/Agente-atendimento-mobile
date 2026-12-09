"use client"

import { ChevronRight } from "lucide-react"
import { useState, type ReactNode } from "react"

import { cn } from "@/lib/utils"

/**
 * Bloco fechado (`<details>`): o título fica à vista e o conteúdo abre sob demanda.
 * Controlado quando recebe `aberto` e `aoMudar`: quem salva abre o bloco se o erro for de um campo de dentro.
 * Só com `aberto` (sem `aoMudar`), `aberto` virando true força abrir e o usuário ainda pode fechar.
 */
export function Expansivel({
  titulo,
  aberto,
  aoMudar,
  children,
  className,
}: {
  titulo: string
  aberto?: boolean
  aoMudar?: (aberto: boolean) => void
  children: ReactNode
  className?: string
}) {
  const [interno, setInterno] = useState(aberto ?? false)
  const [anterior, setAnterior] = useState(aberto)
  // Sem controle total, o que vem em `aberto` sobrescreve o estado de dentro quando muda.
  if (aberto !== anterior) {
    setAnterior(aberto)
    if (aberto !== undefined) setInterno(aberto)
  }
  const controlado = aberto !== undefined && aoMudar !== undefined
  const estaAberto = controlado ? aberto : interno

  return (
    <details
      data-slot="expansivel"
      open={estaAberto}
      className={cn("group rounded-lg border border-border bg-card", className)}
    >
      <summary
        onClick={(e) => {
          e.preventDefault()
          const novo = !estaAberto
          if (!controlado) setInterno(novo)
          aoMudar?.(novo)
        }}
        className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-4 py-3 text-sm font-medium text-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden"
      >
        <ChevronRight
          aria-hidden="true"
          className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-90"
        />
        {titulo}
      </summary>
      <div className="flex min-w-0 flex-col gap-4 border-t border-border px-4 py-4">{children}</div>
    </details>
  )
}
