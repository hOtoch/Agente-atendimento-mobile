import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { PassoPreco } from "./passo-preco"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/preco`

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

const PRECO = {
  max_parcelas: 12,
  repassa_taxa: true,
  desconto_pix_tipo: "nenhum",
  desconto_pix_valor: null,
  aceita_entrada_mais_cartao: true,
  desconto_teto: "100.00",
  desconto_degrau: "50.00",
  oportunidade_ativa: false,
  oportunidade_dias_minimos: 0,
  oportunidade_valor: "0.00",
  oportunidade_conta_no_teto: false,
}

function preparar(preco: Record<string, unknown> = PRECO, aoPut?: () => { status: number; corpo: unknown }) {
  const enviados: Record<string, unknown>[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    if (new URL(req.url).pathname !== ROTA) return json({}, 404)
    if (req.method === "PUT") {
      enviados.push(await req.json())
      const r = aoPut?.()
      return r ? json(r.corpo, r.status) : json(preco)
    }
    return json(preco)
  })
  render(<PassoPreco cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} aoSalvar={vi.fn()} />)
  return { enviados }
}

describe("PassoPreco: escada de desconto", () => {
  it("mostra os rótulos do degrau e do teto com os valores da loja", async () => {
    preparar()
    expect(await screen.findByRole("textbox", { name: "Desconto por pedido (degrau)" })).toHaveValue("50")
    expect(screen.getByRole("textbox", { name: "Desconto máximo (teto)" })).toHaveValue("100")
  })

  it("explica o que acontece depois do teto e com pedido de brinde", async () => {
    preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(
      screen.getByText(
        "A IA libera o degrau a cada pedido do cliente até o teto. Se ele pedir mais que o teto, ou brinde/benefício, o atendimento vai para o vendedor com um resumo.",
      ),
    ).toBeInTheDocument()
  })

  it("salva o degrau e o teto editados", async () => {
    const { enviados } = preparar()
    const degrau = await screen.findByRole("textbox", { name: "Desconto por pedido (degrau)" })
    await userEvent.clear(degrau)
    await userEvent.type(degrau, "25")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_degrau: 25, desconto_teto: 100 })
  })
})

function grupo(nome: RegExp) {
  return screen.getByRole("radiogroup", { name: nome })
}

describe("PassoPreco: cartões e opções prontas", () => {
  it("degrau e teto ficam em cartões", async () => {
    preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.getByRole("group", { name: "Desconto por pedido (degrau)" })).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Desconto máximo (teto)" })).toBeInTheDocument()
  })

  it("parcelas 12x salvas abrem com 12x marcado e enviam max_parcelas=12", async () => {
    const { enviados } = preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(within(grupo(/parcelas/i)).getByRole("radio", { name: "12x" })).toBeChecked()
    await userEvent.click(within(grupo(/parcelas/i)).getByRole("radio", { name: "18x" }))
    await userEvent.click(within(grupo(/parcelas/i)).getByRole("radio", { name: "12x" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ max_parcelas: 12 })
  })

  it("parcelas fora das opções abrem em Outro com o número", async () => {
    preparar({ ...PRECO, max_parcelas: 6 })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(within(grupo(/parcelas/i)).getByRole("radio", { name: "Outro" })).toBeChecked()
    expect(screen.getByLabelText("Número de parcelas (1 a 21)")).toHaveValue("6")
  })

  it("Outro com 25 mostra o erro da API no cartão", async () => {
    const { enviados } = preparar(PRECO, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "max_parcelas", mensagem: "Informe de 1 a 21 parcelas." }] },
    }))
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await userEvent.click(within(grupo(/parcelas/i)).getByRole("radio", { name: "Outro" }))
    await userEvent.type(screen.getByLabelText("Número de parcelas (1 a 21)"), "25")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Informe de 1 a 21 parcelas.")).toBeInTheDocument()
    expect(enviados[0]).toMatchObject({ max_parcelas: 25 })
  })

  it("desconto no Pix em percentual envia tipo e valor", async () => {
    const { enviados } = preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await userEvent.click(within(grupo(/desconto no pix/i)).getByRole("radio", { name: "Percentual (%)" }))
    await userEvent.type(screen.getByLabelText("Desconto Pix (%)"), "5")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_pix_tipo: "percentual", desconto_pix_valor: 5 })
  })

  it("sem desconto no Pix envia valor null", async () => {
    const { enviados } = preparar({ ...PRECO, desconto_pix_tipo: "percentual", desconto_pix_valor: "5.00" })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.getByLabelText("Desconto Pix (%)")).toHaveValue("5")
    await userEvent.click(within(grupo(/desconto no pix/i)).getByRole("radio", { name: "Sem desconto" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_pix_tipo: "nenhum", desconto_pix_valor: null })
  })

  it("oportunidade única em sim/não mostra os campos só quando ativa", async () => {
    const { enviados } = preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.queryByRole("textbox", { name: "Oportunidade: valor (R$)" })).not.toBeInTheDocument()
    await userEvent.click(within(grupo(/oportunidade única/i)).getByRole("radio", { name: "Sim" }))
    await userEvent.type(screen.getByRole("textbox", { name: "Oportunidade: valor (R$)" }), "30")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ oportunidade_ativa: true, oportunidade_valor: 30 })
  })
})

describe("PassoPreco: dentro do onboarding em abas", () => {
  it("com registrarSalvar o botão Salvar some e o salvar registrado faz o PUT e devolve true", async () => {
    const enviados: unknown[] = []
    const fetchFalso = vi.fn(async (req: Request) => {
      if (req.method === "PUT") enviados.push(await req.json())
      return json(PRECO)
    })
    const registrar = vi.fn()
    render(
      <PassoPreco
        cliente={criarCliente("http://api.local", fetchFalso)}
        lojaId={LOJA}
        aoSalvar={vi.fn()}
        registrarSalvar={registrar}
      />,
    )
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
    const salvar = registrar.mock.calls.find(([, fn]) => fn)?.[1] as () => Promise<boolean>
    expect(await salvar()).toBe(true)
    expect(enviados).toHaveLength(1)
  })
})
