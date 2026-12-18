import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { OrigemDasTaxas } from "./origem-taxas"
import type { Cliente } from "./grades"

const LOJA = "00000000-0000-4000-8000-00000000de30"

type RespostaPost = { data?: unknown; error?: unknown; response: { ok: boolean; status: number } }

function montar(
  props: Partial<Parameters<typeof OrigemDasTaxas>[0]> = {},
  resposta?: RespostaPost | Error,
) {
  const POST = vi.fn(async () => {
    if (resposta instanceof Error) throw resposta
    return resposta ?? { data: { status: "aplicado", avisos: [], taxas: {} }, response: { ok: true, status: 200 } }
  })
  const aoPuxar = vi.fn()
  render(
    <OrigemDasTaxas
      origem="planilha"
      sincronizadasEm={null}
      erpConectado
      avisos={[]}
      cliente={{ POST } as unknown as Cliente}
      lojaId={LOJA}
      aoPuxar={aoPuxar}
      {...props}
    />,
  )
  return { POST, aoPuxar }
}

const BOTAO = { name: "Puxar taxas do ERP agora" }

describe("OrigemDasTaxas", () => {
  it("mostra taxas do ERP com a data", () => {
    montar({ origem: "erp", sincronizadasEm: "2026-12-15T13:30:00Z" })
    expect(screen.getByText("Taxas do ERP")).toBeInTheDocument()
    expect(screen.getByText(/Atualizadas em 15\/12\/2026/)).toBeInTheDocument()
  })

  it("mostra taxas digitadas pela loja", () => {
    montar({ origem: "planilha" })
    expect(screen.getByText("Taxas digitadas pela loja")).toBeInTheDocument()
    expect(screen.queryByText("Taxas do ERP")).not.toBeInTheDocument()
    expect(screen.queryByText(/Atualizadas em/)).not.toBeInTheDocument()
  })

  it("mostra os avisos nos dois casos", () => {
    montar({ origem: "erp", avisos: ["O ERP não tem taxa de débito."] })
    expect(screen.getByText("O ERP não tem taxa de débito.")).toBeInTheDocument()
  })

  it("sem erp_conectado não mostra o botão", () => {
    montar({ erpConectado: false })
    expect(screen.queryByRole("button", { name: BOTAO.name })).not.toBeInTheDocument()
  })

  it("com taxas da loja pede confirmação e puxa", async () => {
    const user = userEvent.setup()
    const { POST, aoPuxar } = montar({ origem: "planilha" })
    await user.click(screen.getByRole("button", BOTAO))
    expect(screen.getByText("Trocar pelas taxas do ERP?")).toBeInTheDocument()
    expect(screen.getByText("As taxas da grade serão trocadas pelas do ERP.")).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()

    await user.click(screen.getByRole("button", { name: "Trocar pelas do ERP" }))
    expect(await screen.findByText("Taxas atualizadas do ERP")).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith("/lojas/{loja_id}/config/taxas/puxar-erp", {
      params: { path: { loja_id: LOJA } },
    })
    expect(aoPuxar).toHaveBeenCalledTimes(1)
  })

  it("cancelar a confirmação não chama a rota", async () => {
    const user = userEvent.setup()
    const { POST } = montar({ origem: "planilha" })
    await user.click(screen.getByRole("button", BOTAO))
    await user.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(screen.queryByText("Trocar pelas taxas do ERP?")).not.toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it("com taxas do ERP puxa direto, sem confirmação", async () => {
    const user = userEvent.setup()
    const { POST } = montar({ origem: "erp", sincronizadasEm: "2026-12-15T13:30:00Z" })
    await user.click(screen.getByRole("button", BOTAO))
    expect(screen.queryByText("Trocar pelas taxas do ERP?")).not.toBeInTheDocument()
    expect(await screen.findByText("Taxas atualizadas do ERP")).toBeInTheDocument()
    expect(POST).toHaveBeenCalledTimes(1)
  })

  it("desabilita o botão enquanto puxa", async () => {
    const user = userEvent.setup()
    let liberar: (r: RespostaPost) => void = () => {}
    const POST = vi.fn(() => new Promise<RespostaPost>((resolve) => (liberar = resolve)))
    render(
      <OrigemDasTaxas
        origem="erp"
        sincronizadasEm={null}
        erpConectado
        avisos={[]}
        cliente={{ POST } as unknown as Cliente}
        lojaId={LOJA}
        aoPuxar={() => {}}
      />,
    )
    await user.click(screen.getByRole("button", BOTAO))
    await waitFor(() => expect(screen.getByRole("button", { name: /puxando/i })).toBeDisabled())
    liberar({ data: { status: "aplicado", avisos: [], taxas: {} }, response: { ok: true, status: 200 } })
    expect(await screen.findByRole("button", BOTAO)).toBeEnabled()
  })

  it("sem_taxas mostra o aviso e recarrega a grade (ela volta a ser editável)", async () => {
    const user = userEvent.setup()
    const { aoPuxar } = montar(
      { origem: "erp" },
      { data: { status: "sem_taxas", avisos: [], taxas: {} }, response: { ok: true, status: 200 } },
    )
    await user.click(screen.getByRole("button", BOTAO))
    expect(
      await screen.findByText("O ERP não tem taxas de cartão cadastradas; vale a grade"),
    ).toBeInTheDocument()
    expect(aoPuxar).toHaveBeenCalledTimes(1)
  })

  it("erro mostra o motivo", async () => {
    const user = userEvent.setup()
    const { aoPuxar } = montar(
      { origem: "erp" },
      {
        data: { status: "erro", avisos: ["Chave recusada pelo ERP."], taxas: {} },
        response: { ok: true, status: 200 },
      },
    )
    await user.click(screen.getByRole("button", BOTAO))
    const alerta = await screen.findByRole("alert")
    expect(alerta).toHaveTextContent("Não foi possível puxar as taxas do ERP")
    expect(alerta).toHaveTextContent("Chave recusada pelo ERP.")
    expect(aoPuxar).not.toHaveBeenCalled()
  })

  it("409 mostra a mensagem da API", async () => {
    const user = userEvent.setup()
    const mensagem = "Cole a chave do ERP antes de puxar as taxas."
    montar(
      { origem: "erp" },
      {
        error: { codigo: "sem_chave", mensagem, erros: [{ caminho: "chave", mensagem }] },
        response: { ok: false, status: 409 },
      },
    )
    await user.click(screen.getByRole("button", BOTAO))
    expect(await screen.findByRole("alert")).toHaveTextContent(mensagem)
  })

  it("falha de rede mostra uma mensagem e libera o botão", async () => {
    const user = userEvent.setup()
    montar({ origem: "erp" }, new Error("rede"))
    await user.click(screen.getByRole("button", BOTAO))
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível puxar as taxas do ERP")
    expect(screen.getByRole("button", BOTAO)).toBeEnabled()
  })
})
