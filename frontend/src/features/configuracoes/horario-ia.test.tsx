import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { Toaster, toast } from "@/components/ui/toast"
import { criarCliente } from "@/lib/api"
import { violacoesDeTexto } from "@/test/textos-curtos"

import { HorarioIa, HorarioIaPainel } from "./horario-ia-cartao"

const mocks = vi.hoisted(() => ({ podeAgir: true }))
vi.mock("@/lib/sessao", () => ({ usePodeAgir: () => mocks.podeAgir }))

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/horario-ia`

const NOMES = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]

const GRADE_PADRAO = [
  ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
  { aberto: false, inicio: null, fim: null },
  { aberto: false, inicio: null, fim: null },
]

const EM_24H = { modo: "24h", dias: GRADE_PADRAO }
const PROPRIO = {
  modo: "proprio",
  dias: [
    { aberto: true, inicio: "08:00", fim: "12:00" },
    ...GRADE_PADRAO.slice(1),
  ],
}

type Resposta = { status?: number; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function apiFalsa(get: Resposta, put?: (corpo: unknown) => Resposta) {
  const puts: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    if (pathname !== ROTA) return json({ erros: [{ caminho: "rota", mensagem: "sem rota" }] }, 404)
    if (req.method === "GET") return json(get.corpo, get.status ?? 200)
    const corpo = await req.json()
    puts.push(corpo)
    const r: Resposta = put ? put(corpo) : { corpo }
    return json(r.corpo, r.status ?? 200)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), puts }
}

function montar(get: Resposta, put?: (corpo: unknown) => Resposta, onSalvo?: () => void) {
  const api = apiFalsa(get, put)
  render(
    <>
      <HorarioIaPainel cliente={api.cliente} lojaId={LOJA} onSalvo={onSalvo} />
      <Toaster />
    </>,
  )
  return api
}

const inicio = (i: number) => screen.getByLabelText(`${NOMES[i]}: início`)
const fim = (i: number) => screen.getByLabelText(`${NOMES[i]}: fim`)
const chave = (i: number) => screen.getByRole("switch", { name: `${NOMES[i]} aberto` })

beforeEach(() => {
  mocks.podeAgir = true
})

// O sonner guarda os avisos ativos e repete no próximo Toaster: fecha os do teste anterior.
afterEach(() => toast.fechar())

describe("HorarioIaPainel", () => {
  it("em 24h mostra a escolha marcada e nenhuma grade, sem título nem ajuda no painel", async () => {
    montar({ corpo: EM_24H })
    expect(await screen.findByRole("radio", { name: "IA atende 24h" })).toBeChecked()
    expect(screen.getByRole("radio", { name: "Horário próprio" })).not.toBeChecked()
    expect(screen.queryByRole("heading", { name: "Horário da IA" })).not.toBeInTheDocument()
    expect(screen.queryByText("Escolha quando a IA atende.")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Ajuda: Horário da IA" })).not.toBeInTheDocument()
    expect(screen.queryByLabelText("Segunda-feira: início")).not.toBeInTheDocument()
  })

  it("salvar chama onSalvo; salvar com erro de campo não chama", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    montar({ corpo: PROPRIO }, undefined, onSalvo)
    await screen.findByRole("radio", { name: "Horário próprio" })
    fireEvent.change(fim(2), { target: { value: "07:00" } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await screen.findByText("O fim deve ser depois do início.")
    expect(onSalvo).not.toHaveBeenCalled()
    fireEvent.change(fim(2), { target: { value: "19:00" } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(onSalvo).toHaveBeenCalledTimes(1))
  })

  it("com horário próprio mostra uma linha por dia, de segunda a domingo", async () => {
    montar({ corpo: PROPRIO })
    expect(await screen.findByRole("radio", { name: "Horário próprio" })).toBeChecked()
    expect(inicio(0)).toHaveValue("08:00")
    expect(fim(0)).toHaveValue("12:00")
    expect(chave(0)).toBeChecked()
    expect(chave(5)).not.toBeChecked()
    expect(within(screen.getByTestId("dia-5")).getByText("Fechado")).toBeInTheDocument()
    expect(within(screen.getByTestId("dia-0")).getByText("Aberto")).toBeInTheDocument()
    expect(inicio(5)).toBeDisabled()
    expect(NOMES.every((n) => screen.getByText(n))).toBe(true)
  })

  it("trocar para horário próprio mostra a grade padrão e salva o corpo completo", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: EM_24H })
    await user.click(await screen.findByRole("radio", { name: "Horário próprio" }))
    expect(inicio(0)).toHaveValue("09:00")
    expect(chave(6)).not.toBeChecked()
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({
      modo: "proprio",
      dias: [
        ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
        { aberto: false, inicio: null, fim: null },
        { aberto: false, inicio: null, fim: null },
      ],
    })
    expect(await screen.findByText("Horário da IA: salvo.")).toBeInTheDocument()
  })

  it("editar horário e abrir o sábado vai no corpo do PUT", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: PROPRIO })
    await screen.findByRole("radio", { name: "Horário próprio" })
    fireEvent.change(fim(0), { target: { value: "13:00" } })
    await user.click(chave(5))
    expect(inicio(5)).toBeEnabled()
    fireEvent.change(fim(5), { target: { value: "14:00" } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    const dias = (puts[0] as { dias: unknown[] }).dias
    expect(dias[0]).toEqual({ aberto: true, inicio: "08:00", fim: "13:00" })
    expect(dias[5]).toEqual({ aberto: true, inicio: "09:00", fim: "14:00" })
  })

  it("voltar para 24h salva modo 24h", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: PROPRIO })
    await user.click(await screen.findByRole("radio", { name: "IA atende 24h" }))
    expect(screen.queryByLabelText("Segunda-feira: início")).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect((puts[0] as { modo: string }).modo).toBe("24h")
  })

  it("não envia e mostra o erro no dia quando o fim não é depois do início", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: PROPRIO })
    await screen.findByRole("radio", { name: "Horário próprio" })
    fireEvent.change(fim(2), { target: { value: "07:00" } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await within(screen.getByTestId("dia-2")).findByText("O fim deve ser depois do início.")).toBeInTheDocument()
    expect(fim(2)).toBeInvalid()
    expect(puts).toHaveLength(0)
  })

  it("não envia sem nenhum dia aberto", async () => {
    const user = userEvent.setup()
    const { puts } = montar({ corpo: PROPRIO })
    await screen.findByRole("radio", { name: "Horário próprio" })
    for (let i = 0; i < 5; i++) await user.click(chave(i))
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await screen.findByText("Deixe ao menos um dia aberto.")).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("limpa o erro do dia quando o campo é editado", async () => {
    const user = userEvent.setup()
    montar({ corpo: PROPRIO })
    await screen.findByRole("radio", { name: "Horário próprio" })
    fireEvent.change(fim(2), { target: { value: "07:00" } })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    await screen.findByText("O fim deve ser depois do início.")
    fireEvent.change(fim(2), { target: { value: "19:00" } })
    expect(screen.queryByText("O fim deve ser depois do início.")).not.toBeInTheDocument()
  })

  it("mostra no campo o erro 422 do backend (dias[N].fim) e o da grade (dias)", async () => {
    const user = userEvent.setup()
    montar({ corpo: PROPRIO }, () => ({
      status: 422,
      corpo: {
        erros: [
          { caminho: "dias[3].fim", mensagem: "deve ser depois do início" },
          { caminho: "dias", mensagem: "deixe ao menos um dia aberto" },
        ],
      },
    }))
    await screen.findByRole("radio", { name: "Horário próprio" })
    await user.click(screen.getByRole("button", { name: "Salvar horário" }))
    expect(await within(screen.getByTestId("dia-3")).findByText("deve ser depois do início")).toBeInTheDocument()
    expect(screen.getByText("deixe ao menos um dia aberto")).toBeInTheDocument()
    expect(fim(3)).toBeInvalid()
  })

  it("avisa quando a rede falha ao salvar", async () => {
    const user = userEvent.setup()
    const api = apiFalsa({ corpo: PROPRIO })
    const fetchQuebrado = vi.fn(async (req: Request) => {
      if (req.method === "GET") return json(PROPRIO)
      throw new Error("sem rede")
    })
    render(
      <>
        <HorarioIa cliente={criarCliente("http://api.local", fetchQuebrado)} lojaId={LOJA} />
        <Toaster />
      </>,
    )
    expect(api.puts).toHaveLength(0)
    await user.click(await screen.findByRole("button", { name: "Salvar horário" }))
    expect(await screen.findByText(/Verifique a conexão/)).toBeInTheDocument()
  })

  it("avisa quando não consegue carregar", async () => {
    montar({ status: 500, corpo: { erros: [] } })
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o horário da IA.")
    expect(screen.queryByRole("button", { name: "Salvar horário" })).not.toBeInTheDocument()
  })

  it("quem não pode alterar só vê: sem Salvar e com tudo travado", async () => {
    mocks.podeAgir = false
    montar({ corpo: PROPRIO })
    const radio = await screen.findByRole("radio", { name: "Horário próprio" })
    expect(radio).toBeChecked()
    expect(screen.queryByRole("button", { name: "Salvar horário" })).not.toBeInTheDocument()
    expect(chave(0)).toHaveAttribute("aria-disabled", "true")
    expect(inicio(0)).toHaveAttribute("readonly")
    expect(fim(0)).toHaveAttribute("readonly")
    await userEvent.click(screen.getByRole("radio", { name: "IA atende 24h" }))
    expect(screen.getByRole("radio", { name: "Horário próprio" })).toBeChecked()
  })
})

describe("cartão antigo (até a página de Ajustes trocar)", () => {
  it("HorarioIa segue com título, linha de apoio e o ? com a explicação", async () => {
    const api = apiFalsa({ corpo: EM_24H })
    render(<HorarioIa cliente={api.cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("heading", { name: "Horário da IA" })).toBeInTheDocument()
    expect(screen.getByText("Escolha quando a IA atende.")).toBeInTheDocument()
    const texto = "Fora deste horário a IA não responde; o vendedor é avisado e a IA retoma ao abrir."
    expect(screen.queryByText(texto)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Horário da IA" }))
    expect(screen.getByText(texto)).toBeInTheDocument()
  })
})

describe("textos do horário da IA", () => {
  it("nenhum texto à vista passa de 60 caracteres, tem mais de uma frase, ';' ou 'lead'", () => {
    const meus = violacoesDeTexto("features/configuracoes").filter((v) => /(^|\/)(horario-ia[^/]*\.tsx|use-config-horario-ia\.tsx?)$/.test(v.arquivo))
    expect(meus).toEqual([])
  })
})
