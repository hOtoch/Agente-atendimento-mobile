import { useId } from "react"

import { cn } from "@/lib/utils"

/**
 * Bloco de leitura: mostra um texto longo exatamente como é (quebras de linha preservadas),
 * em fonte mono, com rolagem por teclado. Serve para o que a pessoa só confere e não edita.
 */
export function BlocoLeitura({
  titulo,
  children,
  className,
}: {
  titulo: string
  children: string
  className?: string
}) {
  const id = useId()
  return (
    <div data-slot="bloco-leitura" className={cn("flex flex-col gap-2", className)}>
      <h4 id={id} className="font-heading text-sm font-semibold">
        {titulo}
      </h4>
      <div
        role="region"
        aria-labelledby={id}
        tabIndex={0}
        className="max-h-96 overflow-auto rounded-lg border border-border bg-muted p-4 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <pre className="font-mono text-sm leading-relaxed break-words whitespace-pre-wrap text-foreground">
          {children}
        </pre>
      </div>
    </div>
  )
}
