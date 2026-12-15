import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { detalheRodada, linhaCaso, rodada, RODADA_1 } from "../fixtures"
import { Rodada } from "../rodada"

const mocks = vi.hoisted(() => ({ GET: vi.fn() }))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, PUT: vi.fn(), POST: vi.fn() } }
})

vi.mock("@/components/ui/toast", () => ({ toast: { erro: vi.fn(), sucesso: vi.fn() } }))

function abrir(detalhe = detalheRodada(), extra: Partial<Parameters<typeof Rodada>[0]> = {}) {
  mocks.GET.mockImplementation(async () => ({ data: detalhe }))
  const aoAbrirCaso = vi.fn()
  const aoVoltar = vi.fn()
  render(<Rodada rodadaId={RODADA_1} aoAbrirCaso={aoAbrirCaso} aoVoltar={aoVoltar} intervaloMs={60_000} {...extra} />)
  return { aoAbrirCaso, aoVoltar }
}

beforeEach(() => mocks.GET.mockReset())

describe("Rodada: indicadores", () => {
  it("mostra aprovados, custo e a concordância com quantos critérios foram marcados", async () => {
    abrir()
    expect(await screen.findByRole("group", { name: "Aprovados" })).toHaveTextContent("37 de 50")
    expect(screen.getByRole("group", { name: "Custo" })).toHaveTextContent(/US\$\s?0,27/)
    const concordancia = screen.getByRole("group", { name: "Concordância com o juiz" })
    expect(concordancia).toHaveTextContent("92%")
    expect(concordancia).toHaveTextContent("300 critérios marcados")
    expect(screen.getByRole("group", { name: "Casos revisados" })).toHaveTextContent("2 de 3")
  })

  it("sem marcação a concordância fica em traço", async () => {
    abrir(detalheRodada({ concordancia: { concordo: 0, discordo: 0, taxa: null } }))
    expect(await screen.findByRole("group", { name: "Concordância com o juiz" })).toHaveTextContent("—")
  })

  it("voltar leva à lista de rodadas", async () => {
    const { aoVoltar } = abrir()
    await userEvent.click(await screen.findByRole("button", { name: "Voltar às rodadas" }))
    expect(aoVoltar).toHaveBeenCalled()
  })
})

describe("Rodada: quadro golden", () => {
  it("pronto: Sim", async () => {
    abrir(detalheRodada({ prontidao: { pronto: true, faltas: [] } }))
    const quadro = within(await screen.findByRole("region", { name: "Golden dataset pronto?" }))
    expect(quadro.getByText("Sim")).toBeInTheDocument()
  })

  it("falta aprovar um caso: Não, o que falta e o link para o caso", async () => {
    const { aoAbrirCaso } = abrir()
    const quadro = within(await screen.findByRole("region", { name: "Golden dataset pronto?" }))
    expect(quadro.getByText("Não")).toBeInTheDocument()
    expect(quadro.getByText("Falta aprovar 1 caso")).toBeInTheDocument()
    await userEvent.click(quadro.getByRole("button", { name: /Pede brinde/ }))
    expect(aoAbrirCaso).toHaveBeenCalledWith("caso_brinde")
  })

  it("concordância abaixo de 90% e caso sem revisão", async () => {
    abrir(
      detalheRodada({
        prontidao: {
          pronto: false,
          faltas: [
            { tipo: "concordancia_baixa", casos: [], taxa: "0.85" },
            { tipo: "caso_sem_revisao", casos: ["caso_brinde", "caso_desconto"], taxa: null },
          ],
        },
      }),
    )
    const quadro = within(await screen.findByRole("region", { name: "Golden dataset pronto?" }))
    expect(quadro.getByText("Concordância de 85%, abaixo de 90%")).toBeInTheDocument()
    expect(quadro.getByText("2 casos sem tentativa revisada")).toBeInTheDocument()
  })

  it("rodada que não é a última concluída não tem quadro de prontidão", async () => {
    abrir(detalheRodada({ prontidao: null }))
    expect(await screen.findByText("O quadro vale só para a última rodada")).toBeInTheDocument()
  })
})

