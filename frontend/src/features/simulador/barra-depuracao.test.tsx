import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { DETALHE_MARIA, RASTRO } from "@/features/inbox/fixtures"
import { ETAPAS } from "@/lib/etapas"

import type { Depuracao } from "./api"
import { BarraDepuracao } from "./barra-depuracao"
import { useDepuracao } from "./use-depuracao"

const LOJA = "11111111-1111-1111-1111-111111111111"

const obterDepuracao = vi.fn()
vi.mock("./api", () => ({ obterDepuracao: (...a: unknown[]) => obterDepuracao(...a) }))

const toast = { erro: vi.fn(), sucesso: vi.fn(), aviso: vi.fn(), info: vi.fn(), fechar: vi.fn() }
vi.mock("@/components/ui/toast", () => ({ useToast: () => toast }))

const [turno1, turno2] = RASTRO.turnos

function depuracao(parcial: Partial<Depuracao> = {}): Depuracao {
  return {
    lead_id: DETALHE_MARIA.card.id,
    detalhe: DETALHE_MARIA,
    estado: { etapa: "interesse_qualificado", fase: "oferta" },
    // Do mais recente ao mais antigo, como a rota devolve.
    turnos: [turno2, turno1],
    resumo: { custo_usd: "0.012300", custo_parcial: false, rodadas: 2, tokens_entrada: 1200, tokens_saida: 85 },
    ...parcial,
  }
}

/** Liga a barra ao hook como a página faz; o botão simula o SSE avisando que chegou resposta. */
function Montagem({ sessao = "s1" }: { sessao?: string | null }) {
  const d = useDepuracao(LOJA, sessao)
  return (
    <>
      <button onClick={d.sinalizarResposta}>chegou resposta</button>
      <BarraDepuracao status={d.status} dados={d.dados} onAtualizar={d.atualizar} />
    </>
  )
}

beforeEach(() => {
  obterDepuracao.mockReset()
  Object.values(toast).forEach((f) => f.mockReset())
})

