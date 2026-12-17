import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import type { Metricas } from "@/lib/api"

import { ForaDoHorario } from "./fora-do-horario"
import { foraDoHorarioCompleto } from "./fixtures"

type Fora = NonNullable<Metricas["fora_do_horario"]>

const ind = (valor: number | null, anterior: number | null, variacao_pct: number | null) => ({
  valor,
  anterior,
  variacao_pct,
})

const faixa = () => screen.getByRole("region", { name: "Enquanto sua loja estava fechada" })
const tile = (nome: string) => within(faixa()).getByRole("group", { name: nome })

function zerado(sobrescrever: Partial<Fora> = {}): Fora {
  return {
    conversas: ind(0, 0, 0),
    acordos: ind(0, 0, 0),
    taxa_conversao: ind(null, null, null),
    fatia: ind(0, 0, 0),
    espera_media_ms: ind(null, null, null),
    tempo_resposta_media_ms: ind(null, null, null),
    prontos_vendedor: ind(0, 0, 0),
    ...sobrescrever,
  }
}

describe("ForaDoHorario: com a grade cadastrada", () => {
  it("mostra os números do período com a loja fechada", () => {
    render(<ForaDoHorario dados={foraDoHorarioCompleto()} />)

    const f = within(faixa())
    expect(f.getByText("40")).toBeInTheDocument()
    expect(f.getByText("conversas atendidas fora do horário")).toBeInTheDocument()
    expect(within(tile("Viraram venda")).getByText("6 (15%)")).toBeInTheDocument()
    const fatia = tile("Das conversas atendidas")
    expect(within(fatia).getByText("40%")).toBeInTheDocument()
    expect(within(tile("Espera evitada")).getByText("27,5 h")).toBeInTheDocument()
    expect(within(tile("Resposta da IA")).getByText("2,4 s")).toBeInTheDocument()
    expect(within(tile("Prontos para o vendedor")).getByText("4")).toBeInTheDocument()
  })

  it("cada número leva a seta de variação, com o sentido certo (bom / ruim)", () => {
    render(<ForaDoHorario dados={foraDoHorarioCompleto()} />)

    // Principal: mais conversas é bom.
    expect(within(faixa()).getAllByText("+60%")[0].closest("[data-tom]")).toHaveAttribute("data-tom", "bom")
    // Vendas: +20% bom. Espera evitada maior: bom. Resposta menor (-20%): bom.
    expect(within(tile("Viraram venda")).getByText("+20%").closest("[data-tom]")).toHaveAttribute("data-tom", "bom")
    expect(within(tile("Espera evitada")).getByText("+10%").closest("[data-tom]")).toHaveAttribute("data-tom", "bom")
    expect(within(tile("Resposta da IA")).getByText("-20%").closest("[data-tom]")).toHaveAttribute("data-tom", "bom")
    // Prontos sem mudança: neutro.
    expect(within(tile("Prontos para o vendedor")).getByText("0%").closest("[data-tom]")).toHaveAttribute("data-tom", "neutro")
  })

  it("resposta da IA mais lenta aparece como ruim", () => {
    render(
      <ForaDoHorario dados={{ ...foraDoHorarioCompleto(), tempo_resposta_media_ms: ind(3600, 3000, 20) }} />,
    )
    expect(within(tile("Resposta da IA")).getByText("+20%").closest("[data-tom]")).toHaveAttribute("data-tom", "ruim")
  })

  it("sem nenhuma conversa fora do horário, diz que ninguém escreveu e mostra traços nas razões", () => {
    render(<ForaDoHorario dados={zerado()} />)

    expect(within(faixa()).getByText("Nenhum cliente escreveu com a loja fechada neste período")).toBeInTheDocument()
    expect(within(tile("Viraram venda")).getByText("0 (—)")).toBeInTheDocument()
    expect(within(tile("Espera evitada")).getByText("—")).toBeInTheDocument()
    expect(within(tile("Resposta da IA")).getByText("—")).toBeInTheDocument()
  })

  it("fatia sem base (nenhuma conversa atendida) mostra traço", () => {
    render(<ForaDoHorario dados={zerado({ fatia: ind(null, null, null) })} />)
    expect(within(tile("Das conversas atendidas")).getByText("—")).toBeInTheDocument()
  })

  it("não mostra o convite para cadastrar o horário", () => {
    render(<ForaDoHorario dados={foraDoHorarioCompleto()} />)
    expect(screen.queryByRole("link")).toBeNull()
  })
})

describe("ForaDoHorario: loja sem grade de horário", () => {
  it("convida a cadastrar o horário, com link para o ajuste", () => {
    render(<ForaDoHorario dados={null} />)

    const f = within(faixa())
    expect(f.getByText(/Cadastre o horário da sua loja/)).toBeInTheDocument()
    expect(f.getByRole("link", { name: "Cadastrar horário da loja" })).toHaveAttribute(
      "href",
      "/configuracoes?ajuste=horario-loja",
    )
    expect(f.queryByRole("group")).toBeNull()
  })
})
