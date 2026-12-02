import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { PassoPerfil } from "./passo-perfil"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/perfil`

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function preparar(perfil: Record<string, unknown>) {
  const enviados: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    if (new URL(req.url).pathname !== ROTA) return json({}, 404)
    if (req.method === "PUT") {
      const corpo = await req.json()
      enviados.push(corpo)
      return json(corpo)
    }
    return json(perfil)
  })
  const aoSalvar = vi.fn()
  render(<PassoPerfil cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} aoSalvar={aoSalvar} />)
  return { enviados, aoSalvar }
}

const PERFIL = {
  nome_exibicao: "Loja Centro",
  tom_de_voz: "",
  endereco: "",
  horarios: {},
  whatsapp_contato: "",
  responder_em_audio: true,
}

function grupo(nome: RegExp) {
  return screen.getByRole("radiogroup", { name: nome })
}

describe("PassoPerfil: cartões", () => {
  it("cada pergunta fica num cartão", async () => {
    preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    for (const titulo of ["Nome da loja", "WhatsApp de contato", "Endereço", "Tom de voz"]) {
      expect(screen.getByRole("group", { name: titulo })).toBeInTheDocument()
    }
  })
})

describe("PassoPerfil: tom de voz", () => {
  it("escolher uma opção pronta grava o texto da opção", async () => {
    const { enviados } = preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    await userEvent.click(within(grupo(/tom de voz/i)).getByRole("radio", { name: "Profissional" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ tom_de_voz: "Profissional e objetivo" })
  })

  it("texto salvo que é uma opção pronta abre com ela marcada", async () => {
    preparar({ ...PERFIL, tom_de_voz: "Amigável e acolhedor" })
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/tom de voz/i)).getByRole("radio", { name: "Amigável" })).toBeChecked()
  })

  it("texto salvo que não é opção pronta abre em Outro com o texto", async () => {
    preparar({ ...PERFIL, tom_de_voz: "simpático e direto, sem gírias" })
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/tom de voz/i)).getByRole("radio", { name: "Outro" })).toBeChecked()
    expect(screen.getByLabelText("Descreva o tom de voz")).toHaveValue("simpático e direto, sem gírias")
  })

  it("Outro grava o texto digitado", async () => {
    const { enviados } = preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    await userEvent.click(within(grupo(/tom de voz/i)).getByRole("radio", { name: "Outro" }))
    await userEvent.type(screen.getByLabelText("Descreva o tom de voz"), "formal, sem emojis")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ tom_de_voz: "formal, sem emojis" })
  })
})

describe("PassoPerfil: resposta em áudio", () => {
  it("mostra a opção ligada como veio da API", async () => {
    preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/responder em áudio/i)).getByRole("radio", { name: "Sim" })).toBeChecked()
  })

  it("escolher Não e salvar envia responder_em_audio=false", async () => {
    const { enviados } = preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    await userEvent.click(within(grupo(/responder em áudio/i)).getByRole("radio", { name: "Não" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ responder_em_audio: false })
  })

  it("sem perfil salvo ainda, a opção começa em Sim", async () => {
    preparar(null as unknown as Record<string, unknown>)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/responder em áudio/i)).getByRole("radio", { name: "Sim" })).toBeChecked()
  })
})

describe("PassoPerfil: garantia, entrega e atendente (M13)", () => {
  it("mostra os campos como vieram da API", async () => {
    preparar({
      ...PERFIL,
      garantia: "90 dias no seminovo",
      entrega_motoboy: true,
      entrega_observacao: "só na cidade",
      nome_atendente: "Lucas",
      papel_atendente: "especialista em iPhone",
    })
    expect(await screen.findByRole("textbox", { name: "Garantia" })).toHaveValue("90 dias no seminovo")
    expect(within(grupo(/entrega por motoboy/i)).getByRole("radio", { name: "Sim" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: "Observação da entrega" })).toHaveValue("só na cidade")
    expect(screen.getByRole("textbox", { name: "Nome do atendente" })).toHaveValue("Lucas")
    expect(screen.getByRole("textbox", { name: "Papel do atendente" })).toHaveValue("especialista em iPhone")
  })

  it("salva os campos novos pelo PUT", async () => {
    const { enviados } = preparar({ ...PERFIL, comandos_cliente_ativos: false, programa_indicacao: "10%" })
    await userEvent.type(await screen.findByRole("textbox", { name: "Garantia" }), "1 ano no novo")
    await userEvent.click(within(grupo(/entrega por motoboy/i)).getByRole("radio", { name: "Sim" }))
    await userEvent.type(screen.getByRole("textbox", { name: "Observação da entrega" }), "taxa a combinar")
    await userEvent.type(screen.getByRole("textbox", { name: "Nome do atendente" }), "Lucas")
    await userEvent.type(screen.getByRole("textbox", { name: "Papel do atendente" }), "especialista em iPhone")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({
      garantia: "1 ano no novo",
      entrega_motoboy: true,
      entrega_observacao: "taxa a combinar",
      nome_atendente: "Lucas",
      papel_atendente: "especialista em iPhone",
      // campos de outras telas voltam intactos
      comandos_cliente_ativos: false,
      programa_indicacao: "10%",
    })
  })

  it("campo em branco vai como null", async () => {
    const { enviados } = preparar({ ...PERFIL, garantia: "90 dias", nome_atendente: "Lucas" })
    await userEvent.clear(await screen.findByRole("textbox", { name: "Garantia" }))
    await userEvent.clear(screen.getByRole("textbox", { name: "Nome do atendente" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ garantia: null, nome_atendente: null, papel_atendente: null })
  })

  it("sem entrega por motoboy começa desligado e sem observação preenchida", async () => {
    preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/entrega por motoboy/i)).getByRole("radio", { name: "Não" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: "Observação da entrega" })).toHaveValue("")
  })

  it("mostra o erro de validação do campo", async () => {
    const fetchFalso = vi.fn(async (req: Request) => {
      if (req.method === "PUT") {
        return json({ erros: [{ caminho: "garantia", mensagem: "Máximo de 500 caracteres." }] }, 422)
      }
      return json(PERFIL)
    })
    render(<PassoPerfil cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} aoSalvar={vi.fn()} />)
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Máximo de 500 caracteres.")).toBeInTheDocument()
  })
})

describe("PassoPerfil: dentro do onboarding em abas", () => {
  it("com registrarSalvar o botão Salvar some", async () => {
    const fetchFalso = vi.fn(
      async () =>
        new Response(JSON.stringify(PERFIL), { status: 200, headers: { "Content-Type": "application/json" } }),
    )
    render(
      <PassoPerfil
        cliente={criarCliente("http://api.local", fetchFalso)}
        lojaId={LOJA}
        aoSalvar={vi.fn()}
        registrarSalvar={vi.fn()}
      />,
    )
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
  })
})
