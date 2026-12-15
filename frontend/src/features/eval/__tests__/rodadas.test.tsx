import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { detalheRodada, listaRodadas, RODADA_1, RODADA_2, rodada } from "../fixtures"
import { Rodadas } from "../rodadas"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  toast: { erro: vi.fn(), sucesso: vi.fn() },
}))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, POST: mocks.POST, PUT: vi.fn() } }
})

vi.mock("@/components/ui/toast", () => ({ toast: mocks.toast }))

function responder(lista: () => ReturnType<typeof listaRodadas>) {
  mocks.GET.mockImplementation(async (caminho: string) => {
    if (caminho === "/admin/eval/rodadas") return { data: lista() }
    if (caminho === "/admin/eval/rodadas/{rodada_id}") return { data: detalheRodada() }
    return { data: undefined, error: {} }
  })
}

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.toast.erro, mocks.toast.sucesso]) m.mockReset()
})

describe("Rodadas: lista", () => {
  it("mostra data, quem disparou, modelo, aprovados/total, custo e concordância", async () => {
    responder(() => listaRodadas())
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    const linha = within(await screen.findByRole("listitem", { name: /Rodada de 14\/12\/2026/ }))
    expect(linha.getByText("Dono da Plataforma")).toBeInTheDocument()
    expect(linha.getByText("gpt-6-luna")).toBeInTheDocument()
    expect(linha.getByText("37 de 50 aprovados")).toBeInTheDocument()
    expect(linha.getByText(/US\$\s?0,27/)).toBeInTheDocument()
    expect(await linha.findByText("92% de concordância")).toBeInTheDocument()
    expect(linha.getByText("Concluída")).toBeInTheDocument()
  })

  it("abrir uma rodada avisa a página com o id", async () => {
    responder(() => listaRodadas())
    const aoAbrir = vi.fn()
    render(<Rodadas aoAbrir={aoAbrir} intervaloMs={60_000} />)
    await userEvent.click(await screen.findByRole("button", { name: /Abrir a rodada de 14\/12\/2026/ }))
    expect(aoAbrir).toHaveBeenCalledWith(RODADA_1)
  })

  it("sem rodadas: convida a rodar o primeiro eval", async () => {
    responder(() => listaRodadas({ rodadas: [], rodadas_hoje: 0 }))
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    expect(await screen.findByText("Nenhuma rodada ainda")).toBeInTheDocument()
  })

  it("falha ao carregar: mostra o erro e deixa tentar de novo", async () => {
    mocks.GET.mockResolvedValue({ data: undefined, error: {} })
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    expect(await screen.findByText("Não foi possível carregar as rodadas")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})

describe("Rodadas: rodar eval", () => {
  it("clicar em 'Rodar eval' cria a rodada e ela aparece na fila", async () => {
    let criada = false
    responder(() =>
      criada
        ? listaRodadas({
            rodadas: [rodada({ id: RODADA_2, situacao: "na_fila", total_itens: null, itens_concluidos: 0, aprovados: 0, custo_usd: "0" }), rodada()],
            pode_rodar: false,
            motivo: "em_andamento",
          })
        : listaRodadas(),
    )
    mocks.POST.mockImplementation(async () => {
      criada = true
      return { data: rodada({ id: RODADA_2, situacao: "na_fila" }), response: { status: 202 } }
    })
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    await userEvent.click(await screen.findByRole("button", { name: "Rodar eval" }))
    expect(mocks.POST).toHaveBeenCalledWith("/admin/eval/rodadas")
    expect(await screen.findByText("Na fila")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Rodar eval" })).toBeDisabled()
  })

  it("botão desligado com o motivo: já há uma rodada em andamento", async () => {
    responder(() => listaRodadas({ pode_rodar: false, motivo: "em_andamento" }))
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    const botao = await screen.findByRole("button", { name: "Rodar eval" })
    expect(botao).toBeDisabled()
    expect(screen.getByText("Já há uma rodada em andamento")).toBeInTheDocument()
  })

  it("botão desligado com o motivo: limite de 3 rodadas por dia", async () => {
    responder(() => listaRodadas({ pode_rodar: false, motivo: "limite_diario", rodadas_hoje: 3 }))
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    expect(await screen.findByRole("button", { name: "Rodar eval" })).toBeDisabled()
    expect(screen.getByText("Limite de 3 rodadas por dia")).toBeInTheDocument()
  })

  it("409 do servidor: avisa o motivo e recarrega a lista", async () => {
    responder(() => listaRodadas())
    mocks.POST.mockResolvedValue({
      data: undefined,
      error: { detail: { motivo: "em_andamento", mensagem: "Já existe uma rodada na fila ou rodando." } },
      response: { status: 409 },
    })
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    await userEvent.click(await screen.findByRole("button", { name: "Rodar eval" }))
    await waitFor(() => expect(mocks.toast.erro).toHaveBeenCalledWith("Já há uma rodada em andamento", expect.anything()))
  })
})

describe("Rodadas: andamento", () => {
  it("rodada rodando mostra '12 de 45' e atualiza sozinha enquanto não termina", async () => {
    let itens = 12
    responder(() =>
      listaRodadas({
        rodadas: [rodada({ situacao: "rodando", total_itens: 45, itens_concluidos: itens, aprovados: 0, concluida_em: null })],
        pode_rodar: false,
        motivo: "em_andamento",
      }),
    )
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={20} />)
    expect(await screen.findByText("12 de 45")).toBeInTheDocument()
    expect(screen.getByRole("progressbar")).toBeInTheDocument()
    itens = 30
    expect(await screen.findByText("30 de 45")).toBeInTheDocument()
  })

  it("rodada falhou: mostra o motivo", async () => {
    responder(() =>
      listaRodadas({ rodadas: [rodada({ situacao: "falhou", motivo: "acima do teto", aprovados: 0, total_itens: 50 })] }),
    )
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    expect(await screen.findByText("Falhou")).toBeInTheDocument()
    expect(screen.getByText("acima do teto")).toBeInTheDocument()
  })
})

describe("Rodadas: exportar curadoria", () => {
  it("baixa o arquivo com o nome que o servidor mandou", async () => {
    responder(() => listaRodadas())
    const baixou: string[] = []
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() }))
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      baixou.push(this.download)
    })
    const base = mocks.GET.getMockImplementation()
    mocks.GET.mockImplementation(async (caminho: string, opcoes?: unknown) => {
      if (caminho === "/admin/eval/curadoria/exportar") {
        return {
          data: new Blob(["{}"]),
          response: new Response("{}", { headers: { "content-disposition": 'attachment; filename="curadoria-2026-12-14.json"' } }),
          opcoes,
        }
      }
      return base!(caminho)
    })
    render(<Rodadas aoAbrir={vi.fn()} intervaloMs={60_000} />)
    await userEvent.click(await screen.findByRole("button", { name: "Exportar curadoria" }))
    await waitFor(() => expect(baixou).toEqual(["curadoria-2026-12-14.json"]))
    expect(mocks.GET).toHaveBeenCalledWith("/admin/eval/curadoria/exportar", { parseAs: "blob" })
  })
})
