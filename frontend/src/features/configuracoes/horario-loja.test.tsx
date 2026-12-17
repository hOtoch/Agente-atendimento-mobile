import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { Toaster, toast } from "@/components/ui/toast"
import { criarCliente } from "@/lib/api"

import { HorarioLojaPainel } from "./horario-loja-painel"

const mocks = vi.hoisted(() => ({ podeAgir: true }))
vi.mock("@/lib/sessao", () => ({ usePodeAgir: () => mocks.podeAgir }))

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/horario-loja`

const NOMES = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]

const EXEMPLO = [
  ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
  { aberto: true, inicio: "09:00", fim: "13:00" },
  { aberto: false, inicio: null, fim: null },
]

const NAO_CADASTRADO = { cadastrado: false, dias: EXEMPLO, observacao: "", texto_antigo: null }
const CADASTRADO = { cadastrado: true, dias: EXEMPLO, observacao: "Feriados: fechado", texto_antigo: null }

type Resposta = { status?: number; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function montar(get: Resposta, put?: (corpo: unknown) => Resposta, onSalvo?: () => void) {
  const puts: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    if (new URL(req.url).pathname !== ROTA) return json({ erros: [] }, 404)
    if (req.method === "GET") return json(get.corpo, get.status ?? 200)
    const corpo = await req.json()
    puts.push(corpo)
    const r: Resposta = put ? put(corpo) : { corpo: { cadastrado: true, texto_antigo: null, ...corpo } }
    return json(r.corpo, r.status ?? 200)
  })
  render(
    <>
      <HorarioLojaPainel cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} onSalvo={onSalvo} />
      <Toaster />
    </>,
  )
  return { puts }
}

const fim = (i: number) => screen.getByLabelText(`${NOMES[i]}: fim`)
const chave = (i: number) => screen.getByRole("switch", { name: `${NOMES[i]} aberto` })

beforeEach(() => {
  mocks.podeAgir = true
})
afterEach(() => toast.fechar())

describe("HorarioLojaPainel", () => {
  it("mostra a grade e a observação como vieram", async () => {
    montar({ corpo: CADASTRADO })
    expect(await screen.findByLabelText("Segunda-feira: início")).toHaveValue("09:00")
    expect(fim(5)).toHaveValue("13:00")
    expect(chave(6)).not.toBeChecked()
    expect(screen.getByRole("textbox", { name: "Observação" })).toHaveValue("Feriados: fechado")
    expect(screen.queryByText(/Não conseguimos ler o horário antigo/)).not.toBeInTheDocument()
  })

  it("salva a grade completa e a observação, avisa e chama onSalvo", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    const { puts } = montar({ corpo: NAO_CADASTRADO }, undefined, onSalvo)
    await screen.findByLabelText("Segunda-feira: início")
    await user.type(screen.getByRole("textbox", { name: "Observação" }), "Feriados: fechado")
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({
      dias: [
        ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
        { aberto: true, inicio: "09:00", fim: "13:00" },
        { aberto: false, inicio: null, fim: null },
      ],
      observacao: "Feriados: fechado",
    })
    expect(await screen.findByText("Horário da loja: salvo.")).toBeInTheDocument()
    expect(onSalvo).toHaveBeenCalled()
  })

  it("reabrir o painel mostra o que foi salvo", async () => {
    const user = userEvent.setup()
    const guardado = { ...CADASTRADO }
    const fetchFalso = vi.fn(async (req: Request) => {
      if (req.method === "PUT") {
        const corpo = await req.json()
        Object.assign(guardado, corpo, { cadastrado: true })
        return json(guardado)
      }
      return json(guardado)
    })
    const cliente = criarCliente("http://api.local", fetchFalso)
    const { unmount } = render(<HorarioLojaPainel cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Segunda-feira: início")
    fireEvent.change(fim(0), { target: { value: "17:00" } })
    await user.click(chave(5))
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(guardado.dias[0].fim).toBe("17:00"))
    unmount()
    render(<HorarioLojaPainel cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Segunda-feira: fim")).toHaveValue("17:00")
    expect(chave(5)).not.toBeChecked()
  })

  it("não envia com todos os dias fechados e mostra o erro", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: CADASTRADO })
    await screen.findByLabelText("Segunda-feira: início")
    for (let i = 0; i < 6; i++) await user.click(chave(i))
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await screen.findByText("Deixe ao menos um dia aberto.")).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("não envia quando o fim não é depois do início e mostra o erro no dia", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: CADASTRADO })
    await screen.findByLabelText("Segunda-feira: início")
    fireEvent.change(fim(2), { target: { value: "08:00" } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await within(screen.getByTestId("dia-2")).findByText("O fim deve ser depois do início.")).toBeInTheDocument()
    expect(fim(2)).toBeInvalid()
    expect(puts).toHaveLength(0)
  })

  it("observação acima de 200 caracteres não envia", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: CADASTRADO })
    await screen.findByLabelText("Segunda-feira: início")
    fireEvent.change(screen.getByRole("textbox", { name: "Observação" }), { target: { value: "x".repeat(201) } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await screen.findByText(/no máximo 200/i)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("422 do servidor aparece no campo do dia", async () => {
    const user = userEvent.setup()
    montar({ corpo: CADASTRADO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "dias[3].fim", mensagem: "Fim inválido." }] },
    }))
    await screen.findByLabelText("Segunda-feira: início")
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await within(screen.getByTestId("dia-3")).findByText("Fim inválido.")).toBeInTheDocument()
    expect(fim(3)).toBeInvalid()
  })

  it("com texto antigo mostra o aviso com o texto", async () => {
    montar({ corpo: { ...NAO_CADASTRADO, texto_antigo: "Seg a sáb comercial" } })
    expect(
      await screen.findByText(
        'Não conseguimos ler o horário antigo ("Seg a sáb comercial"). Preencha a grade para a IA e o Desempenho usarem o horário certo.',
      ),
    ).toBeInTheDocument()
  })

  it("falha de carga mostra o erro", async () => {
    montar({ status: 500, corpo: { erros: [] } })
    expect(await screen.findByText("Não foi possível carregar o horário da loja.")).toBeInTheDocument()
  })

  it("sem permissão (admin) a grade é só leitura e não tem Salvar", async () => {
    mocks.podeAgir = false
    montar({ corpo: CADASTRADO })
    await screen.findByLabelText("Segunda-feira: início")
    expect(chave(0)).toHaveAttribute("aria-disabled", "true")
    expect(screen.getByRole("textbox", { name: "Observação" })).toHaveAttribute("readonly")
    expect(screen.queryByRole("button", { name: "Salvar horário" })).not.toBeInTheDocument()
  })
})
