"use client"

import { api, mensagemDeErro } from "@/lib/api"
import type { components } from "@/lib/api/schema"

import { useCarga } from "../qualidade/use-carga"
import { AVISO_LIMITE, type Situacao } from "./formatar"
import { avisarMudancaDePendentes } from "./use-pendentes"

type Schemas = components["schemas"]
export type LojaAdmin = Schemas["LojaAdminSchema"]
export type ItemFila = Schemas["ApontamentoDaFilaSchema"]
export type PaginaFila = Schemas["PaginaFilaSchema"]
export type RegraEquipe = Schemas["RegraEquipeSchema"]

export type Filtros = {
  /** `null` = todas as lojas. */
  lojaId: string | null
  /** `null` = todas as situações. */
  situacao: Situacao | null
}

type Retorno<T> = { data?: T; error?: unknown }

function dadosOuNulo<T>(origem: string, { data, error }: Retorno<T>): T | null {
  if (data === undefined) {
    console.error(`apontamentos (${origem}):`, mensagemDeErro(error))
    return null
  }
  return data
}

/** Lojas da plataforma (filtro). Falhando, a tela segue só com "Todas as lojas". */
export function useLojas() {
  return useCarga<LojaAdmin[]>(async () => dadosOuNulo("lojas", await api.GET("/admin/lojas")), "lojas")
}

export function useFila(f: Filtros, pagina: number) {
  return useCarga<PaginaFila>(
    async () =>
      dadosOuNulo(
        "fila",
        await api.GET("/admin/apontamentos", {
          params: {
            query: {
              ...(f.lojaId ? { loja_id: f.lojaId } : {}),
              ...(f.situacao ? { situacao: f.situacao } : {}),
              pagina,
            },
          },
        }),
      ),
    `fila|${f.lojaId}|${f.situacao}|${pagina}`,
  )
}

/** Regras da equipe de uma loja (`null` = sem loja: não busca). */
export function useRegras(lojaId: string | null) {
  return useCarga<RegraEquipe[]>(
    async () =>
      lojaId === null
        ? null
        : dadosOuNulo("regras", await api.GET("/admin/lojas/{id}/regras-equipe", { params: { path: { id: lojaId } } })),
    `regras|${lojaId}`,
    lojaId !== null,
  )
}

/** Resultado de uma gravação: `erro` é o texto para a tela (nunca estoura exceção). */
export type Gravacao = { ok: true } | { ok: false; erro: string }

function codigoDe(erro: unknown): string | null {
  if (typeof erro === "object" && erro !== null && "codigo" in erro) {
    const { codigo } = erro as { codigo: unknown }
    return typeof codigo === "string" ? codigo : null
  }
  return null
}

/** Texto do erro da API: o limite e o apontamento já decidido têm texto fixo; o resto vem do servidor. */
export function textoDoErro(erro: unknown): string {
  const codigo = codigoDe(erro)
  if (codigo === "limite_regras") return AVISO_LIMITE
  if (codigo === "apontamento_travado") return "Este apontamento já foi decidido."
  return mensagemDeErro(erro)
}

const FALHA_DE_REDE = "Não foi possível falar com o servidor. Tente de novo."

async function gravar(chamada: () => Promise<{ error?: unknown }>): Promise<Gravacao> {
  try {
    const { error } = await chamada()
    return error === undefined ? { ok: true } : { ok: false, erro: textoDoErro(error) }
  } catch {
    return { ok: false, erro: FALHA_DE_REDE }
  }
}

export type Decisao = { situacao: Exclude<Situacao, "pendente">; nota: string; regra: string }

/** Grava a decisão. Só `virou_regra` leva a regra; nota e regra vazias nem vão no corpo. */
export async function decidir(apontamentoId: string, d: Decisao): Promise<Gravacao & { travado?: boolean }> {
  const nota = d.nota.trim()
  const regra = d.situacao === "virou_regra" ? d.regra.trim() : ""
  let travado = false
  const r = await gravar(async () => {
    const resposta = await api.POST("/admin/apontamentos/{apontamento_id}/decisao", {
      params: { path: { apontamento_id: apontamentoId } },
      body: { situacao: d.situacao, ...(nota ? { nota } : {}), ...(regra ? { regra } : {}) },
    })
    travado = codigoDe(resposta.error) === "apontamento_travado"
    return resposta
  })
  if (r.ok) avisarMudancaDePendentes()
  return { ...r, travado }
}

export function criarRegra(lojaId: string, texto: string): Promise<Gravacao> {
  return gravar(() =>
    api.POST("/admin/lojas/{id}/regras-equipe", { params: { path: { id: lojaId } }, body: { texto } }),
  )
}

export function editarRegra(lojaId: string, regraId: string, texto: string): Promise<Gravacao> {
  return gravar(() =>
    api.PUT("/admin/lojas/{id}/regras-equipe/{regra_id}", {
      params: { path: { id: lojaId, regra_id: regraId } },
      body: { texto },
    }),
  )
}

export function apagarRegra(lojaId: string, regraId: string): Promise<Gravacao> {
  return gravar(() =>
    api.DELETE("/admin/lojas/{id}/regras-equipe/{regra_id}", { params: { path: { id: lojaId, regra_id: regraId } } }),
  )
}
