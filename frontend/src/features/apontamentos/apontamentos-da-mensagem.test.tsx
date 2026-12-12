import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApontamentosDaMensagem } from "./apontamentos-da-mensagem"
import { apiFalsa, apontamento, CONVERSA, LOJA, MENSAGEM_IA } from "./fixtures"
import { useApontamentos } from "./use-apontamentos"

const toast = vi.hoisted(() => ({ erro: vi.fn(), aviso: vi.fn(), sucesso: vi.fn(), info: vi.fn(), fechar: vi.fn() }))
const sessao = vi.hoisted(() => ({ podeAgir: true }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
}))
vi.mock("@/components/ui/toast", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/toast")>()),
  useToast: () => toast,
}))

function Harness({ api }: { api: ReturnType<typeof apiFalsa> }) {
  const controle = useApontamentos(LOJA, CONVERSA, api.cliente)
  return (
    <ApontamentosDaMensagem
      controle={controle}
      mensagemId={MENSAGEM_IA}
      texto="Temos o iPhone 15 por R$ 5.000"
    />
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  sessao.podeAgir = true
})

describe("botão Apontar erro", () => {
  it("aparece na mensagem da IA para o login da loja", async () => {
    render(<Harness api={apiFalsa()} />)
    expect(await screen.findByRole("button", { name: "Apontar erro" })).toBeInTheDocument()
  })

  it("não aparece para o admin geral (ele cria a regra direto)", async () => {
    sessao.podeAgir = false
    const api = apiFalsa()
    render(<Harness api={api} />)
    await waitFor(() => expect(api.quantas("GET /apontamentos")).toBe(1))
    expect(screen.queryByRole("button", { name: "Apontar erro" })).not.toBeInTheDocument()
  })
})

describe("formulário", () => {
  async function abrir() {
    const api = apiFalsa()
    const user = userEvent.setup()
    render(<Harness api={api} />)
    await user.click(await screen.findByRole("button", { name: "Apontar erro" }))
    return { api, user, dialogo: await screen.findByRole("dialog") }
  }

  it("mostra a mensagem da IA, a resposta certa obrigatória e o motivo opcional com contador", async () => {
    const { dialogo } = await abrir()
    expect(within(dialogo).getByText("Temos o iPhone 15 por R$ 5.000")).toBeInTheDocument()
    expect(within(dialogo).getByLabelText("Resposta certa")).toBeInTheDocument()
    expect(within(dialogo).getByLabelText("Por que está errada? (opcional)")).toBeInTheDocument()
    expect(within(dialogo).getByText("0/2000")).toBeInTheDocument()
    expect(within(dialogo).getByText("0/1000")).toBeInTheDocument()
  })

  it("o contador acompanha o que se digita e o campo respeita os limites", async () => {
    const { user, dialogo } = await abrir()
    const certa = within(dialogo).getByLabelText("Resposta certa")
    await user.type(certa, "Só o 14")
    expect(within(dialogo).getByText("7/2000")).toBeInTheDocument()
    expect(certa).toHaveAttribute("maxlength", "2000")
    expect(within(dialogo).getByLabelText("Por que está errada? (opcional)")).toHaveAttribute("maxlength", "1000")
  })

  it("resposta certa vazia não envia e avisa", async () => {
    const { api, user, dialogo } = await abrir()
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "   ")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))
    expect(await within(dialogo).findByText("Escreva a resposta certa")).toBeInTheDocument()
    expect(api.quantas("POST /apontamentos")).toBe(0)
  })

  it("envia, fecha e mostra o selo 'Apontado · em análise' na mensagem", async () => {
    const { api, user, dialogo } = await abrir()
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "Não temos o 15, só o 14")
    await user.type(within(dialogo).getByLabelText("Por que está errada? (opcional)"), "Sem estoque")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))

    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(api.ultima("POST /apontamentos")?.corpo).toEqual({
      mensagem_id: MENSAGEM_IA,
      correcao: "Não temos o 15, só o 14",
      motivo: "Sem estoque",
    })
    expect(toast.sucesso).toHaveBeenCalled()
  })

  it("sem motivo, manda motivo nulo", async () => {
    const { api, user, dialogo } = await abrir()
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "Só o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))
    await screen.findByText("Apontado · em análise")
    expect(api.ultima("POST /apontamentos")?.corpo).toMatchObject({ motivo: null })
  })

  it("422 do servidor aparece no campo apontado pelo caminho", async () => {
    const { api, user, dialogo } = await abrir()
    api.forcar("POST /apontamentos", 422, { erros: [{ caminho: "correcao", mensagem: "A resposta certa passou do limite." }] })
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "x")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))
    expect(await within(dialogo).findByText("A resposta certa passou do limite.")).toBeInTheDocument()
    expect(screen.getByRole("dialog")).toBeInTheDocument()
  })

  it("erro sem campo (rede, 404) vira aviso e mantém o texto digitado", async () => {
    const { api, user, dialogo } = await abrir()
    api.forcar("POST /apontamentos", 404, { erros: [{ caminho: "mensagem_id", mensagem: "Mensagem não encontrada." }] })
    await user.type(within(dialogo).getByLabelText("Resposta certa"), "Só o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(toast.erro).toHaveBeenCalled())
    expect(within(screen.getByRole("dialog")).getByLabelText("Resposta certa")).toHaveValue("Só o 14")
  })
})