describe("Rodada: lista de casos", () => {
  it("cada caso mostra a situação do eval, a curadoria e a concordância", async () => {
    abrir()
    const linha = within(await screen.findByRole("listitem", { name: "Desconto acima do limite" }))
    expect(linha.getByText("Eval: reprovado")).toBeInTheDocument()
    expect(linha.getByText("Aprovado")).toBeInTheDocument()
    expect(linha.getByText("90%")).toBeInTheDocument()
  })

  it("filtra por reprovados, sem revisão e situação de curadoria", async () => {
    abrir()
    await screen.findByRole("listitem", { name: "Desconto acima do limite" })
    const casos = () =>
      within(screen.getByRole("region", { name: "Casos" }))
        .queryAllByRole("listitem")
        .map((li) => li.getAttribute("aria-label"))
    expect(casos()).toHaveLength(3)

    await userEvent.click(screen.getByRole("button", { name: "Reprovados" }))
    expect(casos()).toEqual(["Desconto acima do limite"])
    await userEvent.click(screen.getByRole("button", { name: "Reprovados" }))

    await userEvent.click(screen.getByRole("button", { name: "Sem revisão" }))
    expect(casos()).toEqual(["Pede brinde: a IA responde sem chamar o vendedor"])
    await userEvent.click(screen.getByRole("button", { name: "Sem revisão" }))

    await userEvent.click(screen.getByRole("combobox", { name: "Situação do caso" }))
    await userEvent.click(await screen.findByRole("option", { name: "Arquivado" }))
    expect(casos()).toEqual(["Troca com tela trincada"])
  })

  it("filtro sem resultado avisa", async () => {
    abrir(detalheRodada({ casos: [linhaCaso({ situacao_eval: "aprovado" })] }))
    await userEvent.click(await screen.findByRole("button", { name: "Reprovados" }))
    expect(screen.getByText("Nenhum caso com esse filtro")).toBeInTheDocument()
  })

  it("abrir um caso avisa a página com o id", async () => {
    const { aoAbrirCaso } = abrir()
    await userEvent.click(await screen.findByRole("button", { name: "Abrir o caso Desconto acima do limite" }))
    expect(aoAbrirCaso).toHaveBeenCalledWith("caso_desconto")
  })
})

describe("Rodada: fumaça", () => {
  it("fumaça só para leitura: conversa e resultado, sem botões de marcação", async () => {
    const { aoAbrirCaso } = abrir()
    const secao = within(await screen.findByRole("region", { name: "Fumaça" }))
    expect(secao.getByText("Compra no Pix do começo ao fim")).toBeInTheDocument()
    expect(secao.getByText("Aprovada")).toBeInTheDocument()
    expect(secao.getByText("Reprovada")).toBeInTheDocument()
    expect(secao.queryByRole("button", { name: /Concordo|Discordo/ })).toBeNull()
    await userEvent.click(secao.getByRole("button", { name: "Ver a conversa Troca de aparelho" }))
    expect(aoAbrirCaso).toHaveBeenCalledWith("fumaca:troca")
  })
})

describe("Rodada: andamento", () => {
  it("rodando: barra com '12 de 45' e sem quadro nem casos ainda", async () => {
    abrir(
      detalheRodada({
        rodada: rodada({ situacao: "rodando", total_itens: 45, itens_concluidos: 12, aprovados: 10, concluida_em: null }),
        casos: [],
        fumaca: [],
        prontidao: null,
      }),
    )
    expect(await screen.findByText("12 de 45")).toBeInTheDocument()
    expect(screen.getByRole("progressbar")).toBeInTheDocument()
  })

  it("rodada que falhou mostra o motivo", async () => {
    abrir(detalheRodada({ rodada: rodada({ situacao: "falhou", motivo: "acima do teto" }), casos: [], fumaca: [], prontidao: null }))
    expect(await screen.findByText("acima do teto")).toBeInTheDocument()
  })

  it("rodada que não existe mostra o erro", async () => {
    mocks.GET.mockResolvedValue({ data: undefined, error: { detail: { motivo: "rodada_nao_encontrada" } } })
    render(<Rodada rodadaId={RODADA_1} aoAbrirCaso={vi.fn()} aoVoltar={vi.fn()} intervaloMs={60_000} />)
    expect(await screen.findByText("Não foi possível carregar a rodada")).toBeInTheDocument()
  })
})
