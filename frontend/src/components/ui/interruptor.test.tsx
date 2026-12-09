import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it, vi } from "vitest"

import { Interruptor } from "./interruptor"

function Controlado({ inicial = false, aoMudar }: { inicial?: boolean; aoMudar?: (v: boolean) => void }) {
  const [marcado, setMarcado] = useState(inicial)
  return (
    <Interruptor
      rotulo="Follow-up"
      marcado={marcado}
      aoMudar={(v) => {
        setMarcado(v)
        aoMudar?.(v)
      }}
    />
  )
}

describe("Interruptor", () => {
  it("clicar chama aoMudar com o novo valor e troca Desligado por Ligado", async () => {
    const user = userEvent.setup()
    const aoMudar = vi.fn()
    render(<Controlado aoMudar={aoMudar} />)
    const chave = screen.getByRole("switch", { name: "Follow-up" })
    expect(chave).toHaveAttribute("aria-checked", "false")
    expect(screen.getByText("Desligado")).toBeVisible()

    await user.click(chave)
    expect(aoMudar).toHaveBeenCalledWith(true)
    expect(chave).toHaveAttribute("aria-checked", "true")
    expect(screen.getByText("Ligado")).toBeVisible()
    expect(screen.queryByText("Desligado")).not.toBeInTheDocument()
  })

  it("marcado começa Ligado e clicar desliga", async () => {
    const user = userEvent.setup()
    const aoMudar = vi.fn()
    render(<Controlado inicial aoMudar={aoMudar} />)
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true")
    await user.click(screen.getByRole("switch"))
    expect(aoMudar).toHaveBeenCalledWith(false)
  })

  it("desabilitado e ocupado não deixam mudar", async () => {
    const user = userEvent.setup()
    const aoMudar = vi.fn()
    const { rerender } = render(<Interruptor rotulo="X" marcado={false} aoMudar={aoMudar} desabilitado />)
    await user.click(screen.getByRole("switch"))
    rerender(<Interruptor rotulo="X" marcado={false} aoMudar={aoMudar} ocupado />)
    await user.click(screen.getByRole("switch"))
    expect(aoMudar).not.toHaveBeenCalled()
    expect(screen.getByRole("switch")).toHaveAttribute("aria-busy", "true")
  })
})
