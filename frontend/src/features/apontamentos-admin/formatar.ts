import type { components } from "@/lib/api/schema"

export type Situacao = components["schemas"]["SituacaoApontamento"]

export const LIMITE_REGRAS = 30
export const TAMANHO_MAX_REGRA = 300
export const TAMANHO_MAX_NOTA = 1000

export const ROTULO_SITUACAO: Record<Situacao, string> = {
  pendente: "Pendente",
  virou_regra: "Virou regra",
  nao_e_erro: "Não é erro",
  resolvido: "Resolvido",
}

export const SITUACOES: Situacao[] = ["pendente", "virou_regra", "nao_e_erro", "resolvido"]

export const AVISO_LIMITE = `A loja já tem ${LIMITE_REGRAS} regras. Apague uma antes.`

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeZone: "America/Sao_Paulo" })

export function formatarData(iso: string): string {
  return FORMATO_DATA.format(new Date(iso))
}
