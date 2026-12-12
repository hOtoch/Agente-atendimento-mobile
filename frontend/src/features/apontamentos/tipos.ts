import type { components } from "@/lib/api/schema"

import type { TomSelo } from "@/components/ui/selo"

export type Apontamento = components["schemas"]["ApontamentoSchema"]
export type PaginaApontamentos = components["schemas"]["PaginaApontamentosSchema"]
export type SituacaoApontamento = components["schemas"]["SituacaoApontamento"]
export type RegraEquipe = components["schemas"]["RegraEquipeSchema"]

/** Limites do domínio (o servidor confere de novo): resposta certa e motivo. */
export const LIMITE_CORRECAO = 2000
export const LIMITE_MOTIVO = 1000

export const SITUACOES: SituacaoApontamento[] = ["pendente", "virou_regra", "nao_e_erro", "resolvido"]

export const ROTULO_SITUACAO: Record<SituacaoApontamento, string> = {
  pendente: "Apontado · em análise",
  virou_regra: "Virou regra",
  nao_e_erro: "Não é erro",
  resolvido: "Já resolvido",
}

/** Rótulo curto da situação para o filtro da lista. */
export const ROTULO_FILTRO: Record<SituacaoApontamento, string> = {
  pendente: "Em análise",
  virou_regra: "Virou regra",
  nao_e_erro: "Não é erro",
  resolvido: "Já resolvido",
}

export const TOM_SITUACAO: Record<SituacaoApontamento, TomSelo> = {
  pendente: "aviso",
  virou_regra: "sucesso",
  nao_e_erro: "neutro",
  resolvido: "neutro",
}

/** Enquanto está pendente a loja edita ou retira; depois que a equipe decide, trava. */
export const estaPendente = (a: Apontamento): boolean => a.situacao === "pendente"

/** Resultado de uma ação da loja: `campos` traz o erro de cada campo (o `caminho` do 422). */
export type ResultadoAcao =
  | { ok: true }
  | { ok: false; campos: { correcao?: string; motivo?: string }; mensagem: string; travado: boolean }
