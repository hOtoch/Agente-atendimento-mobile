import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { SeletorPeriodo } from "./seletor-periodo"

const OPCOES = [
  { dias: 7, rotulo: "7 dias" },
  { dias: 30, rotulo: "30 dias" },
]

describe("SeletorPeriodo", () => {
  it("marca a opção escolhida e avisa a troca", async () => {
    const user = userEvent.setup()
    const aoMudar = vi.fn()
    render(<SeletorPeriodo opcoes={OPCOES} valor={30} aoMudar={aoMudar} />)

    expect(screen.getByRole("group", { name: "Período" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "30 dias" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByRole("button", { name: "7 dias" })).toHaveAttribute("aria-pressed", "false")

    await user.click(screen.getByRole("button", { name: "7 dias" }))
    expect(aoMudar).toHaveBeenCalledWith(7)
  })
})
