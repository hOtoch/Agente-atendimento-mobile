"use client"

import { useEffect, useState } from "react"

import { api, mensagemDeErro } from "@/lib/api"
import type { components } from "@/lib/api/schema"

import { useCarga } from "../qualidade/use-carga"
import { emAndamento, terminouComResultado } from "./formatar"

type Schemas = components["schemas"]
export type ListaRodadas = Schemas["ListaRodadasSchema"]
export type RodadaResumo = Schemas["RodadaResumoSchema"]
export type DetalheRodada = Schemas["DetalheRodadaSchema"]
export type LinhaCaso = Schemas["LinhaCasoSchema"]
export type Concordancia = Schemas["ConcordanciaSchema"]
export type DetalheItem = Schemas["DetalheItemSchema"]
export type MarcacaoGravada = Schemas["MarcacaoSchema"]
export type MarcacaoEntrada = Schemas["MarcacaoIn"]
export type ResultadoMarcacao = Schemas["ResultadoMarcacaoSchema"]
export type DecisaoEntrada = Schemas["DecisaoCasoIn"]

type Retorno<T> = { data?: T; error?: unknown }

function dadosOuNulo<T>(origem: string, { data, error }: Retorno<T>): T | null {
  if (data === undefined) {
    console.error(`eval (${origem}):`, mensagemDeErro(error))
    return null
  }
  return data
}

/** Motivo e mensagem do `{detail: {motivo, mensagem}}` que a API do eval devolve em 404, 409 e 422. */
export function detalheDoErro(erro: unknown): { motivo: string | null; mensagem: string | null } {
  const detalhe = typeof erro === "object" && erro !== null && "detail" in erro ? (erro as { detail: unknown }).detail : null
  if (typeof detalhe !== "object" || detalhe === null) return { motivo: null, mensagem: null }
  const { motivo, mensagem } = detalhe as { motivo?: unknown; mensagem?: unknown }
  return {
    motivo: typeof motivo === "string" ? motivo : null,
    mensagem: typeof mensagem === "string" ? mensagem : null,
  }
}

/** Chama `recarregar` a cada `intervaloMs` enquanto `ativo` (rodada na fila ou rodando). */
function useAtualizacao(ativo: boolean, intervaloMs: number, recarregar: () => void) {
  useEffect(() => {
    if (!ativo) return
    const id = setInterval(recarregar, intervaloMs)
    return () => clearInterval(id)
  }, [ativo, intervaloMs, recarregar])
}

export function useRodadas(intervaloMs: number) {
  const carga = useCarga<ListaRodadas>(
    async () => dadosOuNulo("rodadas", await api.GET("/admin/eval/rodadas")),
    "rodadas",
  )
  useAtualizacao(carga.dados?.rodadas.some((r) => emAndamento(r.situacao)) ?? false, intervaloMs, carga.recarregar)
  return carga
}

export function useRodada(rodadaId: string, intervaloMs: number) {
  const carga = useCarga<DetalheRodada>(
    async () =>
      dadosOuNulo(
        "rodada",
        await api.GET("/admin/eval/rodadas/{rodada_id}", { params: { path: { rodada_id: rodadaId } } }),
      ),
    `rodada|${rodadaId}`,
  )
  useAtualizacao(carga.dados ? emAndamento(carga.dados.rodada.situacao) : false, intervaloMs, carga.recarregar)
  return carga
}

export function useItem(rodadaId: string, itemId: string) {
  return useCarga<DetalheItem>(
    async () =>
      dadosOuNulo(
        "item",
        await api.GET("/admin/eval/rodadas/{rodada_id}/itens/{item_id}", {
          params: { path: { rodada_id: rodadaId, item_id: itemId } },
        }),
      ),
    `item|${rodadaId}|${itemId}`,
  )
}

const RODADAS_COM_CONCORDANCIA = 10

/**
 * Concordância das rodadas mais recentes que terminaram, `{id: concordância}`. A lista da API não a traz,
 * então busca o detalhe de cada uma (só as 10 mais novas, e só as que têm resultado).
 */
export function useConcordancias(rodadas: readonly RodadaResumo[]): Record<string, Concordancia> {
  const [mapa, setMapa] = useState<Record<string, Concordancia>>({})
  const chave = rodadas
    .filter((r) => terminouComResultado(r.situacao))
    .slice(0, RODADAS_COM_CONCORDANCIA)
    .map((r) => r.id)
    .join("|")

  useEffect(() => {
    let vigente = true
    for (const id of chave === "" ? [] : chave.split("|")) {
      api
        .GET("/admin/eval/rodadas/{rodada_id}", { params: { path: { rodada_id: id } } })
        .then(({ data }) => {
          if (vigente && data) setMapa((m) => ({ ...m, [id]: data.concordancia }))
        })
        .catch(() => undefined)
    }
    return () => {
      vigente = false
    }
  }, [chave])

  return mapa
}

export type ResultadoPedido = { ok: true } | { ok: false; motivo: string | null; mensagem: string | null }

export async function pedirRodada(): Promise<ResultadoPedido> {
  try {
    const { data, error } = await api.POST("/admin/eval/rodadas")
    if (data !== undefined) return { ok: true }
    return { ok: false, ...detalheDoErro(error) }
  } catch {
    return { ok: false, motivo: null, mensagem: null }
  }
}

export type ResultadoGravacao<T> = { ok: true; dados: T } | { ok: false; motivo: string | null; mensagem: string | null }

export async function gravarMarcacoes(
  rodadaId: string,
  itemId: string,
  marcacoes: MarcacaoEntrada[],
): Promise<ResultadoGravacao<ResultadoMarcacao>> {
  try {
    const { data, error } = await api.PUT("/admin/eval/rodadas/{rodada_id}/itens/{item_id}/marcacoes", {
      params: { path: { rodada_id: rodadaId, item_id: itemId } },
      body: { marcacoes },
    })
    if (data !== undefined) return { ok: true, dados: data }
    return { ok: false, ...detalheDoErro(error) }
  } catch {
    return { ok: false, motivo: null, mensagem: null }
  }
}

export async function gravarDecisao(casoId: string, corpo: DecisaoEntrada): Promise<ResultadoGravacao<null>> {
  try {
    const { data, error } = await api.PUT("/admin/eval/casos/{caso_id}/decisao", {
      params: { path: { caso_id: casoId } },
      body: corpo,
    })
    if (data !== undefined) return { ok: true, dados: null }
    return { ok: false, ...detalheDoErro(error) }
  } catch {
    return { ok: false, motivo: null, mensagem: null }
  }
}

/** Baixa o JSON da curadoria (o nome do arquivo vem do servidor). `false` se falhar. */
export async function baixarCuradoria(): Promise<boolean> {
  try {
    const resultado = (await api.GET("/admin/eval/curadoria/exportar", { parseAs: "blob" })) as unknown as {
      data?: Blob
      response?: Response
    }
    if (resultado.data === undefined) return false
    const cabecalho = resultado.response?.headers.get("content-disposition") ?? ""
    const nome = /filename="?([^";]+)"?/.exec(cabecalho)?.[1] ?? "curadoria.json"
    const url = URL.createObjectURL(resultado.data)
    const link = document.createElement("a")
    link.href = url
    link.download = nome
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    return true
  } catch {
    return false
  }
}