describe("BarraDepuracao", () => {
  it("vazio: sem sessão ou sem lead, pede a primeira resposta", async () => {
    obterDepuracao.mockResolvedValue(depuracao({ lead_id: null, detalhe: null, estado: null, turnos: [] }))
    render(<Montagem />)
    expect(await screen.findByText("Aguardando a primeira resposta")).toBeInTheDocument()
  })

  it("mostra o resumo: custo, tokens, rodadas e a etapa do Kanban", async () => {
    obterDepuracao.mockResolvedValue(depuracao())
    render(<Montagem />)

    const resumo = await screen.findByRole("group", { name: "Resumo" })
    expect(within(resumo).getByText(/US\$\s?0,0123/)).toBeInTheDocument()
    expect(within(resumo).getByText(/1\.200 entrada · 85 saída/)).toBeInTheDocument()
    expect(within(resumo).getByText("2 rodadas")).toBeInTheDocument()
    const rotulo = ETAPAS.find((e) => e.valor === DETALHE_MARIA.card.etapa)!.rotulo
    expect(within(resumo).getByText(rotulo)).toBeInTheDocument()
  })

  it("mostra_custo_parcial", async () => {
    obterDepuracao.mockResolvedValue(
      depuracao({ resumo: { ...depuracao().resumo, custo_parcial: true } }),
    )
    render(<Montagem />)
    expect(await screen.findByText(/custo parcial/i)).toBeInTheDocument()
  })

  it("rodada_recente_aberta: a mais recente em cima e aberta, as outras recolhidas", async () => {
    obterDepuracao.mockResolvedValue(depuracao())
    render(<Montagem />)

    const rodadas = await screen.findAllByRole("article")
    expect(rodadas.map((r) => r.getAttribute("aria-label"))).toEqual(["Rodada 2", "Rodada 1"])
    expect(within(rodadas[0]).getByRole("button", { name: /Rodada 2/ })).toHaveAttribute("aria-expanded", "true")
    expect(within(rodadas[0]).getByText("Não preciso dos dados do cartão por aqui.")).toBeInTheDocument()
    expect(within(rodadas[1]).getByRole("button", { name: /Rodada 1/ })).toHaveAttribute("aria-expanded", "false")
    expect(within(rodadas[1]).queryByText("Olá! Qual capacidade você procura?")).not.toBeInTheDocument()

    await userEvent.click(within(rodadas[1]).getByRole("button", { name: /Rodada 1/ }))
    expect(within(rodadas[1]).getByText("Olá! Qual capacidade você procura?")).toBeInTheDocument()
  })

  it("sem rodadas mostra 'Sem rodadas registradas'", async () => {
    obterDepuracao.mockResolvedValue(depuracao({ turnos: [] }))
    render(<Montagem />)
    expect(await screen.findByText("Sem rodadas registradas")).toBeInTheDocument()
  })

  it("atualiza_ao_chegar_resposta: a rodada nova aparece sem recarregar a página", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      obterDepuracao.mockResolvedValueOnce(depuracao({ turnos: [turno1], resumo: { ...depuracao().resumo, rodadas: 1 } }))
      obterDepuracao.mockResolvedValue(depuracao())
      render(<Montagem />)
      await screen.findByText("1 rodada")

      await act(async () => {
        screen.getByRole("button", { name: "chegou resposta" }).click()
        await vi.advanceTimersByTimeAsync(900)
      })

      expect(await screen.findByText("2 rodadas")).toBeInTheDocument()
      expect(screen.getAllByRole("article")).toHaveLength(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it("aba Ficha: só leitura (sem resetar, sem ver rastro)", async () => {
    obterDepuracao.mockResolvedValue(depuracao())
    render(<Montagem />)
    await screen.findByRole("group", { name: "Resumo" })

    await userEvent.click(screen.getByRole("tab", { name: "Ficha" }))

    expect(await screen.findByText(/iPhone 13/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /resetar/i })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Ver rastro" })).not.toBeInTheDocument()
  })

  it("copia_estado: aba Estado mostra o JSON formatado e Copiar manda para a área de transferência", async () => {
    obterDepuracao.mockResolvedValue(depuracao())
    const usuario = userEvent.setup()
    const copiar = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue()
    render(<Montagem />)
    await screen.findByRole("group", { name: "Resumo" })

    await usuario.click(screen.getByRole("tab", { name: "Estado (JSON)" }))
    const esperado = JSON.stringify({ etapa: "interesse_qualificado", fase: "oferta" }, null, 2)
    expect(await screen.findByText((_, el) => el?.tagName === "PRE" && el.textContent === esperado)).toBeInTheDocument()

    await usuario.click(screen.getByRole("button", { name: "Copiar" }))

    await waitFor(() => expect(copiar).toHaveBeenCalledWith(esperado))
    expect(toast.sucesso).toHaveBeenCalled()
  })

  it("Copiar avisa quando a área de transferência falha", async () => {
    obterDepuracao.mockResolvedValue(depuracao())
    const usuario = userEvent.setup()
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("negado"))
    render(<Montagem />)
    await screen.findByRole("group", { name: "Resumo" })
    await usuario.click(screen.getByRole("tab", { name: "Estado (JSON)" }))

    await usuario.click(screen.getByRole("button", { name: "Copiar" }))

    await waitFor(() => expect(toast.erro).toHaveBeenCalled())
  })

  it("erro_e_tentar_de_novo", async () => {
    obterDepuracao.mockRejectedValueOnce(new Error("falhou")).mockResolvedValueOnce(depuracao())
    render(<Montagem />)

    expect(await screen.findByText("Não foi possível carregar")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))

    expect(await screen.findByRole("group", { name: "Resumo" })).toBeInTheDocument()
    expect(screen.queryByText("Não foi possível carregar")).not.toBeInTheDocument()
  })

  it("Atualizar busca de novo", async () => {
    obterDepuracao.mockResolvedValue(depuracao())
    render(<Montagem />)
    await screen.findByRole("group", { name: "Resumo" })
    expect(obterDepuracao).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole("button", { name: "Atualizar" }))

    await waitFor(() => expect(obterDepuracao).toHaveBeenCalledTimes(2))
  })
})
