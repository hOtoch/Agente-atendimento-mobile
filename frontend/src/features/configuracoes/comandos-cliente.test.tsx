import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { Toaster } from "@/components/ui/toast"
import { criarCliente } from "@/lib/api"

import { ComandosPainel } from "./comandos-cliente"

const LOJA = "00000000-0000-4000-8000-00000000de30"

const PERFIL = {
  nome_exibicao: "Loja Teste",
  tom_de_voz: "simpático",
  endereco: "Rua A, 1",
  horarios: { "Segunda a sexta": "9h às 18h" },
  whatsapp_contato: "5511999990000",
  responder_em_audio: true,
  entrega_motoboy: false,
  comandos_cliente_ativos: true,
}

function clienteFalso(perfil: Record<string, unknown> | null = PERFIL, statusPut = 200) {
  const puts: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const cabecalho = { "Content-Type": "application/json" }
    if (req.method === "PUT") {
      const corpo = await req.json()
      puts.push(corpo)
      return new Response(JSON.stringify(corpo), { status: statusPut, headers: cabecalho })
    }
    return new Response(JSON.stringify(perfil), { headers: cabecalho })
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), puts }
}

function montar(api: ReturnType<typeof clienteFalso>, onSalvo?: () => void) {
  render(
    <>
      <ComandosPainel cliente={api.cliente} lojaId={LOJA} onSalvo={onSalvo} />
      <Toaster />
    </>,
  )
}

describe("ComandosPainel", () => {
  it("mostra a etiqueta Só para testes, sem título próprio, e a caixa ligada", async () => {
    montar(clienteFalso())
    const caixa = await screen.findByRole("checkbox", { name: /\/reset e \/ia/i })
    expect(caixa).toBeChecked()
    expect(screen.getByText("Só para testes")).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Comandos do cliente" })).not.toBeInTheDocument()
    expect(screen.queryByText("Deixa o cliente digitar /reset e /ia na conversa.")).not.toBeInTheDocument()
  })

  it("desliga salvando o perfil inteiro, avisa e chama onSalvo", async () => {
    const api = clienteFalso()
    const onSalvo = vi.fn()
    montar(api, onSalvo)
    const caixa = await screen.findByRole("checkbox", { name: /\/reset e \/ia/i })
    await userEvent.click(caixa)
    await waitFor(() => expect(api.puts).toHaveLength(1))
    expect(api.puts[0]).toEqual({ ...PERFIL, comandos_cliente_ativos: false })
    expect(await screen.findByText("Comandos do cliente desligados.")).toBeInTheDocument()
    expect(caixa).not.toBeChecked()
    expect(onSalvo).toHaveBeenCalledTimes(1)
  })

  it("não chama onSalvo quando o servidor recusa", async () => {
    const api = clienteFalso(PERFIL, 500)
    const onSalvo = vi.fn()
    montar(api, onSalvo)
    await userEvent.click(await screen.findByRole("checkbox", { name: /\/reset e \/ia/i }))
    expect(await screen.findByText("Não foi possível salvar. Tente de novo.")).toBeInTheDocument()
    expect(onSalvo).not.toHaveBeenCalled()
  })

  it("sem perfil gravado a opção fica bloqueada", async () => {
    const api = clienteFalso(null)
    montar(api)
    expect(await screen.findByRole("checkbox", { name: /\/reset e \/ia/i })).toBeDisabled()
    expect(api.puts).toHaveLength(0)
  })

  it("avisa quando não consegue carregar", async () => {
    const fetchFalso = vi.fn(async () => new Response("{}", { status: 500 }))
    render(<ComandosPainel cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar esta opção.")
  })
})
