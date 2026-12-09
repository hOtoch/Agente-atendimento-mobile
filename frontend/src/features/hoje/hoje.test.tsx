import { act, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { card, colunas } from "@/features/kanban/fixtures"
import type { EventoPainel } from "@/lib/api"
import { conferirUmaFrasePorCartao } from "@/test/frases"

import { Hoje } from "./hoje"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  assinar: vi.fn(),
  sessao: { podeAgir: true },
}))

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => mocks.sessao.podeAgir,
}))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET }, assinarEventosLoja: mocks.assinar }
})

const LOJA = "00000000-0000-4000-8000-00000000de30"
const VEND = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
const AGORA = new Date("2026-12-08T15:00:00Z") // 12h em Brasília
let emitir: (e: EventoPainel) => void

// O exemplo dos 6 clientes: 4 abertas, 2 com a IA, 1 aguardando, 1 fechada hoje (R$ 5.180,00).
const seis = () => [
  card({ id: "1", etapa: "novo_contato", nome: "Maria Souza", aparelho_desejado: "iPhone 13 128GB" }),
  card({ id: "2", etapa: "interesse_qualificado", nome: "Pedro Alves" }),
  card({
    id: "3",
    etapa: "com_o_vendedor",
    dono: "vendedor",
    nome: "Bruno Lima",
    aparelho_desejado: "Galaxy S23",
    valor_estimado: "3499.90",
    etapa_desde: "2026-12-08T14:42:00Z", // espera há 18 min
  }),
  card({ id: "4", etapa: "com_o_vendedor", dono: `vendedor:${VEND}`, vendedor_id: VEND, vendedor_nome: "Ana Paula" }),
  card({
    id: "5",
    etapa: "venda_fechada",
    dono: `vendedor:${VEND}`,
    etapa_desde: "2026-12-08T13:00:00Z",
    valor_estimado: "5180.00",
  }),
  card({ id: "6", etapa: "venda_fechada", etapa_desde: "2026-12-07T13:00:00Z", valor_estimado: "2000.00" }),
]

function carregar(leads = seis()) {
  mocks.GET.mockResolvedValue({ data: { etapas: colunas(leads) } })
}

async function abrir() {
  const r = render(<Hoje lojaId={LOJA} />)
  await screen.findByText("Bruno Lima")
  return r
}

function numero(rotulo: string) {
  return within(screen.getByRole("group", { name: rotulo }))
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ toFake: ["Date"] })
  vi.setSystemTime(AGORA)
  mocks.sessao.podeAgir = true
  mocks.assinar.mockImplementation((_loja: string, cb: (e: EventoPainel) => void) => {
    emitir = cb
    return vi.fn()
  })
  carregar()
})

afterEach(() => vi.useRealTimers())

