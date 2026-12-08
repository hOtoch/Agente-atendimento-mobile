import { Check } from "lucide-react"

import { cn } from "@/lib/utils"

export type EstadoCapitulo = "pronto" | "agora" | "a-seguir"

export type ItemCapitulo = {
  id: string
  titulo: string
  estado: EstadoCapitulo
  /** Linha extra sob o estado (ex.: "2 de 4"). */
  detalhe?: string
}

const TEXTO_ESTADO: Record<EstadoCapitulo, string> = {
  pronto: "Pronto",
  agora: "Agora",
  "a-seguir": "A seguir",
}

const COR_ESTADO: Record<EstadoCapitulo, string> = {
  pronto: "text-success",
  agora: "text-primary",
  "a-seguir": "text-muted-foreground",
}

/**
 * Os cartões de capítulo do topo de um fluxo longo: lista ordenada de botões, o atual com
 * `aria-current="step"`. O estado vai sempre em texto, além da cor. Quebra em vez de rolar de lado.
 */
export function Capitulos({
  itens,
  aoEscolher,
  rotulo,
  className,
}: {
  itens: ItemCapitulo[]
  aoEscolher: (id: string) => void
  /** Nome acessível da lista. */
  rotulo: string
  className?: string
}) {
  return (
    <ol
      data-slot="capitulos"
      aria-label={rotulo}
      className={cn("grid grid-cols-3 gap-2", className)}
    >
      {itens.map((item, i) => {
        const atual = item.estado === "agora"
        return (
          <li key={item.id} className="min-w-0">
            <button
              type="button"
              data-estado={item.estado}
              aria-current={atual ? "step" : undefined}
              onClick={() => aoEscolher(item.id)}
              className={cn(
                "flex h-full w-full min-w-0 flex-col items-start gap-0.5 rounded-xl bg-card p-3 text-left text-card-foreground outline-none transition-colors",
                "ring-1 ring-foreground/10 hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring",
                atual && "ring-2 ring-primary",
              )}
            >
              <span className="text-xs text-muted-foreground">Capítulo {i + 1}</span>
              <span className="font-heading text-sm font-semibold break-words">{item.titulo}</span>
              <span className={cn("flex items-center gap-1 text-xs font-medium", COR_ESTADO[item.estado])}>
                {item.estado === "pronto" ? <Check aria-hidden="true" className="size-3.5" /> : null}
                {TEXTO_ESTADO[item.estado]}
              </span>
              {item.detalhe ? <span className="text-xs text-muted-foreground">{item.detalhe}</span> : null}
            </button>
          </li>
        )
      })}
    </ol>
  )
}
