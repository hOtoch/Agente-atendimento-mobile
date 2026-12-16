"use client"

import { Loader2, RefreshCw } from "lucide-react"
import Link from "next/link"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export type AbaEstoqueErp = "pendentes" | "regras" | "importados"

const ABAS: { aba: AbaEstoqueErp; rotulo: string; href: string }[] = [
  { aba: "pendentes", rotulo: "Pendentes", href: "/estoque-erp" },
  { aba: "regras", rotulo: "Regras", href: "/estoque-erp/regras" },
  { aba: "importados", rotulo: "Importados", href: "/estoque-erp/importados" },
]

const FORMATO_HORA = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Sao_Paulo",
})

export type CabecalhoEstoqueErpProps = {
  abaAtiva: AbaEstoqueErp
  pendentes: number
  /** ISO da última sincronização, ou `null` se nunca rodou. */
  ultimaSincronizacao: string | null
  sincronizando: boolean
  aoSincronizar: () => void
}

/** Título, abas (uma rota cada), "Sincronizar agora" e a hora da última sincronização. */
export function CabecalhoEstoqueErp({
  abaAtiva,
  pendentes,
  ultimaSincronizacao,
  sincronizando,
  aoSincronizar,
}: CabecalhoEstoqueErpProps) {
  return (
    <header className="mb-6 flex flex-col gap-4 border-b border-border pb-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-xl font-semibold">Estoque do ERP</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {ultimaSincronizacao ? FORMATO_HORA.format(new Date(ultimaSincronizacao)) : "Ainda não sincronizou"}
          </p>
        </div>
        <Button type="button" variant="outline" disabled={sincronizando} aria-busy={sincronizando} onClick={aoSincronizar}>
          {sincronizando ? <Loader2 aria-hidden className="animate-spin" /> : <RefreshCw aria-hidden />}
          {sincronizando ? "Sincronizando..." : "Sincronizar agora"}
        </Button>
      </div>
      <nav aria-label="Seções do estoque do ERP" className="flex flex-wrap gap-1">
        {ABAS.map(({ aba, rotulo, href }) => {
          const ativa = aba === abaAtiva
          return (
            <Link
              key={aba}
              href={href}
              aria-current={ativa ? "page" : undefined}
              className={cn(
                "inline-flex min-h-9 items-center gap-2 rounded-lg px-3 text-sm font-medium transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50",
                ativa ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {rotulo}
              {" "}
              {aba === "pendentes" && pendentes > 0 ? (
                <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground">{pendentes}</span>
              ) : null}
            </Link>
          )
        })}
      </nav>
    </header>
  )
}
