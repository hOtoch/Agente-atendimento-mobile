"use client"

import { FlaskConical } from "lucide-react"
import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { Progresso } from "@/components/ui/progresso"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/components/ui/toast"

import { BotaoExportar } from "./exportar"
import {
  formatarDataHora,
  formatarTaxa,
  formatarUsd,
  MOTIVO_RECUSA,
  ROTULO_RODADA,
  TRACO,
  terminouComResultado,
} from "./formatar"
import { pedirRodada, useConcordancias, useRodadas, type RodadaResumo } from "./use-eval"

const VARIANTE_RODADA = { na_fila: "secondary", rodando: "warning", concluida: "success", parcial: "warning", falhou: "danger" } as const

function LinhaRodada({
  rodada,
  concordancia,
  aoAbrir,
}: {
  rodada: RodadaResumo
  concordancia: string | null
  aoAbrir: (id: string) => void
}) {
  const quando = formatarDataHora(rodada.criada_em)
  const terminou = terminouComResultado(rodada.situacao)
  return (
    <li aria-label={`Rodada de ${quando}`} className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-heading text-sm font-semibold">{quando}</h3>
          <Badge variant={VARIANTE_RODADA[rodada.situacao]}>{ROTULO_RODADA[rodada.situacao]}</Badge>
        </div>
        <Button variant="outline" size="sm" aria-label={`Abrir a rodada de ${quando}`} onClick={() => aoAbrir(rodada.id)}>
          Abrir
        </Button>
      </div>
      <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <div className="flex gap-1">
          <dt className="sr-only">Disparada por</dt>
          <dd>{rodada.disparada_por_nome ?? TRACO}</dd>
        </div>
        <div className="flex gap-1">
          <dt className="sr-only">Modelo</dt>
          <dd>{rodada.modelos.agente ?? TRACO}</dd>
        </div>
        {terminou ? (
          <div className="flex gap-1">
            <dt className="sr-only">Resultado</dt>
            <dd>{`${rodada.aprovados} de ${rodada.total_itens ?? rodada.itens_concluidos} aprovados`}</dd>
          </div>
        ) : null}
        <div className="flex gap-1">
          <dt className="sr-only">Custo</dt>
          <dd>{formatarUsd(rodada.custo_usd)}</dd>
        </div>
        {concordancia !== null ? (
          <div className="flex gap-1">
            <dt className="sr-only">Concordância</dt>
            <dd>{`${concordancia} de concordância`}</dd>
          </div>
        ) : null}
      </dl>
      {rodada.situacao === "rodando" && rodada.total_itens !== null ? (
        <Progresso atual={rodada.itens_concluidos} total={rodada.total_itens} rotulo="Andamento da rodada" />
      ) : null}
      {rodada.motivo && (rodada.situacao === "falhou" || rodada.situacao === "parcial") ? (
        <p className="text-sm text-danger">{rodada.motivo}</p>
      ) : null}
    </li>
  )
}

/** Lista das rodadas do eval, o botão "Rodar eval" e o andamento da que está rodando. */
export function Rodadas({ aoAbrir, intervaloMs = 4000 }: { aoAbrir: (id: string) => void; intervaloMs?: number }) {
  const { status, dados, recarregar } = useRodadas(intervaloMs)
  const concordancias = useConcordancias(dados?.rodadas ?? [])
  const [pedindo, setPedindo] = useState(false)

  async function rodar() {
    setPedindo(true)
    const resultado = await pedirRodada()
    setPedindo(false)
    if (!resultado.ok) {
      toast.erro(
        resultado.motivo && resultado.motivo in MOTIVO_RECUSA ? MOTIVO_RECUSA[resultado.motivo] : "Não foi possível rodar o eval",
        { descricao: resultado.mensagem ?? "Nada foi criado." },
      )
    }
    recarregar()
  }

  if (status === "carregando") {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando rodadas">
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
    )
  }
  if (status === "erro" || dados === null) {
    return (
      <EmptyState
        icon={FlaskConical}
        title="Não foi possível carregar as rodadas"
        description="Verifique a conexão e tente de novo."
        action={<Button onClick={recarregar}>Tentar de novo</Button>}
      />
    )
  }

  const bloqueada = !dados.pode_rodar || pedindo
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Button disabled={bloqueada} onClick={() => void rodar()}>
          Rodar eval
        </Button>
        <BotaoExportar />
        {!dados.pode_rodar && dados.motivo ? (
          <p className="text-sm text-muted-foreground">{MOTIVO_RECUSA[dados.motivo]}</p>
        ) : null}
      </div>
      {dados.rodadas.length === 0 ? (
        <EmptyState
          icon={FlaskConical}
          title="Nenhuma rodada ainda"
          description="Rode o eval para ver as respostas da IA."
        />
      ) : (
        <ul className="flex flex-col gap-3">
          {dados.rodadas.map((r) => (
            <LinhaRodada
              key={r.id}
              rodada={r}
              aoAbrir={aoAbrir}
              concordancia={r.id in concordancias && concordancias[r.id].taxa !== null ? formatarTaxa(concordancias[r.id].taxa) : null}
            />
          ))}
        </ul>
      )}
    </div>
  )
}

