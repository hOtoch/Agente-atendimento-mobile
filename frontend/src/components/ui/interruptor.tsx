"use client"

import { Switch } from "@/components/ui/switch"
import { cn } from "@/lib/utils"

/**
 * Liga/desliga com o estado escrito ao lado ("Ligado"/"Desligado"): nunca só pela posição ou cor.
 * `rotulo` é o nome acessível (`aria-label`). `ocupado` trava o clique enquanto salva.
 */
export function Interruptor({
  rotulo,
  marcado,
  aoMudar,
  desabilitado = false,
  ocupado = false,
  className,
}: {
  rotulo: string
  marcado: boolean
  aoMudar: (valor: boolean) => void
  desabilitado?: boolean
  ocupado?: boolean
  className?: string
}) {
  return (
    <span data-slot="interruptor" className={cn("inline-flex items-center gap-2", className)}>
      <Switch
        aria-label={rotulo}
        aria-busy={ocupado || undefined}
        checked={marcado}
        disabled={desabilitado || ocupado}
        onCheckedChange={(valor) => aoMudar(valor)}
      />
      <span className="text-sm font-medium text-foreground">{marcado ? "Ligado" : "Desligado"}</span>
    </span>
  )
}
