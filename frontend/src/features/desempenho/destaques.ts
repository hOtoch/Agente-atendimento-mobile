import type { Metricas } from "@/lib/api"

export type PontoSerie = Metricas["series"][number]

/** Soma de uma série diária de inteiros: o número em destaque do gráfico. */
export function totalDaSerie(series: PontoSerie[], chave: "conversas_novas" | "mensagens_recebidas"): number {
  return series.reduce((soma, p) => soma + p[chave], 0)
}
