import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { Toaster, toast } from "@/components/ui/toast"
import { criarCliente } from "@/lib/api"

import { IaLoja } from "./ia-loja"

const LOJA = "00000000-0000-4000-8000-00000000de30"

type Estado = { situacao: string; pausada: boolean }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

const corpoIa = ({ situacao, pausada }: Estado) => ({ situacao, pausada, ligada: situacao === "liberado" && !pausada })

function montar(inicial: Estado, opcoes: { falharPut?: boolean } = {}) {
  const puts: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    if (new URL(req.url).pathname !== `/lojas/${LOJA}/ia`) return json({ erros: [] }, 404)
    if (req.method === "PUT") {
      const corpo = (await req.json()) as { pausada: boolean }
      puts.push(corpo)
      if (opcoes.falharPut) return json({ erros: [] }, 500)
      return json(corpoIa({ ...inicial, pausada: corpo.pausada }))
    }
    return json(corpoIa(inicial))
  })
  const cliente = criarCliente("http://api.local", fetchFalso)
  render(
    <>
      <IaLoja lojaId={LOJA} cliente={cliente} />
      <Toaster />
    </>,
  )
  return { puts }
}

const interruptor = () => screen.findByRole("switch", { name: "IA atendendo" })

afterEach(() => toast.fechar())

describe("IaLoja (interruptor da IA em Ajustes)", () => {
  it("loja liberada e ligada: o interruptor aparece marcado", async () => {
    montar({ situacao: "liberado", pausada: false })
    expect(await interruptor()).toBeChecked()
    expect(screen.getByText("Ligado")).toBeInTheDocument()
  })

  it("desligar abre a confirmação; confirmar salva pausada=true e avisa", async () => {
    const { puts } = montar({ situacao: "liberado", pausada: false })
    await userEvent.click(await interruptor())

    expect(await screen.findByText("Desligar a IA?")).toBeInTheDocument()
    expect(screen.getByText("Os clientes ficam sem resposta automática até você religar.")).toBeInTheDocument()
    expect(puts).toHaveLength(0)

    await userEvent.click(screen.getByRole("button", { name: "Desligar" }))
    await waitFor(() => expect(puts).toEqual([{ pausada: true }]))
    expect(await screen.findByText("IA desligada.")).toBeInTheDocument()
    expect(await interruptor()).not.toBeChecked()
    expect(screen.queryByText("Desligar a IA?")).not.toBeInTheDocument()
  })

  it("desligar e cancelar não salva nada", async () => {
    const { puts } = montar({ situacao: "liberado", pausada: false })
    await userEvent.click(await interruptor())
    await userEvent.click(await screen.findByRole("button", { name: "Cancelar" }))

    expect(screen.queryByText("Desligar a IA?")).not.toBeInTheDocument()
    expect(puts).toHaveLength(0)
    expect(await interruptor()).toBeChecked()
  })

  it("loja desligada: ligar salva pausada=false sem confirmação", async () => {
    const { puts } = montar({ situacao: "liberado", pausada: true })
    const chave = await interruptor()
    expect(chave).not.toBeChecked()

    await userEvent.click(chave)
    await waitFor(() => expect(puts).toEqual([{ pausada: false }]))
    expect(screen.queryByText("Desligar a IA?")).not.toBeInTheDocument()
    expect(await screen.findByText("IA ligada.")).toBeInTheDocument()
    expect(await interruptor()).toBeChecked()
  })

  it("falha no PUT: o interruptor volta ao estado anterior e mostra o erro", async () => {
    const { puts } = montar({ situacao: "liberado", pausada: false }, { falharPut: true })
    await userEvent.click(await interruptor())
    await userEvent.click(await screen.findByRole("button", { name: "Desligar" }))

    await waitFor(() => expect(puts).toHaveLength(1))
    expect(await screen.findByText("Não foi possível salvar. Tente de novo.")).toBeInTheDocument()
    expect(await interruptor()).toBeChecked()
  })

  it("loja suspensa: interruptor travado com 'Suspensa pela equipe'", async () => {
    montar({ situacao: "suspenso", pausada: false })
    expect(await interruptor()).toHaveAttribute("aria-disabled", "true")
    expect(screen.getByText("Suspensa pela equipe")).toBeInTheDocument()
  })

  it.each(["aguardando_onboarding", "aguardando_liberacao"])(
    "loja %s: interruptor travado com 'Aguardando liberação da equipe'",
    async (situacao) => {
      montar({ situacao, pausada: false })
      expect(await interruptor()).toHaveAttribute("aria-disabled", "true")
      expect(screen.getByText("Aguardando liberação da equipe")).toBeInTheDocument()
    },
  )
})
