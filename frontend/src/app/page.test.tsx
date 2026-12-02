import { render } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import Home from "./page"

const mocks = vi.hoisted(() => ({ replace: vi.fn(), situacao: "liberado" as string }))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
}))

vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({ situacaoAgente: mocks.situacao }),
}))

beforeEach(() => {
  mocks.replace.mockReset()
  mocks.situacao = "liberado"
})

describe("raiz", () => {
  it("leva para /onboarding enquanto o onboarding não foi enviado", () => {
    mocks.situacao = "aguardando_onboarding"
    render(<Home />)
    expect(mocks.replace).toHaveBeenCalledWith("/onboarding")
  })

  it.each(["aguardando_liberacao", "liberado", "suspenso"])("leva para /kanban com a situação %s", (situacao) => {
    mocks.situacao = situacao
    render(<Home />)
    expect(mocks.replace).toHaveBeenCalledWith("/kanban")
  })
})
