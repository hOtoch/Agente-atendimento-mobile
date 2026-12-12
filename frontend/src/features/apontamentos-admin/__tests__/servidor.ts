import { vi } from "vitest"

import { item, LOJAS, regra, type ItemFila, type Regra } from "../fixtures"

type Mocks = { GET: ReturnType<typeof vi.fn>; POST: ReturnType<typeof vi.fn>; PUT: ReturnType<typeof vi.fn>; DELETE: ReturnType<typeof vi.fn> }
type Opcoes = { params?: { query?: Record<string, unknown>; path?: Record<string, string> }; body?: Record<string, unknown> }

export type Estado = {
  itens: ItemFila[]
  regras: Record<string, Regra[]>
  /** Corpo de erro que o próximo POST de decisão devolve (uma vez). */
  falhaDecisao: { codigo?: string; caminho: string; mensagem: string } | null
  falhaRegra: { codigo?: string; caminho: string; mensagem: string } | null
}

const erro = (f: { codigo?: string; caminho: string; mensagem: string }) => ({
  data: undefined,
  error: { erros: [{ caminho: f.caminho, mensagem: f.mensagem }], ...(f.codigo ? { codigo: f.codigo } : {}) },
})

/** Um "servidor" em memória: a fila e as regras mudam com as chamadas, como na API de verdade. */
export function preparar(mocks: Mocks, sobre: Partial<Estado> = {}): Estado {
  const estado: Estado = { itens: [item()], regras: {}, falhaDecisao: null, falhaRegra: null, ...sobre }
  let seq = 100

  mocks.GET.mockImplementation(async (caminho: string, o: Opcoes = {}) => {
    const q = o.params?.query ?? {}
    if (caminho === "/admin/lojas") return { data: LOJAS }
    if (caminho === "/admin/apontamentos") {
      const itens = estado.itens.filter(
        (i) => (!q.loja_id || i.loja_id === q.loja_id) && (!q.situacao || i.situacao === q.situacao),
      )
      return { data: { itens, pagina: Number(q.pagina ?? 1), por_pagina: 20, total: itens.length } }
    }
    if (caminho === "/admin/apontamentos/pendentes") {
      return { data: { total: estado.itens.filter((i) => i.situacao === "pendente").length } }
    }
    if (caminho === "/admin/lojas/{id}/regras-equipe") return { data: estado.regras[o.params!.path!.id] ?? [] }
    throw new Error(`GET inesperado ${caminho}`)
  })

  mocks.POST.mockImplementation(async (caminho: string, o: Opcoes = {}) => {
    const corpo = o.body ?? {}
    if (caminho === "/admin/apontamentos/{apontamento_id}/decisao") {
      if (estado.falhaDecisao) {
        const f = estado.falhaDecisao
        estado.falhaDecisao = null
        return erro(f)
      }
      const alvo = estado.itens.find((i) => i.id === o.params!.path!.apontamento_id)!
      alvo.situacao = corpo.situacao as ItemFila["situacao"]
      alvo.nota_equipe = (corpo.nota as string | undefined) ?? null
      alvo.decidido_em = "2026-12-12T10:00:00Z"
      let nova: Regra | null = null
      if (corpo.regra) {
        nova = regra({ id: `r-${seq++}`, texto: corpo.regra as string, apontamento_id: alvo.id })
        estado.regras[alvo.loja_id] = [...(estado.regras[alvo.loja_id] ?? []), nova]
      }
      return {
        data: { apontamento_id: alvo.id, situacao: alvo.situacao, nota_equipe: alvo.nota_equipe, decidido_em: alvo.decidido_em, regra: nova },
      }
    }
    if (caminho === "/admin/lojas/{id}/regras-equipe") {
      if (estado.falhaRegra) return erro(estado.falhaRegra)
      const loja = o.params!.path!.id
      const nova = regra({ id: `r-${seq++}`, texto: corpo.texto as string })
      estado.regras[loja] = [...(estado.regras[loja] ?? []), nova]
      return { data: nova }
    }
    throw new Error(`POST inesperado ${caminho}`)
  })

  mocks.PUT.mockImplementation(async (_caminho: string, o: Opcoes = {}) => {
    if (estado.falhaRegra) return erro(estado.falhaRegra)
    const { id, regra_id } = o.params!.path!
    estado.regras[id] = estado.regras[id].map((r) => (r.id === regra_id ? { ...r, texto: o.body!.texto as string } : r))
    return { data: estado.regras[id].find((r) => r.id === regra_id) }
  })

  mocks.DELETE.mockImplementation(async (_caminho: string, o: Opcoes = {}) => {
    const { id, regra_id } = o.params!.path!
    estado.regras[id] = estado.regras[id].filter((r) => r.id !== regra_id)
    return { response: { status: 204 } }
  })

  return estado
}
