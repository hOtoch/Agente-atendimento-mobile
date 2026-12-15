"use client"

import { useId, useState } from "react"
import { Check, ChevronDown, Circle, CircleDot, Clock, type LucideIcon } from "lucide-react"

import { Progresso } from "@/components/ui/progresso"
import { cn } from "@/lib/utils"

export type EstadoEtapa = "feita" | "agora" | "adiada" | "falta"
export type ItemTrilha = { id: string; rotulo: string; estado: EstadoEtapa; opcional?: boolean }
export type GrupoTrilha = { titulo: string; itens: ItemTrilha[] }

const PALAVRA: Record<EstadoEtapa, string> = {
  feita: "Feita",
  agora: "Agora",
  adiada: "Na reunião",
  falta: "Falta",
}

const ICONE: Record<EstadoEtapa, LucideIcon> = {
  feita: Check,
  agora: CircleDot,
  adiada: Clock,
  falta: Circle,
}

const COR_ESTADO: Record<EstadoEtapa, string> = {
  feita: "text-success",
  agora: "text-primary",
  adiada: "text-muted-foreground",
  falta: "text-muted-foreground",
}

/**
 * A trilha vertical de um fluxo em etapas: grupos com título e, em cada etapa, um botão com ícone e a
 * palavra do estado (nunca só cor). A etapa "agora" leva `aria-current="step"`. No topo, "N de M prontas"
 * com a barra. De `lg` para cima é uma lista; abaixo disso vira um botão "Etapa N de M · <rótulo>" que abre a lista.
 */
export function TrilhaEtapas({
  grupos,
  progresso,
  aoEscolher,
  rotulo,
  className,
}: {
  grupos: GrupoTrilha[]
  /** "N de M prontas". */
  progresso: { atual: number; total: number }
  aoEscolher: (id: string) => void
  /** Nome acessível da navegação. */
  rotulo: string
  className?: string
}) {
  const [aberta, setAberta] = useState(false)
  const idLista = useId()

  const itens = grupos.flatMap((g) => g.itens)
  const posicao = itens.findIndex((i) => i.estado === "agora")
  const textoAtual =
    posicao >= 0 ? `Etapa ${posicao + 1} de ${itens.length} · ${itens[posicao].rotulo}` : "Etapas"

  return (
    <nav
      data-slot="trilha-etapas"
      aria-label={rotulo}
      className={cn("flex min-w-0 flex-col gap-3 lg:w-56", className)}
    >
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium text-foreground">
          {progresso.atual} de {progresso.total} prontas
        </p>
        <Progresso
          atual={progresso.atual}
          total={progresso.total}
          rotulo="Etapas prontas"
          className="[&>p]:hidden"
        />
      </div>

      <button
        type="button"
        aria-expanded={aberta}
        aria-controls={idLista}
        onClick={() => setAberta((a) => !a)}
        className={cn(
          "flex w-full items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2 text-left text-sm font-medium text-card-foreground outline-none lg:hidden",
          "hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring",
        )}
      >
        <span className="min-w-0 break-words">{textoAtual}</span>
        <ChevronDown
          aria-hidden="true"
          className={cn("size-4 shrink-0 text-muted-foreground transition-transform", aberta && "rotate-180")}
        />
      </button>

      <div
        id={idLista}
        data-aberta={aberta ? "true" : "false"}
        className={cn("flex-col gap-4 lg:flex", aberta ? "flex" : "hidden")}
      >
        {grupos.map((grupo, g) => {
          const idTitulo = `${idLista}-grupo-${g}`
          return (
            <div key={`${g}-${grupo.titulo}`} className="flex flex-col gap-1">
              <p id={idTitulo} className="px-2 text-xs font-medium text-muted-foreground">
                {grupo.titulo}
              </p>
              <ol aria-labelledby={idTitulo} className="flex flex-col gap-0.5">
                {grupo.itens.map((item) => {
                  const Icone = ICONE[item.estado]
                  const atual = item.estado === "agora"
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        data-estado={item.estado}
                        aria-current={atual ? "step" : undefined}
                        onClick={() => {
                          setAberta(false)
                          aoEscolher(item.id)
                        }}
                        className={cn(
                          "flex w-full min-w-0 items-start gap-2 rounded-lg px-2 py-1.5 text-left outline-none transition-colors",
                          "hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring",
                          atual && "bg-muted ring-1 ring-primary",
                        )}
                      >
                        <Icone aria-hidden="true" className={cn("mt-0.5 size-4 shrink-0", COR_ESTADO[item.estado])} />
                        <span className="flex min-w-0 flex-col">
                          <span
                            className={cn(
                              "text-sm break-words",
                              item.estado === "falta" ? "text-muted-foreground" : "text-foreground",
                              atual && "font-medium",
                            )}
                          >
                            {item.rotulo}
                          </span>
                          <span className="flex flex-wrap items-center gap-x-2 text-xs">
                            <span className={cn("font-medium", COR_ESTADO[item.estado])}>{PALAVRA[item.estado]}</span>
                            {item.opcional ? (
                              <span className="rounded-full border border-border px-1.5 text-muted-foreground">
                                opcional
                              </span>
                            ) : null}
                          </span>
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ol>
            </div>
          )
        })}
      </div>
    </nav>
  )
}
