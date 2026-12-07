import type { VariacaoTile } from "@/components/ui/stat-tile"
import type { components } from "@/lib/api/schema"

import { formatarDecimal } from "../desempenho/formatar"

export type Metrica = components["schemas"]["Metrica"]

export const TRACO = "—"

export const METRICAS: readonly Metrica[] = ["regras", "ferramenta", "fala_fiel", "eficiencia"]

export const ROTULO_METRICA: Record<Metrica, string> = {
  regras: "Regras respeitadas",
  ferramenta: "Ferramenta certa",
  fala_fiel: "Fala fiel",
  eficiencia: "Eficiência",
}

/** Pergunta que cada métrica responde (tooltip dos cartões). */
export const DICA_METRICA: Record<Metrica, string> = {
  regras: "A IA respeitou as travas do negócio (valor antes da hora, desconto, uma pergunta por mensagem)?",
  ferramenta: "As ferramentas funcionaram como deviam (sem erro nem repetição em loop)?",
  fala_fiel: "O que a IA disse bate com o que o código fez (valores e ações)?",
  eficiencia: "A IA foi direta e barata (preço no tempo certo, poucas ferramentas, custo razoável)?",
}

/** O percentual da API já vem de 0 a 100 (1 casa). */
export function formatarPercentualQualidade(valor: number | null): string {
  return valor === null ? TRACO : `${formatarDecimal(valor, 1)}%`
}

/** "+2,1 pp", "-0,5 pp", "0 pp". */
export function formatarPontos(pontos: number): string {
  const numero = formatarDecimal(Math.abs(pontos), 1)
  if (pontos > 0) return `+${numero} pp`
  if (pontos < 0) return `-${numero} pp`
  return "0 pp"
}

/** Variação em pontos percentuais para o `StatTile`; nas 4 métricas subir é sempre bom. */
export function variacaoEmPontos(pontos: number | null): VariacaoTile | null {
  if (pontos === null) return null
  const texto = formatarPontos(pontos)
  if (pontos === 0) {
    return { texto, tom: "neutro", direcao: "estavel", descricao: "sem mudança em relação ao período anterior" }
  }
  const magnitude = `${formatarDecimal(Math.abs(pontos), 1)} pontos percentuais`
  return pontos > 0
    ? { texto, tom: "bom", direcao: "alta", descricao: `aumento de ${magnitude} em relação ao período anterior` }
    : { texto, tom: "ruim", direcao: "baixa", descricao: `queda de ${magnitude} em relação ao período anterior` }
}

/** "AAAA-MM-DD" → "DD/MM/AAAA". */
export function formatarDia(dia: string): string {
  const [ano, mes, d] = dia.split("-")
  return `${d}/${mes}/${ano}`
}
