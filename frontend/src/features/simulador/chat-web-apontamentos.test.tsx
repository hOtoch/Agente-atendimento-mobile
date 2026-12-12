import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { apiFalsa, apontamento, CONVERSA, LOJA } from "@/features/apontamentos/fixtures"
import { mensagem } from "@/features/inbox/fixtures"
import type { MensagemLead } from "@/lib/api"

import type { MensagemWebchat, ServicoChat } from "./api"
import { ChatWeb } from "./chat-web"

const sessao = vi.hoisted(() => ({ podeAgir: true }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
}))
vi.mock("@/components/ui/toast", () => ({
  useToast: () => ({ erro: vi.fn(), sucesso: vi.fn(), aviso: vi.fn(), info: vi.fn(), fechar: vi.fn() }),
}))
vi.mock("./gravador-audio", () => ({
  useGravadorAudio: () => ({ suportado: false, gravando: false, iniciar: vi.fn(), parar: vi.fn() }),
}))

function servicoFalso() {
  let entrega: ((m: MensagemWebchat) => void) | null = null
  const servico = {
    criarSessao: vi.fn(async () => "sessao-1"),
    enviarTexto: vi.fn(async () => {}),
    enviarMidia: vi.fn(async () => "http://api/midias/x.png"),
    assinar: vi.fn((_l: string, _s: string, onMensagem: (m: MensagemWebchat) => void) => {
      entrega = onMensagem
      return vi.fn()
    }),
  } satisfies ServicoChat
  const emitir = (texto: string) =>
    act(() => entrega?.({ tipo: "texto", texto, midia_url: null, enviada_em: "2026-12-12T15:00:00Z" }))
  return { servico, emitir }
}

const IA_1 = "22222222-2222-4222-8222-222222222221"
const IA_2 = "22222222-2222-4222-8222-222222222222"

const MENSAGENS: MensagemLead[] = [
  mensagem({ id: "c1", autor: "cliente", texto: "Oi, tem iPhone 15?", conversa_id: CONVERSA }),
  mensagem({ id: IA_1, autor: "ia", texto: "Olá! Qual capacidade?", conversa_id: CONVERSA }),
  mensagem({ id: IA_2, autor: "ia", texto: "Temos o 15 por R$ 5.000", conversa_id: CONVERSA }),
]

async function montar(mensagens: MensagemLead[] | undefined, api = apiFalsa()) {
  const f = servicoFalso()
  const user = userEvent.setup()
  const { rerender } = render(<ChatWeb lojaId={LOJA} servico={f.servico} clienteApontamentos={api.cliente} />)
  await waitFor(() => expect(f.servico.assinar).toHaveBeenCalled())
  await user.type(screen.getByRole("textbox", { name: /mensagem/i }), "Oi, tem iPhone 15?{enter}")
  await f.emitir("Olá! Qual capacidade?")
  await f.emitir("Temos o 15 por R$ 5.000")
  rerender(
    <ChatWeb lojaId={LOJA} servico={f.servico} clienteApontamentos={api.cliente} mensagensDaConversa={mensagens} />,
  )
  return { f, api, user }
}

beforeEach(() => {
  window.sessionStorage.clear()
  sessao.podeAgir = true
})

describe("ChatWeb: apontar erro da IA", () => {
  it("o botão só aparece nas mensagens da IA, nunca na do cliente", async () => {
    await montar(MENSAGENS)
    const log = screen.getByRole("log")
    await waitFor(() => expect(within(log).getAllByRole("button", { name: "Apontar erro" })).toHaveLength(2))
  })

  it("sem a conversa conhecida (a primeira resposta ainda não foi gravada) não há botão", async () => {
    await montar(undefined)
    expect(screen.queryByRole("button", { name: "Apontar erro" })).not.toBeInTheDocument()
  })

  it("o admin geral não vê o botão", async () => {
    sessao.podeAgir = false
    await montar(MENSAGENS)
    expect(screen.queryByRole("button", { name: "Apontar erro" })).not.toBeInTheDocument()
  })

  it("aponta a mensagem certa (o id vem da conversa gravada) e mostra o selo nela", async () => {
    const { api, user } = await montar(MENSAGENS)
    const botoes = await screen.findAllByRole("button", { name: "Apontar erro" })
    await user.click(botoes[1])
    const dialogo = await screen.findByRole("dialog")
    expect(within(dialogo).getByText("Temos o 15 por R$ 5.000")).toBeInTheDocument()
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "Só temos o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))

    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(api.ultima("POST /apontamentos")?.corpo).toMatchObject({ mensagem_id: IA_2, correcao: "Só temos o 14" })
  })

  it("carrega os apontamentos da conversa e põe o selo na mensagem certa", async () => {
    const api = apiFalsa([
      apontamento({ mensagem_id: IA_1, nota_equipe: "Estamos olhando." }),
    ])
    await montar(MENSAGENS, api)
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(api.ultima("GET /apontamentos")?.busca.get("conversa_id")).toBe(CONVERSA)
    // as duas respostas da IA continuam apontáveis (o PRD aceita dois apontamentos da mesma mensagem)
    expect(screen.getAllByRole("button", { name: "Apontar erro" })).toHaveLength(2)
  })

  it("se o texto gravado não bate com o do chat, não arrisca apontar a mensagem errada", async () => {
    const trocadas = [MENSAGENS[0], { ...MENSAGENS[1], texto: "Outra coisa" }, MENSAGENS[2]]
    await montar(trocadas)
    const log = screen.getByRole("log")
    await waitFor(() => expect(within(log).getAllByRole("button", { name: "Apontar erro" })).toHaveLength(1))
  })
})
