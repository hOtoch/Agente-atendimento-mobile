import { fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { GradeSemanal, type DiaGrade } from "./grade-semanal"

const ABERTO: DiaGrade = { aberto: true, inicio: "09:00", fim: "18:00" }
const FECHADO: DiaGrade = { aberto: false, inicio: "09:00", fim: "18:00" }
const SEMANA: DiaGrade[] = [ABERTO, ABERTO, ABERTO, ABERTO, ABERTO, FECHADO, FECHADO]

function montar(props: Partial<React.ComponentProps<typeof GradeSemanal>> = {}) {
  const aoMudarDia = vi.fn()
  render(<GradeSemanal rotulo="Horário por dia" dias={SEMANA} aoMudarDia={aoMudarDia} {...props} />)
  return { aoMudarDia }
}

describe("GradeSemanal", () => {
  it("mostra os 7 dias na ordem, de segunda a domingo", () => {
    montar()
    const lista = screen.getByRole("list", { name: "Horário por dia" })
    const itens = within(lista).getAllByRole("listitem")
    expect(itens).toHaveLength(7)
    expect(itens[0]).toHaveTextContent("Segunda-feira")
    expect(itens[6]).toHaveTextContent("Domingo")
  })

  it("dia aberto mostra os horários habilitados; fechado, desabilitados", () => {
    montar()
    expect(screen.getByLabelText("Segunda-feira: início")).toHaveValue("09:00")
    expect(screen.getByLabelText("Segunda-feira: início")).toBeEnabled()
    expect(screen.getByLabelText("Sábado: início")).toBeDisabled()
    expect(screen.getByRole("switch", { name: "Sábado aberto" })).not.toBeChecked()
    expect(within(screen.getByTestId("dia-5")).getByText("Fechado")).toBeInTheDocument()
  })

  it("avisa qual dia mudou e o que mudou", async () => {
    const user = userEvent.setup()
    const { aoMudarDia } = montar()
    await user.click(screen.getByRole("switch", { name: "Sábado aberto" }))
    expect(aoMudarDia).toHaveBeenLastCalledWith(5, { aberto: true })
    fireEvent.change(screen.getByLabelText("Terça-feira: fim"), { target: { value: "17:30" } })
    expect(aoMudarDia).toHaveBeenLastCalledWith(1, { fim: "17:30" })
    fireEvent.change(screen.getByLabelText("Terça-feira: início"), { target: { value: "08:00" } })
    expect(aoMudarDia).toHaveBeenLastCalledWith(1, { inicio: "08:00" })
  })

  it("mostra o erro do dia ligado ao campo", () => {
    montar({ erros: { 2: { fim: "O fim deve ser depois do início." } } })
    expect(within(screen.getByTestId("dia-2")).getByText("O fim deve ser depois do início.")).toBeInTheDocument()
    expect(screen.getByLabelText("Quarta-feira: fim")).toBeInvalid()
    expect(screen.getByLabelText("Quarta-feira: início")).toBeValid()
  })

  it("somente leitura trava os interruptores e os horários", async () => {
    const user = userEvent.setup()
    const { aoMudarDia } = montar({ somenteLeitura: true })
    expect(screen.getByRole("switch", { name: "Sábado aberto" })).toHaveAttribute("aria-disabled", "true")
    expect(screen.getByLabelText("Segunda-feira: início")).toHaveAttribute("readonly")
    await user.click(screen.getByRole("switch", { name: "Sábado aberto" }))
    expect(aoMudarDia).not.toHaveBeenCalled()
  })

  it("o prefixo muda o id do erro e o testid de cada dia", () => {
    montar({ prefixo: "horario-loja", prefixoTestId: "loja", erros: { 0: { inicio: "Informe o horário." } } })
    expect(screen.getByTestId("loja-0")).toBeInTheDocument()
    expect(screen.getByText("Informe o horário.")).toHaveAttribute("id", "horario-loja-dia-0-erro")
    expect(screen.getByLabelText("Segunda-feira: início")).toHaveAttribute("aria-describedby", "horario-loja-dia-0-erro")
  })
})
