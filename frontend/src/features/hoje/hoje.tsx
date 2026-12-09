"use client"

import { Inbox, LayoutDashboard, WifiOff } from "lucide-react"
import Link from "next/link"
import { useMemo, useSyncExternalStore } from "react"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { LinhaEixo } from "@/components/ui/marca"
import { PageHeader } from "@/components/ui/page-header"
import { Skeleton } from "@/components/ui/skeleton"
import { StatTile } from "@/components/ui/stat-tile"
import { formatarValor, tempoNaEtapa } from "@/features/kanban/regras"
import { urgencia, type Urgencia } from "@/features/kanban/visual"
import { useKanban } from "@/features/kanban/use-kanban"
import type { CardLead } from "@/lib/api"
import { contatoDoLead } from "@/lib/lead"
import { usePodeAgir } from "@/lib/sessao"
import { cn } from "@/lib/utils"

import { funil, numerosDoDia, precisaDeVoce, quemAtende } from "./regras"

/** Relógio em passos de `intervaloMs`; no servidor vale 0 (nada de data durante o prerender). */
function useAgora(intervaloMs = 30_000) {
  const passo = useSyncExternalStore(
    (aviso) => {
      const t = setInterval(aviso, intervaloMs)
      return () => clearInterval(t)
    },
    () => Math.floor(Date.now() / intervaloMs),
    () => 0,
  )
  return useMemo(() => (passo === 0 ? null : new Date(passo * intervaloMs)), [passo, intervaloMs])
}

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "America/Sao_Paulo",
  weekday: "long",
  day: "numeric",
  month: "long",
})

const PONTO: Record<Urgencia, string> = {
  alta: "bg-warning",
  ok: "bg-success",
  normal: "bg-muted-foreground",
}

function Carregando() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Carregando o Hoje">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <Skeleton className="h-40" />
    </div>
  )
}

function Secao({ titulo, children, className }: { titulo: string; children: React.ReactNode; className?: string }) {
  return (
    <Card size="sm" role="region" aria-label={titulo} className={cn("min-w-0 px-4", className)}>
      <h2 className="font-heading text-base font-semibold">{titulo}</h2>
      {children}
    </Card>
  )
}

function LinhaDeEspera({ lead, agora, podeAgir }: { lead: CardLead; agora: Date; podeAgir: boolean }) {
  const { titulo } = contatoDoLead(lead)
  const valor = formatarValor(lead.valor_estimado)
  const nivel = urgencia(lead, agora)
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border pt-3 first:border-t-0 first:pt-0">
      <span className="flex min-w-0 flex-1 basis-40 flex-col">
        <span className="truncate text-sm font-medium text-foreground">{titulo}</span>
        <span className={cn("truncate text-xs", lead.aparelho_desejado ? "text-foreground" : "text-muted-foreground")}>
          {lead.aparelho_desejado ?? "Aparelho não definido"}
        </span>
      </span>
      <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <span aria-hidden="true" data-urgencia={nivel} className={cn("size-2 shrink-0 rounded-full", PONTO[nivel])} />
        {nivel === "alta" ? <span className="sr-only">Urgente</span> : null}
        <span>{tempoNaEtapa(lead.etapa_desde, agora)}</span>
      </span>
      {valor ? <span className="font-mono text-xs text-foreground">{valor}</span> : null}
      {podeAgir ? (
        <Link
          href={`/conversas?lead=${lead.id}`}
          aria-label={`Assumir ${titulo}`}
          className="rounded-md text-sm font-medium text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Assumir
        </Link>
      ) : null}
    </li>
  )
}

export function Hoje({ lojaId }: { lojaId: string }) {
  const { colunas, status, tempoRealOk, recarregar } = useKanban(lojaId)
  const podeAgir = usePodeAgir()
  const agora = useAgora()

  const numeros = useMemo(() => (agora ? numerosDoDia(colunas, agora) : null), [colunas, agora])
  const espera = useMemo(() => precisaDeVoce(colunas), [colunas])
  const atende = useMemo(() => quemAtende(colunas), [colunas])
  const etapas = useMemo(() => funil(colunas), [colunas])
  const maior = Math.max(1, ...etapas.map((e) => e.total))

  const cabecalho = <PageHeader title="Hoje" description={agora ? FORMATO_DATA.format(agora) : undefined} />

  if (status === "carregando" || !agora || !numeros) {
    return (
      <>
        {cabecalho}
        <Carregando />
      </>
    )
  }
  if (status === "erro") {
    return (
      <>
        {cabecalho}
        <EmptyState
          icon={LayoutDashboard}
          title="Não foi possível carregar o Hoje"
          description="Verifique a conexão e tente de novo."
          action={<Button onClick={() => recarregar()}>Tentar de novo</Button>}
        />
      </>
    )
  }

  const soma = formatarValor(numeros.somaFechadasHoje)

  return (
    <>
      {cabecalho}
      <div className="flex flex-col gap-4">
        {!tempoRealOk ? (
          <p role="status" className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <WifiOff aria-hidden="true" className="size-3.5 text-warning" />
            Tempo real indisponível, reconectando…
          </p>
        ) : null}

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile rotulo="Conversas abertas" valor={String(numeros.abertas)} />
          <StatTile rotulo="Com a IA agora" valor={String(numeros.comIa)} />
          <StatTile
            rotulo="Aguardando você"
            valor={String(numeros.aguardando)}
            className={numeros.aguardando > 0 ? "ring-2 ring-primary" : undefined}
          />
          <StatTile rotulo="Vendas fechadas hoje" valor={String(numeros.fechadasHoje)}>
            {soma ? <p className="font-mono text-xs text-muted-foreground">{soma}</p> : null}
          </StatTile>
        </div>

        <Secao titulo="Precisa de você">
          {espera.length === 0 ? (
            <EmptyState icon={Inbox} title="Ninguém esperando por você agora" className="border-0 py-4" />
          ) : (
            <ul className="flex flex-col gap-3">
              {espera.map((lead) => (
                <LinhaDeEspera key={lead.id} lead={lead} agora={agora} podeAgir={podeAgir} />
              ))}
            </ul>
          )}
        </Secao>

        <div className="grid gap-4 lg:grid-cols-2">
          <Secao titulo="Quem está atendendo">
            <div className="flex items-center gap-3">
              <div className="flex flex-col">
                <span className="text-2xl font-semibold">{atende.ia}</span>
                <span className="text-xs text-muted-foreground">IA</span>
              </div>
              <LinhaEixo className="min-w-0 flex-1" />
              <div className="flex flex-col items-end">
                <span className="text-2xl font-semibold">{atende.equipe}</span>
                <span className="text-xs text-muted-foreground">Equipe</span>
              </div>
            </div>
          </Secao>

          <Secao titulo="Funil">
            <ul className="flex flex-col gap-2">
              {etapas.map((e) => (
                <li key={e.etapa} className="flex items-center gap-3 text-sm">
                  <span className="w-40 shrink-0 truncate text-foreground">{e.rotulo}</span>
                  <span className="h-2 min-w-0 flex-1 rounded-full bg-muted">
                    <span
                      aria-hidden="true"
                      className="block h-full rounded-full bg-primary"
                      style={{ width: `${(e.total / maior) * 100}%` }}
                    />
                  </span>
                  <span className="w-6 shrink-0 text-right font-mono text-xs text-foreground">{e.total}</span>
                </li>
              ))}
            </ul>
          </Secao>
        </div>
      </div>
    </>
  )
}
