import type { LucideIcon } from "lucide-react"

import { Selo, type TomSelo } from "@/components/ui/selo"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

export type TomEstado = "neutro" | "ok" | "atencao" | "erro"

const TOM_SELO: Record<Exclude<TomEstado, "neutro">, TomSelo> = {
  ok: "sucesso",
  atencao: "aviso",
  erro: "perigo",
}

/**
 * Um bloco da grade de Ajustes: ícone, nome e estado, num único botão que abre o painel do ajuste.
 * Com `tom` diferente de `neutro` o estado leva bolinha + palavra (nunca só cor); `estado={null}` = carregando.
 */
export function BlocoAjuste({
  icone: Icone,
  nome,
  estado,
  tom = "neutro",
  onAbrir,
  className,
}: {
  icone: LucideIcon
  nome: string
  /** O estado em poucas palavras; `null` = ainda carregando (esqueleto). */
  estado: string | null
  tom?: TomEstado
  onAbrir: () => void
  className?: string
}) {
  return (
    <button
      type="button"
      data-slot="bloco-ajuste"
      aria-label={estado === null ? nome : `${nome}, ${estado}`}
      onClick={onAbrir}
      className={cn(
        "flex w-full flex-col items-start gap-3 rounded-xl border border-border bg-card p-4 text-left text-card-foreground transition-colors outline-none",
        "hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground"
      >
        <Icone className="size-5" />
      </span>
      <span className="flex flex-col gap-1">
        <span className="font-heading text-sm font-medium text-foreground">{nome}</span>
        {estado === null ? (
          <Skeleton className="h-4 w-20" />
        ) : tom === "neutro" ? (
          <span className="text-sm text-muted-foreground">{estado}</span>
        ) : (
          <Selo tom={TOM_SELO[tom]}>{estado}</Selo>
        )}
      </span>
    </button>
  )
}
