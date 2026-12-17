import { ArrowDown, ArrowUp, Minus } from "lucide-react"
import { useId, type ReactNode } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Card } from "@/components/ui/card"
import type { VariacaoTile } from "@/components/ui/stat-tile"
import { cn } from "@/lib/utils"

export type DestaqueFaixa = {
  /** Número principal já formatado. */
  valor: string
  /** O que o número conta (ex.: "conversas atendidas fora do horário"). */
  rotulo: string
  /** Variação contra o período anterior; `null` diz que não há comparação, `undefined` oculta a linha. */
  variacao?: VariacaoTile | null
}

const TOM = {
  bom: "text-success",
  ruim: "text-danger",
  neutro: "text-muted-foreground",
} as const

const SETA = { alta: ArrowUp, baixa: ArrowDown, estavel: Minus } as const

/**
 * Cartão de destaque de uma tela: título (h2), subtítulo, número principal com rótulo e variação, espaço
 * para tiles (`children`) e uma ação opcional (ex.: um link). `ajuda` é o "?" ao lado do título.
 * Sem `destaque`, serve de convite (título, texto em `children` e a `acao`).
 */
export function FaixaDestaque({
  titulo,
  descricao,
  ajuda,
  destaque,
  acao,
  children,
  className,
}: {
  titulo: string
  descricao?: string
  ajuda?: ReactNode
  destaque?: DestaqueFaixa
  acao?: ReactNode
  children?: ReactNode
  className?: string
}) {
  const id = useId()
  const { aberta, textoId, alternar } = useAjuda()
  const variacao = destaque?.variacao
  const Seta = variacao ? SETA[variacao.direcao] : null
  return (
    <section
      aria-labelledby={id}
      data-slot="faixa-destaque"
      className={cn("min-w-0", className)}
    >
      <Card className="gap-4 ring-primary/30">
        <div className="flex min-w-0 flex-wrap items-start justify-between gap-x-4 gap-y-3 px-(--card-spacing)">
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex items-center gap-2">
              <h2 id={id} className="font-heading text-base font-semibold">
                {titulo}
              </h2>
              {ajuda ? <AjudaBotao rotulo={titulo} aberta={aberta} textoId={textoId} aoAlternar={alternar} /> : null}
            </div>
            {ajuda ? <AjudaTexto id={textoId} aberta={aberta}>{ajuda}</AjudaTexto> : null}
            {descricao ? <p className="text-sm text-muted-foreground">{descricao}</p> : null}
          </div>
          {acao ? <div data-slot="faixa-destaque-acao" className="shrink-0">{acao}</div> : null}
        </div>
        {destaque ? (
          <div data-slot="faixa-destaque-numero" className="flex min-w-0 flex-col gap-1 px-(--card-spacing)">
            <p className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-heading text-4xl font-semibold tabular-nums text-foreground">{destaque.valor}</span>
              <span className="text-sm text-muted-foreground">{destaque.rotulo}</span>
            </p>
            {variacao ? (
              <p data-tom={variacao.tom} className={cn("flex flex-wrap items-center gap-x-1 text-xs font-medium", TOM[variacao.tom])}>
                {Seta ? <Seta aria-hidden="true" className="size-3.5 shrink-0" /> : null}
                <span>{variacao.texto}</span>
                <span aria-hidden="true" className="font-normal text-muted-foreground">
                  vs. anterior
                </span>
                <span className="sr-only">{variacao.descricao}</span>
              </p>
            ) : variacao === null ? (
              <p className="text-xs text-muted-foreground">Sem comparação</p>
            ) : null}
          </div>
        ) : null}
        {children ? <div className="min-w-0 px-(--card-spacing)">{children}</div> : null}
      </Card>
    </section>
  )
}
