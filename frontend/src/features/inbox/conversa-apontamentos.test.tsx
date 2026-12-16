import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { apiFalsa, apontamento, CONVERSA, LOJA } from "@/features/apontamentos/fixtures"

import { Conversa } from "./conversa"
import { CARD_MARIA, detalhe, mensagem } from "./fixtures"

const sessao = vi.hoisted(() => ({ podeAgir: true, vendedor: false }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
  useEhVendedor: () => sessao.vendedor,
}))
vi.mock("@/components/ui/toast", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/toast")>()),
  useToast: () => ({ erro: vi.fn(), sucesso: vi.fn(), aviso: vi.fn(), info: vi.fn(), fechar: vi.fn() }),
}))

const IA = "22222222-2222-4222-8222-222222222222"
const DETALHE = detalhe({
  card: CARD_MARIA,
  mensagens: [
    mensagem({ id: "c1", autor: "cliente", texto: "Tem iPhone 15?", conversa_id: CONVERSA }),
    mensagem({ id: IA, autor: "ia", texto: "Temos o 15 por R$ 5.000", conversa_id: CONVERSA }),
    mensagem({ id: "v1", autor: "vendedor", texto: "Posso ajudar, é o Pedro", conversa_id: CONVERSA }),
  ],
})

function montar(api = apiFalsa()) {
  render(
    <Conversa
      detalhe={DETALHE}
      status="pronto"
      vendedorAtualId={null}
      ocupado={false}
      semCanal={new Set()}
      onAssumir={vi.fn()}
      onDevolver={vi.fn()}
      onEnviar={vi.fn(async () => true)}
      onVoltar={vi.fn()}
      onVerFicha={vi.fn()}
      onRecarregar={vi.fn()}
      lojaId={LOJA}
      cliente={api.cliente}
    />,
  )
  return api
}

beforeEach(() => {
  sessao.podeAgir = true
  sessao.vendedor = false
})

describe("Conversa: apontar erro da IA", () => {
  it("só a mensagem da IA tem o botão (cliente e vendedor não)", async () => {
    montar()
    const botoes = await screen.findAllByRole("button", { name: "Apontar erro" })
    expect(botoes).toHaveLength(1)
    const balaoIa = screen.getByText("Temos o 15 por R$ 5.000").closest("[data-testid=balao]")!.parentElement!
    expect(within(balaoIa).getByRole("button", { name: "Apontar erro" })).toBe(botoes[0])
  })

  it("busca os apontamentos da conversa e aponta pelo id da mensagem", async () => {
    const api = montar()
    const user = userEvent.setup()
    await waitFor(() => expect(api.ultima("GET /apontamentos")?.busca.get("conversa_id")).toBe(CONVERSA))
    await user.click(await screen.findByRole("button", { name: "Apontar erro" }))
    const dialogo = await screen.findByRole("dialog")
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "Só temos o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(api.ultima("POST /apontamentos")?.corpo).toMatchObject({ mensagem_id: IA })
  })

  it("mostra o selo e a nota da equipe na mensagem apontada", async () => {
    montar(apiFalsa([apontamento({ mensagem_id: IA, situacao: "nao_e_erro", nota_equipe: "Preço correto." })]))
    expect(await screen.findByText("Não é erro")).toBeInTheDocument()
    expect(screen.getByText(/Preço correto\./)).toBeInTheDocument()
  })

  it("o admin geral não vê o botão", async () => {
    sessao.podeAgir = false
    const api = montar()
    await waitFor(() => expect(api.quantas("GET /apontamentos")).toBe(1))
    expect(screen.queryByRole("button", { name: "Apontar erro" })).not.toBeInTheDocument()
  })

  it("o vendedor também aponta, busca os apontamentos da conversa e vê o selo", async () => {
    sessao.vendedor = true
    const api = montar(apiFalsa([apontamento({ mensagem_id: IA, situacao: "pendente" })]))
    const user = userEvent.setup()
    await waitFor(() => expect(api.ultima("GET /apontamentos")?.busca.get("conversa_id")).toBe(CONVERSA))
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    await user.click(await screen.findByRole("button", { name: "Apontar erro" }))
    const dialogo = await screen.findByRole("dialog")
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "Só temos o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(api.ultima("POST /apontamentos")?.corpo).toMatchObject({ mensagem_id: IA }))
  })

  it("o vendedor não edita nem retira (rotas do gerente: o 403 o mandaria para o login)", async () => {
    sessao.vendedor = true
    montar(apiFalsa([apontamento({ mensagem_id: IA, situacao: "pendente" })]))
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Editar apontamento" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Retirar apontamento" })).not.toBeInTheDocument()
  })

  it("o gerente edita e retira o apontamento pendente", async () => {
    montar(apiFalsa([apontamento({ mensagem_id: IA, situacao: "pendente" })]))
    expect(await screen.findByRole("button", { name: "Editar apontamento" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retirar apontamento" })).toBeInTheDocument()
  })
})
