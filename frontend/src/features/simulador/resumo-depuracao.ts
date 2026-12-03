import type { Depuracao } from "./api"
import { formatarCustoUsd, formatarTokens } from "@/features/inbox/rastro-formato"

type Resumo = Depuracao["resumo"]

/** US$ do total; com `custo_parcial` avisa que alguma chamada ficou sem preço. */
export function formatarCustoResumo(resumo: Pick<Resumo, "custo_usd" | "custo_parcial">): string {
  const custo = formatarCustoUsd(resumo.custo_usd)
  if (custo === null) return "—"
  return resumo.custo_parcial ? `${custo} · custo parcial` : custo
}

export function formatarTokensResumo(resumo: Pick<Resumo, "tokens_entrada" | "tokens_saida">): string {
  return `${formatarTokens(resumo.tokens_entrada) ?? 0} entrada · ${formatarTokens(resumo.tokens_saida) ?? 0} saída`
}

export function formatarRodadas(n: number): string {
  return n === 1 ? "1 rodada" : `${n} rodadas`
}