describe("Hoje", () => {
  it("o exemplo dos 6 clientes mostra 4, 2, 1 e 1 com R$ 5.180,00", async () => {
    await abrir()
    expect(numero("Conversas abertas").getByText("4")).toBeInTheDocument()
    expect(numero("Com a IA agora").getByText("2")).toBeInTheDocument()
    expect(numero("Aguardando você").getByText("1")).toBeInTheDocument()
    const vendas = numero("Vendas fechadas hoje")
    expect(vendas.getByText("1")).toBeInTheDocument()
    expect(vendas.getByText(/R\$\s5\.180,00/)).toBeInTheDocument()
  })

  it("Aguardando você aparece em destaque quando há alguém esperando", async () => {
    await abrir()
    expect(screen.getByRole("group", { name: "Aguardando você" })).toHaveClass("ring-primary")
    expect(screen.getByRole("group", { name: "Com a IA agora" })).not.toHaveClass("ring-primary")
  })

  it("Precisa de você lista nome, aparelho, tempo de espera, valor e urgência", async () => {
    await abrir()
    const secao = screen.getByRole("region", { name: "Precisa de você" })
    const item = within(secao).getByRole("listitem")
    expect(within(item).getByText("Bruno Lima")).toBeInTheDocument()
    expect(within(item).getByText("Galaxy S23")).toBeInTheDocument()
    expect(within(item).getByText("há 18 min")).toBeInTheDocument()
    expect(within(item).getByText(/R\$\s3\.499,90/)).toBeInTheDocument()
    // alta (>= 5 min): ponto de urgência com texto
    expect(within(item).getByText("Urgente")).toBeInTheDocument()
    expect(item.querySelector("[data-urgencia='alta']")).toHaveClass("bg-warning")
  })

  it("Assumir leva para a conversa do cliente", async () => {
    await abrir()
    expect(screen.getByRole("link", { name: /Assumir/ })).toHaveAttribute("href", "/conversas?lead=3")
  })

  it("para o admin (só consulta) o link Assumir não aparece", async () => {
    mocks.sessao.podeAgir = false
    await abrir()
    expect(screen.getByText("Bruno Lima")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: /Assumir/ })).not.toBeInTheDocument()
  })

  it("quem espera há menos de 5 minutos não é urgente", async () => {
    carregar([card({ id: "3", etapa: "com_o_vendedor", dono: "vendedor", nome: "Bruno Lima", etapa_desde: "2026-12-08T14:58:00Z" })])
    await abrir()
    expect(screen.queryByText("Urgente")).not.toBeInTheDocument()
    expect(screen.getByText("há 2 min")).toBeInTheDocument()
  })

  it("o que espera há mais tempo vem primeiro", async () => {
    carregar([
      card({ id: "a", etapa: "com_o_vendedor", dono: "vendedor", nome: "Recente", etapa_desde: "2026-12-08T14:50:00Z" }),
      card({ id: "b", etapa: "com_o_vendedor", dono: "vendedor", nome: "Antigo", etapa_desde: "2026-12-08T14:00:00Z" }),
    ])
    render(<Hoje lojaId={LOJA} />)
    await screen.findByText("Antigo")
    const nomes = within(screen.getByRole("region", { name: "Precisa de você" }))
      .getAllByRole("listitem")
      .map((li) => li.textContent)
    expect(nomes[0]).toContain("Antigo")
    expect(nomes[1]).toContain("Recente")
  })

  it("um evento que deixa o cliente aguardando vendedor o coloca em Precisa de você, sem recarregar", async () => {
    await abrir()
    expect(screen.queryByText("Pedro Alves")).not.toBeInTheDocument()
    act(() =>
      emitir({
        evento: "DonoMudou",
        lead_id: "2",
        dono: "vendedor",
        vendedor_id: null,
        em: new Date().toISOString(),
      } as EventoPainel),
    )
    const secao = screen.getByRole("region", { name: "Precisa de você" })
    expect(within(secao).getByText("Pedro Alves")).toBeInTheDocument()
    expect(numero("Aguardando você").getByText("2")).toBeInTheDocument()
    expect(mocks.GET).toHaveBeenCalledTimes(1)
  })

  it("lista vazia mostra 'Ninguém esperando por você agora'", async () => {
    carregar([card({ id: "1", etapa: "novo_contato", nome: "Maria Souza" })])
    render(<Hoje lojaId={LOJA} />)
    expect(await screen.findByText("Ninguém esperando por você agora")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: /Assumir/ })).not.toBeInTheDocument()
  })

  it("Quem está atendendo separa IA e equipe, com a linha do eixo no meio", async () => {
    await abrir()
    const secao = screen.getByRole("region", { name: "Quem está atendendo" })
    expect(within(secao).getByText("IA").closest("div")).toHaveTextContent("2")
    expect(within(secao).getByText("Equipe").closest("div")).toHaveTextContent("2")
    expect(secao.querySelector("[data-slot=linha-eixo]")).not.toBeNull()
  })

  it("o funil mostra as cinco etapas com o total de cada uma", async () => {
    await abrir()
    const funil = screen.getByRole("region", { name: "Funil" })
    const itens = within(funil).getAllByRole("listitem")
    expect(itens).toHaveLength(5)
    expect(itens[0]).toHaveTextContent("Novo contato")
    expect(itens[0]).toHaveTextContent("1")
    expect(itens[3]).toHaveTextContent("Com o vendedor")
    expect(itens[3]).toHaveTextContent("2")
    expect(itens[4]).toHaveTextContent("Venda fechada")
    expect(itens[4]).toHaveTextContent("2")
  })

  it("sem tempo real, avisa como o Quadro", async () => {
    mocks.assinar.mockImplementation((_loja: string, _cb: unknown, opcoes?: { onErro?: () => void }) => {
      opcoes?.onErro?.()
      return vi.fn()
    })
    await abrir()
    const aviso = await screen.findByRole("status")
    expect(aviso).toHaveTextContent("Tempo real indisponível")
    expect(aviso.querySelector("svg")).toHaveClass("text-warning")
  })

  it("falha ao carregar oferece tentar de novo", async () => {
    mocks.GET.mockResolvedValue({ error: { detail: "x" } })
    render(<Hoje lojaId={LOJA} />)
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })

  it("nenhum cartão tem mais de uma frase de apoio visível", async () => {
    const { container } = await abrir()
    conferirUmaFrasePorCartao(container)
  })

  it("390 px: os números ficam em duas colunas e nada força rolagem lateral", async () => {
    await abrir()
    const grade = screen.getByRole("group", { name: "Conversas abertas" }).parentElement!
    expect(grade).toHaveClass("grid-cols-2")
    expect(grade).toHaveClass("lg:grid-cols-4")
    const item = within(screen.getByRole("region", { name: "Precisa de você" })).getByRole("listitem")
    expect(item).toHaveClass("flex-wrap")
  })
})