describe("selo e decisão da equipe", () => {
  it("pendente: mostra a resposta certa, com Editar e Retirar", async () => {
    const api = apiFalsa([apontamento()])
    render(<Harness api={api} />)
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(screen.getByText(/Não temos o 15 em estoque, só o 14/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Editar apontamento" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retirar apontamento" })).toBeInTheDocument()
  })

  it.each([
    ["virou_regra", "Virou regra"],
    ["nao_e_erro", "Não é erro"],
    ["resolvido", "Já resolvido"],
  ] as const)("decidido como %s: selo '%s', nota da equipe e só leitura", async (situacao, rotulo) => {
    const api = apiFalsa([apontamento({ situacao, nota_equipe: "Já cobrimos isso no estoque." })])
    render(<Harness api={api} />)
    expect(await screen.findByText(rotulo)).toBeInTheDocument()
    expect(screen.getByText(/Já cobrimos isso no estoque\./)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Editar apontamento" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Retirar apontamento" })).not.toBeInTheDocument()
  })

  it("decidido: pode apontar de novo a mesma mensagem", async () => {
    const api = apiFalsa([apontamento({ situacao: "nao_e_erro" })])
    render(<Harness api={api} />)
    expect(await screen.findByRole("button", { name: "Apontar erro" })).toBeInTheDocument()
  })

  it("o admin vê o selo, mas sem Editar nem Retirar", async () => {
    sessao.podeAgir = false
    render(<Harness api={apiFalsa([apontamento()])} />)
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Editar apontamento" })).not.toBeInTheDocument()
  })
})

describe("editar e retirar (só pendente)", () => {
  it("Editar abre o formulário com os valores atuais e troca a resposta certa", async () => {
    const api = apiFalsa([apontamento({ motivo: "Sem estoque" })])
    const user = userEvent.setup()
    render(<Harness api={api} />)
    await user.click(await screen.findByRole("button", { name: "Editar apontamento" }))
    const dialogo = await screen.findByRole("dialog")
    const certa = within(dialogo).getByLabelText("Resposta certa")
    expect(certa).toHaveValue("Não temos o 15 em estoque, só o 14")
    expect(within(dialogo).getByLabelText("Por que está errada? (opcional)")).toHaveValue("Sem estoque")
    await user.clear(certa)
    await user.type(certa, "Só temos o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/Só temos o 14/)).toBeInTheDocument()
    expect(api.ultima(`PATCH /apontamentos/${api.itens[0].id}`)?.corpo).toEqual({
      correcao: "Só temos o 14",
      motivo: "Sem estoque",
    })
  })

  // Revisão do PR #468 (2026-12-12): com um apontamento pendente de outro vendedor, o botão
  // sumia e o segundo vendedor não conseguia apontar. O PRD 033 aceita dois apontamentos da
  // mesma mensagem.
  it("com um apontamento pendente na mensagem, ainda dá para apontar de novo", async () => {
    const api = apiFalsa([apontamento()])
    render(<Harness api={api} />)
    expect(await screen.findByText("Apontado · em análise")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Apontar erro" })).toBeInTheDocument()
  })

  it("Retirar apaga o apontamento e mantém o botão Apontar erro", async () => {
    const api = apiFalsa([apontamento()])
    const user = userEvent.setup()
    render(<Harness api={api} />)
    await user.click(await screen.findByRole("button", { name: "Retirar apontamento" }))
    expect(await screen.findByRole("button", { name: "Apontar erro" })).toBeInTheDocument()
    expect(screen.queryByText("Apontado · em análise")).not.toBeInTheDocument()
    expect(api.itens).toHaveLength(0)
  })

  it("se a equipe decidiu antes do clique (409), avisa e passa a mostrar a decisão", async () => {
    const original = apontamento()
    const api = apiFalsa([original])
    const user = userEvent.setup()
    render(<Harness api={api} />)
    const retirar = await screen.findByRole("button", { name: "Retirar apontamento" })
    api.itens[0].situacao = "nao_e_erro"
    api.forcar(`DELETE /apontamentos/${original.id}`, 409, {
      erros: [{ caminho: "apontamento_id", mensagem: "A equipe já decidiu." }],
      codigo: "apontamento_travado",
    })
    await user.click(retirar)
    await waitFor(() => expect(toast.aviso).toHaveBeenCalled())
    expect(await screen.findByText("Não é erro")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Retirar apontamento" })).not.toBeInTheDocument()
  })
})
