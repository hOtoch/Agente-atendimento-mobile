import { act, renderHook, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { apiFalsa as apiRegras } from "../apontamentos/fixtures"
import { criarCliente } from "@/lib/api"

import {
  useResumoComandos,
  useResumoFollowup,
  useResumoHorario,
  useResumoIndicacao,
  useResumoRegras,
  useResumoRetorno,
} from "./use-resumos"

const LOJA = "00000000-0000-4000-8000-00000000de30"

const GRADE = Array.from({ length: 7 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" }))
const FOLLOWUP = {
  ligado: true,
  horas_por_etapa: { interesse_qualificado: 2 },
  max_tentativas: 2,
  intervalo_horas: 24,
  hora_inicio: "09:00",
  hora_fim: "18:00",
  max_dias_parado: 7,
  textos_etapas: null,
  recontato_antecedencia_dias: 2,
  retorno_ia_minutos: 10,
  retorno_apos_fala_vendedor: true,
  retorno_cliente_calado: true,
  retorno_calado_minutos: 15,
}
const PERFIL = { nome_exibicao: "Loja", comandos_cliente_ativos: true, programa_indicacao: null }

function clienteCom(respostas: Record<string, { status?: number; corpo: unknown }>) {
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    const chave = Object.keys(respostas).find((k) => pathname.endsWith(k))
    const r = chave ? respostas[chave] : { status: 404, corpo: {} }
    return new Response(JSON.stringify(r.corpo), {
      status: r.status ?? 200,
      headers: { "Content-Type": "application/json" },
    })
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), fetchFalso }
}

describe("hooks de resumo", () => {
  it("horário: null enquanto carrega e depois o resumo do modo salvo", async () => {
    const { cliente } = clienteCom({ "/config/horario-ia": { corpo: { modo: "proprio", dias: GRADE } } })
    const { result } = renderHook(() => useResumoHorario(cliente, LOJA))
    expect(result.current.resumo).toBeNull()
    expect(result.current.falhou).toBe(false)
    await waitFor(() => expect(result.current.resumo).toEqual({ estado: "Horário próprio", tom: "neutro" }))
  })

  it("follow-up e retorno leem o mesmo GET e resumem cada um o seu pedaço", async () => {
    const { cliente } = clienteCom({ "/config/followup": { corpo: FOLLOWUP } })
    const f = renderHook(() => useResumoFollowup(cliente, LOJA))
    const r = renderHook(() => useResumoRetorno(cliente, LOJA))
    await waitFor(() => expect(f.result.current.resumo).toEqual({ estado: "Ligado", tom: "ok" }))
    await waitFor(() => expect(r.result.current.resumo).toEqual({ estado: "Volta em 10 min", tom: "neutro" }))
  })

  it("retorno: a API manda null no prazo quando a IA nunca volta", async () => {
    const { cliente } = clienteCom({ "/config/followup": { corpo: { ...FOLLOWUP, retorno_ia_minutos: null } } })
    const { result } = renderHook(() => useResumoRetorno(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).toEqual({ estado: "Não volta sozinha", tom: "atencao" }))
  })

  it("indicação e comandos leem o perfil", async () => {
    const { cliente } = clienteCom({
      "/config/perfil": { corpo: { ...PERFIL, programa_indicacao: "Indique e ganhe.", comandos_cliente_ativos: false } },
    })
    const i = renderHook(() => useResumoIndicacao(cliente, LOJA))
    const c = renderHook(() => useResumoComandos(cliente, LOJA))
    await waitFor(() => expect(i.result.current.resumo).toEqual({ estado: "Ligado", tom: "ok" }))
    await waitFor(() => expect(c.result.current.resumo).toEqual({ estado: "Desligados", tom: "neutro" }))
  })

  it("regras: conta as regras da equipe", async () => {
    const regra = { id: "r1", texto: "x", apontamento_id: null, criado_em: "", atualizado_em: "" }
    const { cliente } = apiRegras([], [regra, { ...regra, id: "r2" }, { ...regra, id: "r3" }])
    const { result } = renderHook(() => useResumoRegras(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).toEqual({ estado: "3 regras", tom: "neutro" }))
  })

  it("falha de carga: resumo null e falhou true", async () => {
    const { cliente } = clienteCom({ "/config/followup": { status: 500, corpo: { erros: [] } } })
    const { result } = renderHook(() => useResumoFollowup(cliente, LOJA))
    await waitFor(() => expect(result.current.falhou).toBe(true))
    expect(result.current.resumo).toBeNull()
  })

  it("recarregar refaz o GET e atualiza o resumo", async () => {
    let corpo: unknown = { ...FOLLOWUP, ligado: false }
    const fetchFalso = vi.fn(
      async () => new Response(JSON.stringify(corpo), { headers: { "Content-Type": "application/json" } }),
    )
    const cliente = criarCliente("http://api.local", fetchFalso)
    const { result } = renderHook(() => useResumoFollowup(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo?.estado).toBe("Desligado"))
    corpo = { ...FOLLOWUP, ligado: true }
    act(() => result.current.recarregar())
    await waitFor(() => expect(result.current.resumo?.estado).toBe("Ligado"))
    expect(fetchFalso).toHaveBeenCalledTimes(2)
  })
})
