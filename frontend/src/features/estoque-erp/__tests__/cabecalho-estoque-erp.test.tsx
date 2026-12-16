import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { CabecalhoEstoqueErp } from "../cabecalho-estoque-erp"

vi.mock("next/link", () => ({
  default: ({ href, children, ...resto }: { href: string; children: ReactNode }) => (
    <a href={href} {...resto}>
      {children}
    </a>
  ),
}))

function montar(props: Partial<Parameters<typeof CabecalhoEstoqueErp>[0]> = {}) {
  const aoSincronizar = vi.fn()
  render(
    <CabecalhoEstoqueErp
      abaAtiva="pendentes"
      pendentes={3}
      ultimaSincronizacao="2026-12-15T17:30:00Z"
      sincronizando={false}
      aoSincronizar={aoSincronizar}
      {...props}
    />,
  )
  return { aoSincronizar }
}

describe("CabecalhoEstoqueErp", () => {
  it("mostra o título e as três abas como links", () => {
    montar()
    expect(screen.getByRole("heading", { name: "Estoque do ERP" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /^Pendentes/ })).toHaveAttribute("href", "/estoque-erp")
    expect(screen.getByRole("link", { name: "Regras" })).toHaveAttribute("href", "/estoque-erp/regras")
    expect(screen.getByRole("link", { name: "Importados" })).toHaveAttribute("href", "/estoque-erp/importados")
  })

  it("marca só a aba ativa com aria-current", () => {
    montar({ abaAtiva: "regras" })
    expect(screen.getByRole("link", { name: "Regras" })).toHaveAttribute("aria-current", "page")
    expect(screen.getByRole("link", { name: /^Pendentes/ })).not.toHaveAttribute("aria-current")
    expect(screen.getByRole("link", { name: "Importados" })).not.toHaveAttribute("aria-current")
  })

  it("mostra o contador de pendentes e esconde quando é zero", () => {
    const { unmount } = render(
      <CabecalhoEstoqueErp
        abaAtiva="pendentes"
        pendentes={3}
        ultimaSincronizacao={null}
        sincronizando={false}
        aoSincronizar={() => {}}
      />,
    )
    expect(screen.getByRole("link", { name: "Pendentes 3" })).toBeInTheDocument()
    unmount()
    montar({ pendentes: 0 })
    expect(screen.getByRole("link", { name: "Pendentes" })).toBeInTheDocument()
  })

  it("chama aoSincronizar ao clicar em Sincronizar agora", async () => {
    const { aoSincronizar } = montar()
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    expect(aoSincronizar).toHaveBeenCalledTimes(1)
  })

  it("desabilita o botão enquanto sincroniza", async () => {
    const { aoSincronizar } = montar({ sincronizando: true })
    const botao = screen.getByRole("button", { name: /Sincronizando/ })
    expect(botao).toBeDisabled()
    expect(botao).toHaveAttribute("aria-busy", "true")
    await userEvent.click(botao)
    expect(aoSincronizar).not.toHaveBeenCalled()
  })

  it("mostra a hora da última sincronização em pt-BR (Brasília)", () => {
    montar({ ultimaSincronizacao: "2026-12-15T17:30:00Z" })
    expect(screen.getByText(/15\/12.*14:30/)).toBeInTheDocument()
  })

  it("avisa quando ainda não sincronizou", () => {
    montar({ ultimaSincronizacao: null })
    expect(screen.getByText("Ainda não sincronizou")).toBeInTheDocument()
  })
})
