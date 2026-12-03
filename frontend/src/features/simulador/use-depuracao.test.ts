import { act, renderHook, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { Depuracao } from "./api"
import { useDepuracao } from "./use-depuracao"

const LOJA = "11111111-1111-1111-1111-111111111111"

const obterDepuracao = vi.fn()
vi.mock("./api", () => ({
  obterDepuracao: (...args: unknown[]) => obterDepuracao(...args),
}))

function dep(rodadas: number, leadId: string | null = "lead-1"): Depuracao {
  return {
    lead_id: leadId,
    detalhe: null,
    estado: leadId ? { etapa: "x" } : null,
    turnos: [],
    resumo: { custo_usd: "0.000000", custo_parcial: false, rodadas, tokens_entrada: 0, tokens_saida: 0 },
  }
}

beforeEach(() => {
  obterDepuracao.mockReset()
})
afterEach(() => {
  vi.useRealTimers()
})

describe("useDepuracao", () => {
  it("sem sessão fica vazio e não busca", () => {
    const { result } = renderHook(() => useDepuracao(LOJA, null))
    expect(result.current.status).toBe("vazio")
    expect(obterDepuracao).not.toHaveBeenCalled()
  })

  it("busca ao receber a sessão e fica pronto", async () => {
    obterDepuracao.mockResolvedValue(dep(1))
    const { result } = renderHook(() => useDepuracao(LOJA, "s1"))
    expect(result.current.status).toBe("carregando")
    await waitFor(() => expect(result.current.status).toBe("pronto"))
    expect(obterDepuracao).toHaveBeenCalledWith(LOJA, "s1", undefined)
    expect(result.current.dados?.resumo.rodadas).toBe(1)
  })

  it("lead_id nulo (nenhuma mensagem ainda) é vazio", async () => {
    obterDepuracao.mockResolvedValue(dep(0, null))
    const { result } = renderHook(() => useDepuracao(LOJA, "s1"))
    await waitFor(() => expect(result.current.status).toBe("vazio"))
  })

  it("falha da rota vira erro e atualizar tenta de novo", async () => {
    obterDepuracao.mockRejectedValueOnce(new Error("falhou")).mockResolvedValueOnce(dep(2))
    const { result } = renderHook(() => useDepuracao(LOJA, "s1"))
    await waitFor(() => expect(result.current.status).toBe("erro"))
    act(() => result.current.atualizar())
    await waitFor(() => expect(result.current.status).toBe("pronto"))
    expect(result.current.dados?.resumo.rodadas).toBe(2)
  })

  it("sinalizarResposta busca de novo após ~800 ms e após ~3 s", async () => {
    vi.useFakeTimers()
    obterDepuracao.mockResolvedValue(dep(1))
    const { result } = renderHook(() => useDepuracao(LOJA, "s1"))
    await act(async () => {})
    expect(obterDepuracao).toHaveBeenCalledTimes(1)

    act(() => result.current.sinalizarResposta())
    await act(async () => {
      await vi.advanceTimersByTimeAsync(700)
    })
    expect(obterDepuracao).toHaveBeenCalledTimes(1)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(150)
    })
    expect(obterDepuracao).toHaveBeenCalledTimes(2)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2300)
    })
    expect(obterDepuracao).toHaveBeenCalledTimes(3)
  })

  it("descarta resposta fora de ordem", async () => {
    let soltarLenta: (d: Depuracao) => void = () => {}
    obterDepuracao
      .mockImplementationOnce(() => new Promise<Depuracao>((r) => (soltarLenta = r)))
      .mockResolvedValueOnce(dep(5))
    const { result } = renderHook(() => useDepuracao(LOJA, "s1"))
    act(() => result.current.atualizar())
    await waitFor(() => expect(result.current.dados?.resumo.rodadas).toBe(5))

    await act(async () => soltarLenta(dep(1)))
    expect(result.current.dados?.resumo.rodadas).toBe(5)
  })

  it("trocar de sessão descarta o que estava pendente e limpa os dados", async () => {
    let soltarAntiga: (d: Depuracao) => void = () => {}
    obterDepuracao
      .mockImplementationOnce(() => new Promise<Depuracao>((r) => (soltarAntiga = r)))
      .mockResolvedValueOnce(dep(7))
    const { result, rerender } = renderHook(({ s }) => useDepuracao(LOJA, s), {
      initialProps: { s: "s1" as string | null },
    })
    rerender({ s: "s2" })
    await waitFor(() => expect(result.current.dados?.resumo.rodadas).toBe(7))

    await act(async () => soltarAntiga(dep(1)))
    expect(result.current.dados?.resumo.rodadas).toBe(7)

    rerender({ s: null })
    expect(result.current.status).toBe("vazio")
    expect(result.current.dados).toBeNull()
  })

  it("trocar de sessão cancela as buscas agendadas pela resposta", async () => {
    vi.useFakeTimers()
    obterDepuracao.mockResolvedValue(dep(1))
    const { result, rerender } = renderHook(({ s }) => useDepuracao(LOJA, s), {
      initialProps: { s: "s1" as string | null },
    })
    await act(async () => {})
    act(() => result.current.sinalizarResposta())
    rerender({ s: null })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000)
    })
    expect(obterDepuracao).toHaveBeenCalledTimes(1)
  })
})
