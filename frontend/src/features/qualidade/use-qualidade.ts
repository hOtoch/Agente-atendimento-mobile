"use client"

import { useCallback, useMemo, useState } from "react"

import { toast } from "@/components/ui/toast"
import { api, mensagemDeErro } from "@/lib/api"
import type { components } from "@/lib/api/schema"

import type { Metrica } from "./formatar"
import { useCarga } from "./use-carga"

type Schemas = components["schemas"]
export type LojaEquipe = Schemas["LojaEquipeSchema"]
export type ResumoQualidade = Schemas["ResumoQualidadeSchema"]
export type PontoDia = Schemas["PontoDiaSchema"]
export type PaginaViolacoes = Schemas["PaginaViolacoesSchema"]
export type ItemViolacao = Schemas["ItemViolacaoSchema"]
export type DetalheViolacao = Schemas["DetalheViolacaoSchema"]
export type MarcaNaoEErro = Schemas["MarcaNaoEErroSchema"]

export type Filtros = {
  de: string
  ate: string
  /** `null` = todas as lojas. */
  lojaId: string | null
}

type Retorno<T> = { data?: T; error?: unknown }

function dadosOuNulo<T>(origem: string, { data, error }: Retorno<T>): T | null {
  if (data === undefined) {
    console.error(`qualidade (${origem}):`, mensagemDeErro(error))
    return null
  }
  return data
}

const baseQuery = (f: Filtros) => ({ de: f.de, ate: f.ate, ...(f.lojaId ? { loja_id: f.lojaId } : {}) })

/** Lojas da equipe (filtro). Falhando, a tela segue só com "Todas as lojas". */
export function useLojas() {
  return useCarga<LojaEquipe[]>(async () => dadosOuNulo("lojas", await api.GET("/equipe/lojas")), "lojas")
}

export function useResumo(f: Filtros) {
  return useCarga<ResumoQualidade>(
    async () => dadosOuNulo("resumo", await api.GET("/equipe/qualidade/resumo", { params: { query: baseQuery(f) } })),
    `resumo|${f.de}|${f.ate}|${f.lojaId}`,
  )
}

export function useSerie(f: Filtros) {
  return useCarga<PontoDia[]>(
    async () => dadosOuNulo("série", await api.GET("/equipe/qualidade/serie", { params: { query: baseQuery(f) } })),
    `serie|${f.de}|${f.ate}|${f.lojaId}`,
  )
}

export function useViolacoes(f: Filtros, metrica: Metrica | null, pagina: number) {
  return useCarga<PaginaViolacoes>(
    async () =>
      dadosOuNulo(
        "violações",
        await api.GET("/equipe/qualidade/violacoes", {
          params: { query: { ...baseQuery(f), ...(metrica ? { metrica } : {}), pagina } },
        }),
      ),
    `violacoes|${f.de}|${f.ate}|${f.lojaId}|${metrica}|${pagina}`,
  )
}

export function useDetalhe(id: string | null) {
  return useCarga<DetalheViolacao>(
    async () =>
      id === null
        ? null
        : dadosOuNulo(
            "detalhe",
            await api.GET("/equipe/qualidade/violacoes/{violacao_id}", { params: { path: { violacao_id: id } } }),
          ),
    `detalhe|${id}`,
    id !== null,
  )
}

/**
 * Marcação "não é erro" otimista: a tela muda na hora e a API confirma; se falhar, volta ao que o
 * servidor tinha e avisa. A sobreposição vale só para a página carregada (`dados`): quando a lista
 * recarrega já vem com a marca do servidor. `aoConfirmar` recarrega os números.
 */
export function useNaoEErro(dados: PaginaViolacoes | null, aoConfirmar: () => void) {
  const [sobreposto, setSobreposto] = useState<{ base: PaginaViolacoes | null; marcas: Record<string, MarcaNaoEErro | null> }>({
    base: null,
    marcas: {},
  })
  const [pendente, setPendente] = useState<string | null>(null)

  const marcas = sobreposto.base === dados ? sobreposto.marcas : null
  const itens = useMemo(
    () => (dados?.itens ?? []).map((i) => (marcas && i.id in marcas ? { ...i, nao_e_erro: marcas[i.id] } : i)),
    [dados, marcas],
  )

  // Preso à página em que a mudança começou: se a lista recarregar no meio, a resposta atrasada
  // (sucesso ou desfazer) cai numa base velha e é ignorada, e a lista nova já traz o que o servidor tem.
  const definir = useCallback(
    (id: string, marca: MarcaNaoEErro | null | "original") => {
      setSobreposto((atual) => {
        const anteriores = atual.base === dados ? atual.marcas : {}
        if (marca === "original") {
          const resto = { ...anteriores }
          delete resto[id]
          return { base: dados, marcas: resto }
        }
        return { base: dados, marcas: { ...anteriores, [id]: marca } }
      })
    },
    [dados],
  )

  const alternar = useCallback(
    async (id: string, marcar: boolean) => {
      setPendente(id)
      definir(id, marcar ? { por_email: null, em: new Date().toISOString() } : null)
      try {
        const caminho = "/equipe/qualidade/violacoes/{violacao_id}/nao-e-erro" as const
        const params = { params: { path: { violacao_id: id } } }
        const { error } = marcar ? await api.PUT(caminho, params) : await api.DELETE(caminho, params)
        if (error !== undefined) throw new Error(mensagemDeErro(error))
        aoConfirmar()
      } catch (e) {
        definir(id, "original")
        console.error("qualidade (não é erro):", e)
        toast.erro(marcar ? "Não foi possível marcar como 'não é erro'" : "Não foi possível desfazer a marcação", {
          descricao: "Nada foi alterado. Tente de novo.",
        })
      } finally {
        setPendente(null)
      }
    },
    [definir, aoConfirmar],
  )

  return { itens, alternar, pendente }
}
