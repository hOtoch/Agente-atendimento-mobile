"use client"

import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"

import { buttonVariants, Button } from "@/components/ui/button"
import { InboxDaPagina } from "@/features/inbox/inbox-da-pagina"
import { KanbanBoard } from "@/features/kanban/kanban-board"
import { useEhVendedor } from "@/lib/sessao"
import { cn } from "@/lib/utils"

type Visao = "quadro" | "lista"

const VISOES: { valor: Visao; rotulo: string }[] = [
  { valor: "quadro", rotulo: "Quadro" },
  { valor: "lista", rotulo: "Lista" },
]

/** `?lead=` implica Lista (os links do Kanban e de Hoje abrem a conversa); senão vale `?visao=`, padrão Quadro. */
function visaoDoEndereco(params: URLSearchParams): Visao {
  if (params.get("lead")) return "lista"
  return params.get("visao") === "lista" ? "lista" : "quadro"
}

/** Conversas: os mesmos clientes em Quadro (funil) ou Lista (caixa de entrada), escolhidos no endereço. */
export function Conversas({ lojaId }: { lojaId: string }) {
  const params = useSearchParams()
  const router = useRouter()
  const pathname = usePathname()
  // o simulador é do gerente: o vendedor só atende
  const ehVendedor = useEhVendedor()
  const visao = visaoDoEndereco(params)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div role="group" aria-label="Visão das conversas" className="flex gap-1">
          {VISOES.map(({ valor, rotulo }) => (
            <Button
              key={valor}
              type="button"
              variant={visao === valor ? "secondary" : "outline"}
              aria-pressed={visao === valor}
              onClick={() => router.replace(`${pathname}?visao=${valor}`, { scroll: false })}
            >
              {rotulo}
            </Button>
          ))}
        </div>
        {ehVendedor ? null : (
          <Link href="/simulador" className={cn(buttonVariants({ variant: "outline" }))}>
            Testar a IA
          </Link>
        )}
      </div>
      {visao === "quadro" ? <KanbanBoard lojaId={lojaId} /> : <InboxDaPagina lojaId={lojaId} />}
    </div>
  )
}
