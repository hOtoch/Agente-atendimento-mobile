import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { DETALHE_MARIA, RASTRO } from "@/features/inbox/fixtures"
import Page from "@/app/simulador/page"

import type { Depuracao, MensagemWebchat, ServicoChat } from "./api"

const LOJA = "11111111-1111-1111-1111-111111111111"

vi.mock("@/lib/sessao", () => ({ useSessao: () => ({ lojaId: LOJA }) }))
vi.mock("@/components/ui/toast", () => ({
  useToast: () => ({ erro: vi.fn(), sucesso: vi.fn(), aviso: vi.fn(), info: vi.fn(), fechar: vi.fn() }),
}))
vi.mock("./gravador-audio", () => ({
  useGravadorAudio: () => ({ suportado: false, gravando: false, iniciar: vi.fn(), parar: vi.fn() }),
}))

const obterDepuracao = vi.fn()
let entrega: ((m: MensagemWebchat) => void) | null = null
let n = 0
const servicoFalso: ServicoChat = {
  criarSessao: vi.fn(async () => `sessao-${++n}`),
  enviarTexto: vi.fn(async () => {}),
  enviarMidia: vi.fn(async () => "http://api/x.png"),
  assinar: vi.fn((_l, _s, onMensagem) => {
    entrega = onMensagem
    return () => {}
  }),
}
vi.mock("./api", () => ({
  get servicoSimulador() {
    return servicoFalso
  },
  obterDepuracao: (...a: unknown[]) => obterDepuracao(...a),
}))

function depuracao(): Depuracao {
  return {
    lead_id: DETALHE_MARIA.card.id,
    detalhe: DETALHE_MARIA,
    estado: { fase: "oferta" },
    turnos: [RASTRO.turnos[1], RASTRO.turnos[0]],
    resumo: { custo_usd: "0.012300", custo_parcial: false, rodadas: 2, tokens_entrada: 1200, tokens_saida: 85 },
  }
}

beforeEach(() => {
  n = 0
  entrega = null
  window.sessionStorage.clear()
  obterDepuracao.mockReset()
  obterDepuracao.mockResolvedValue(depuracao())
})

describe("Simulador (página)", () => {
  it("layout_duas_colunas_sem_link: chat e barra lado a lado, sem link do avaliador", async () => {
    render(<Page />)

    expect(await screen.findByRole("heading", { name: "Cliente (simulador)" })).toBeInTheDocument()
    expect(screen.getByRole("complementary", { name: "Depuração" })).toBeInTheDocument()
    expect(screen.queryByRole("link")).not.toBeInTheDocument()
    await waitFor(() => expect(obterDepuracao).toHaveBeenCalledWith(LOJA, "sessao-1", undefined))
    expect(await screen.findByText("2 rodadas")).toBeInTheDocument()
  })

  it("uma resposta pelo SSE recarrega a barra", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      render(<Page />)
      await waitFor(() => expect(obterDepuracao).toHaveBeenCalledTimes(1))
      await act(async () => {
        entrega?.({ tipo: "texto", texto: "oi", midia_url: null, enviada_em: "2026-11-20T15:00:00Z" })
        await vi.advanceTimersByTimeAsync(900)
      })
      expect(obterDepuracao).toHaveBeenCalledTimes(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it("nova_conversa_limpa_barra: a barra esvazia e depois acompanha a sessão nova", async () => {
    render(<Page />)
    await screen.findByText("2 rodadas")

    obterDepuracao.mockResolvedValue({ ...depuracao(), lead_id: null, detalhe: null, estado: null, turnos: [] })
    await userEvent.click(screen.getByRole("button", { name: /nova conversa/i }))

    await waitFor(() => expect(obterDepuracao).toHaveBeenLastCalledWith(LOJA, "sessao-2", undefined))
    expect(await screen.findByText("Aguardando a primeira resposta")).toBeInTheDocument()
    expect(screen.queryByText("2 rodadas")).not.toBeInTheDocument()
  })

  it("gaveta_no_celular: o botão Depuração abre a barra numa gaveta com as mesmas abas", async () => {
    render(<Page />)
    await screen.findByText("2 rodadas")

    await userEvent.click(screen.getByRole("button", { name: "Depuração" }))

    const gaveta = await screen.findByRole("dialog", { name: "Depuração" })
    expect(within(gaveta).getByRole("tab", { name: "Rastro" })).toBeInTheDocument()
    expect(within(gaveta).getByRole("tab", { name: "Ficha" })).toBeInTheDocument()
    expect(within(gaveta).getByRole("tab", { name: "Estado (JSON)" })).toBeInTheDocument()
  })
})
