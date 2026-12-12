import { act, renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { avisarMudancaDePendentes, usePendentes } from "../use-pendentes"

const mocks = vi.hoisted(() => ({ GET: vi.fn() }))

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: mocks.GET },
}))

beforeEach(() => mocks.GET.mockReset())

describe("usePendentes (contador do menu)", () => {
  it("admin: busca o total de pendentes", async () => {
    mocks.GET.mockResolvedValue({ data: { total: 7 } })
    const { result } = renderHook(() => usePendentes(true, "/hoje"))
    await waitFor(() => expect(result.current).toBe(7))
    expect(mocks.GET).toHaveBeenCalledWith("/admin/apontamentos/pendentes")
  })

  it("não admin: não chama a API e não mostra contador", () => {
    const { result } = renderHook(() => usePendentes(false, "/hoje"))
    expect(result.current).toBeNull()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("falha na API: sem contador, sem erro", async () => {
    mocks.GET.mockResolvedValue({ data: undefined, error: { erros: [] } })
    const { result } = renderHook(() => usePendentes(true, "/hoje"))
    await waitFor(() => expect(mocks.GET).toHaveBeenCalled())
    expect(result.current).toBeNull()
  })

  it("busca de novo ao navegar e quando uma decisão é gravada", async () => {
    mocks.GET.mockResolvedValue({ data: { total: 3 } })
    const { result, rerender } = renderHook(({ rota }) => usePendentes(true, rota), { initialProps: { rota: "/hoje" } })
    await waitFor(() => expect(result.current).toBe(3))
    mocks.GET.mockResolvedValue({ data: { total: 2 } })
    rerender({ rota: "/apontamentos" })
    await waitFor(() => expect(result.current).toBe(2))
    mocks.GET.mockResolvedValue({ data: { total: 1 } })
    act(() => avisarMudancaDePendentes())
    await waitFor(() => expect(result.current).toBe(1))
  })
})
