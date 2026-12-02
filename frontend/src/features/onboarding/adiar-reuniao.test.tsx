import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { AdiarReuniao } from "./adiar-reuniao"
import { ESTADO, LOJA, apiFalsa, estadoFalso } from "./api-falsa"

function montar(
  estado = estadoFalso(),
  rotas = {},
  props: Partial<React.ComponentProps<typeof AdiarReuniao>> = {},
) {
  const api = apiFalsa(rotas)
  const aoAtualizar = vi.fn()
  render(
    <AdiarReuniao
      aba="troca"
      estado={estado}
      cliente={api.cliente}
      lojaId={LOJA}
      aoAtualizar={aoAtualizar}
      planilha={<p>área da planilha</p>}
      preencher={<p>área da grade</p>}
      {...props}
    />,
  )
  return { ...api, aoAtualizar }
}

describe("AdiarReuniao", () => {
  it("oferece as três escolhas e começa preenchendo na grade", () => {
    montar()
    expect(screen.getByRole("radio", { name: /enviar a planilha/i })).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: /preencher na grade/i })).toBeChecked()
    expect(screen.getByRole("radio", { name: /vou ver isso na reunião/i })).not.toBeChecked()
    expect(screen.getByText("área da grade")).toBeInTheDocument()
    expect(screen.queryByText("área da planilha")).not.toBeInTheDocument()
  })

  it("escolher planilha troca a área sem chamar a API", async () => {
    const { chamadas } = montar()
    await userEvent.click(screen.getByRole("radio", { name: /enviar a planilha/i }))
    expect(screen.getByText("área da planilha")).toBeInTheDocument()
    expect(screen.queryByText("área da grade")).not.toBeInTheDocument()
    expect(chamadas).toHaveLength(0)
  })

  it("marcar na reunião grava o conjunto inteiro, esconde as áreas e devolve o estado", async () => {
    const depois = estadoFalso({ abas: { estoque: { adiada: true }, troca: { adiada: true } } })
    const { chamadas, aoAtualizar } = montar(
      estadoFalso({ abas: { estoque: { adiada: true } } }),
      { [`PUT ${ESTADO}/adiadas`]: { corpo: depois } },
    )
    await userEvent.click(screen.getByRole("radio", { name: /vou ver isso na reunião/i }))

    await waitFor(() => expect(aoAtualizar).toHaveBeenCalledWith(depois))
    const put = chamadas.find((c) => c.method === "PUT")!
    expect(await put.json()).toEqual({ abas: ["estoque", "troca"] })
  })

  it("aba já adiada abre em 'na reunião'; desmarcar remove só a aba", async () => {
    const depois = estadoFalso({ abas: { estoque: { adiada: true } } })
    const { chamadas, aoAtualizar } = montar(
      estadoFalso({ abas: { estoque: { adiada: true }, troca: { adiada: true } } }),
      { [`PUT ${ESTADO}/adiadas`]: { corpo: depois } },
    )
    expect(screen.getByRole("radio", { name: /vou ver isso na reunião/i })).toBeChecked()
    expect(screen.queryByText("área da grade")).not.toBeInTheDocument()
    expect(screen.getByText(/vamos ver isso na reunião/i)).toBeInTheDocument()

    await userEvent.click(screen.getByRole("radio", { name: /preencher na grade/i }))
    await waitFor(() => expect(aoAtualizar).toHaveBeenCalledWith(depois))
    expect(await chamadas.find((c) => c.method === "PUT")!.json()).toEqual({ abas: ["estoque"] })
  })

  it("sem planilha (WhatsApp) só há duas escolhas, com o rótulo próprio", () => {
    montar(estadoFalso(), {}, {
      aba: "whatsapp",
      planilha: undefined,
      rotuloPreencher: "Conectar agora pelo QR",
    })
    expect(screen.getAllByRole("radio")).toHaveLength(2)
    expect(screen.getByRole("radio", { name: "Conectar agora pelo QR" })).toBeChecked()
  })

  it("erro ao gravar avisa e mantém a escolha anterior", async () => {
    const { aoAtualizar } = montar(estadoFalso(), {
      [`PUT ${ESTADO}/adiadas`]: {
        status: 409,
        corpo: { erros: [{ caminho: "onboarding", mensagem: "Onboarding já enviado" }] },
      },
    })
    await userEvent.click(screen.getByRole("radio", { name: /vou ver isso na reunião/i }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Onboarding já enviado")
    expect(aoAtualizar).not.toHaveBeenCalled()
    expect(screen.getByRole("radio", { name: /preencher na grade/i })).toBeChecked()
  })
})
