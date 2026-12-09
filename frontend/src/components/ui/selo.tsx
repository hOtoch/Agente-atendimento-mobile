import type { ReactNode } from "react"

import { cn } from "@/lib/utils"

export type TomSelo = "sucesso" | "aviso" | "perigo" | "neutro"

/* Classes literais (o Tailwind só gera o que enxerga no código). */
const BOLINHA: Record<TomSelo, string> = {
  sucesso: "bg-success",
  aviso: "bg-warning",
  perigo: "bg-danger",
  neutro: "bg-muted-foreground",
}

/** Bolinha colorida + texto curto (uma ou duas palavras). Nunca só cor: o texto sempre aparece. */
export function Selo({ tom, children, className }: { tom: TomSelo; children: ReactNode; className?: string }) {
  return (
    <span
      data-slot="selo"
      data-tom={tom}
      className={cn("inline-flex items-center gap-1.5 text-sm font-medium text-foreground", className)}
    >
      <span aria-hidden="true" className={cn("size-2 shrink-0 rounded-full", BOLINHA[tom])} />
      {children}
    </span>
  )
}
