import { render } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { InboxDaPagina } from "./inbox-da-pagina"

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  params: new URLSearchParams(),
  onSelecionar: null as null | ((id: string | null) => void),
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
  usePathname: () => "/conversas",
  useSearchParams: () => mocks.params,
}))

vi.mock("./inbox", () => ({
  Inbox: ({ onSelecionar }: { onSelecionar: (id: string | null) => void }) => {
    mocks.onSelecionar = onSelecionar
    return null
  },
}))

beforeEach(() => {
  mocks.replace.mockReset()
  mocks.params = new URLSearchParams("lead=X")
  mocks.onSelecionar = null
})

describe("InboxDaPagina", () => {
  it("abrir uma conversa põe ?lead= no endereço", () => {
    render(<InboxDaPagina lojaId="loja-1" />)
    mocks.onSelecionar?.("Y")
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?lead=Y", { scroll: false })
  })

  it("fechar a conversa (Voltar para a lista, resetar, conversa apagada) mantém a Lista", () => {
    // Revisão do PR #365 (2026-12-08): no celular, "Voltar para a lista" levava ao Quadro, porque o endereço ficava
    // sem ?lead= e sem ?visao=, e Conversas abre no Quadro por padrão.
    render(<InboxDaPagina lojaId="loja-1" />)
    mocks.onSelecionar?.(null)
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?visao=lista", { scroll: false })
  })
})
