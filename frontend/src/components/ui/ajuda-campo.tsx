"use client"

import { useId, useState, type ReactNode } from "react"

import { cn } from "@/lib/utils"

/** Estado do "?" (aberto/fechado) e o id do texto que ele controla. */
export function useAjuda() {
  const [aberta, setAberta] = useState(false)
  const textoId = useId()
  return { aberta, textoId, alternar: () => setAberta((a) => !a) }
}

/** O botão "?": nome acessível "Ajuda: <rotulo>", `aria-expanded` e `aria-controls` do texto. */
export function AjudaBotao({
  rotulo,
  aberta,
  textoId,
  aoAlternar,
  className,
}: {
  rotulo: string
  aberta: boolean
  textoId: string
  aoAlternar: () => void
  className?: string
}) {
  return (
    <button
      type="button"
      data-slot="ajuda-botao"
      aria-label={`Ajuda: ${rotulo}`}
      aria-expanded={aberta}
      aria-controls={textoId}
      onClick={aoAlternar}
      className={cn(
        "inline-flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ring-1 ring-foreground/20 transition-colors outline-none",
        "focus-visible:ring-2 focus-visible:ring-ring",
        aberta ? "bg-primary text-primary-foreground ring-primary" : "bg-muted text-muted-foreground hover:text-foreground",
        className,
      )}
    >
      <span aria-hidden="true">?</span>
    </button>
  )
}

/** O texto da ajuda; só existe no DOM enquanto aberto. */
export function AjudaTexto({
  id,
  aberta,
  children,
  className,
}: {
  id: string
  aberta: boolean
  children: ReactNode
  className?: string
}) {
  if (!aberta) return null
  return (
    <div id={id} data-slot="ajuda-texto" className={cn("text-sm text-muted-foreground", className)}>
      {children}
    </div>
  )
}

/**
 * O "?" que mostra e esconde uma explicação logo abaixo (fechada por padrão).
 * Para pôr o botão ao lado de um título e o texto abaixo dele, use `useAjuda`, `AjudaBotao` e `AjudaTexto`.
 */
export function AjudaCampo({
  rotulo,
  children,
  className,
}: {
  /** Sobre o que é a ajuda: vira o nome acessível "Ajuda: <rotulo>". */
  rotulo: string
  children: ReactNode
  className?: string
}) {
  const { aberta, textoId, alternar } = useAjuda()
  return (
    <div data-slot="ajuda-campo" className={cn("flex flex-col items-start gap-2", className)}>
      <AjudaBotao rotulo={rotulo} aberta={aberta} textoId={textoId} aoAlternar={alternar} />
      <AjudaTexto id={textoId} aberta={aberta}>
        {children}
      </AjudaTexto>
    </div>
  )
}
