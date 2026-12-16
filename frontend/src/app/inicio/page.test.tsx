import { render } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import Home from "./page"

const mocks = vi.hoisted(() => ({ replace: vi.fn(), situacao: "liberado" as string, admin: false, papel: "gerente" as string | null }))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
}))

vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({ situacaoAgente: mocks.situacao, admin: mocks.admin, papel: mocks.papel }),
}))

beforeEach(() => {
  mocks.replace.mockReset()
  mocks.situacao = "liberado"
  mocks.admin = false
  mocks.papel = "gerente"
})

describe("/inicio (a antiga raiz)", () => {
  it.each(["liberado", "aguardando_onboarding"])("admin vai para /lojas (situação %s)", (situacao) => {
    mocks.admin = true
    mocks.situacao = situacao
    render(<Home />)
    expect(mocks.replace).toHaveBeenCalledWith("/lojas")
    expect(mocks.replace).toHaveBeenCalledTimes(1)
  })

  it("leva para /onboarding enquanto o onboarding não foi enviado", () => {
    mocks.situacao = "aguardando_onboarding"
    render(<Home />)
    expect(mocks.replace).toHaveBeenCalledWith("/onboarding")
  })

  it.each(["aguardando_liberacao", "liberado", "suspenso"])("leva para /hoje com a situação %s", (situacao) => {
    mocks.situacao = situacao
    render(<Home />)
    expect(mocks.replace).toHaveBeenCalledWith("/hoje")
  })

  it.each(["aguardando_onboarding", "liberado", "suspenso"])("vendedor vai para /conversas (situação %s)", (situacao) => {
    mocks.papel = "vendedor"
    mocks.situacao = situacao
    render(<Home />)
    expect(mocks.replace).toHaveBeenCalledWith("/conversas")
    expect(mocks.replace).toHaveBeenCalledTimes(1)
  })
})
