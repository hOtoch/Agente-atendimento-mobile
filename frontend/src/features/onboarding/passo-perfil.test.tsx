import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { PassoPerfil } from "./passo-perfil"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/perfil`
const ROTA_HORARIO = `/lojas/${LOJA}/config/horario-loja`

const EXEMPLO = [
  ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
  { aberto: true, inicio: "09:00", fim: "13:00" },
  { aberto: false, inicio: null, fim: null },
]
const HORARIO = { cadastrado: true, dias: EXEMPLO, observacao: "Feriados: fechado", texto_antigo: null }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

type OpcoesHorario = { horario?: Record<string, unknown>; putHorario?: (corpo: unknown) => Response }

function preparar(perfil: Record<string, unknown>, opcoes: OpcoesHorario = {}) {
  const enviados: unknown[] = []
  const enviadosHorario: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    if (pathname === ROTA_HORARIO) {
      if (req.method === "PUT") {
        const corpo = await req.json()
        enviadosHorario.push(corpo)
        return opcoes.putHorario ? opcoes.putHorario(corpo) : json({ cadastrado: true, texto_antigo: null, ...corpo })
      }
      return json(opcoes.horario ?? HORARIO)
    }
    if (pathname !== ROTA) return json({}, 404)
    if (req.method === "PUT") {
      const corpo = await req.json()
      enviados.push(corpo)
      return json(corpo)
    }
    return json(perfil)
  })
  const aoSalvar = vi.fn()
  render(<PassoPerfil cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} aoSalvar={aoSalvar} />)
  return { enviados, enviadosHorario, aoSalvar }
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
    for (const titulo of ["Nome da loja", "WhatsApp de contato", "Endereço"]) {
      expect(screen.getByRole("group", { name: titulo })).toBeInTheDocument()
    }
  })
})

describe("PassoPerfil: sem pergunta de tom", () => {
  // Caso reportado pelo dono em 2026-12-03: o onboarding perguntava o tom da IA duas vezes (aba Loja e
  // aba Atendimento). O tom fica só no Atendimento; esta aba não pode voltar a perguntar.
  it("a aba não pergunta o tom de voz", async () => {
    preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(screen.queryByRole("group", { name: "Tom de voz" })).not.toBeInTheDocument()
    expect(screen.queryByRole("radiogroup", { name: /tom de voz/i })).not.toBeInTheDocument()
    expect(screen.queryByLabelText("Descreva o tom de voz")).not.toBeInTheDocument()
  })

  it("salvar preserva o tom de voz que a loja já tinha", async () => {
    const { enviados } = preparar({ ...PERFIL, tom_de_voz: "Amigável e acolhedor" })
    const nome = await screen.findByRole("textbox", { name: "Nome da loja" })
    await userEvent.type(nome, " 2")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ nome_exibicao: "Loja Centro 2", tom_de_voz: "Amigável e acolhedor" })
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
      garantia_novo: "1 ano no novo",
      garantia_seminovo: "90 dias no seminovo",
      entrega_motoboy: true,
      entrega_observacao: "só na cidade",
      nome_atendente: "Lucas",
      papel_atendente: "especialista em iPhone",
    })
    expect(await screen.findByRole("textbox", { name: "Garantia do novo" })).toHaveValue("1 ano no novo")
    expect(screen.getByRole("textbox", { name: "Garantia do seminovo" })).toHaveValue("90 dias no seminovo")
    expect(within(grupo(/entrega por motoboy/i)).getByRole("radio", { name: "Sim" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: "Observação da entrega" })).toHaveValue("só na cidade")
    expect(screen.getByRole("textbox", { name: "Nome do atendente" })).toHaveValue("Lucas")
    expect(screen.getByRole("textbox", { name: "Papel do atendente" })).toHaveValue("especialista em iPhone")
  })

  it("salva os campos novos pelo PUT", async () => {
    const { enviados } = preparar({ ...PERFIL, comandos_cliente_ativos: false, programa_indicacao: "10%" })
    await userEvent.type(await screen.findByRole("textbox", { name: "Garantia do novo" }), "1 ano no novo")
    await userEvent.click(within(grupo(/entrega por motoboy/i)).getByRole("radio", { name: "Sim" }))
    await userEvent.type(screen.getByRole("textbox", { name: "Observação da entrega" }), "taxa a combinar")
    await userEvent.type(screen.getByRole("textbox", { name: "Nome do atendente" }), "Lucas")
    await userEvent.type(screen.getByRole("textbox", { name: "Papel do atendente" }), "especialista em iPhone")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({
      garantia_novo: "1 ano no novo",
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
    const { enviados } = preparar({
      ...PERFIL,
      garantia_novo: "90 dias",
      garantia_seminovo: "30 dias",
      nome_atendente: "Lucas",
    })
    await userEvent.clear(await screen.findByRole("textbox", { name: "Garantia do novo" }))
    await userEvent.clear(screen.getByRole("textbox", { name: "Garantia do seminovo" }))
    await userEvent.clear(screen.getByRole("textbox", { name: "Nome do atendente" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({
      garantia_novo: null,
      garantia_seminovo: null,
      nome_atendente: null,
      papel_atendente: null,
    })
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
        return json({ erros: [{ caminho: "garantia_novo", mensagem: "Máximo de 300 caracteres." }] }, 422)
      }
      return json(PERFIL)
    })
    render(<PassoPerfil cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} aoSalvar={vi.fn()} />)
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Máximo de 300 caracteres.")).toBeInTheDocument()
  })
})

describe("PassoPerfil: cadastro 011 (nota fiscal, garantia por tipo, outras informações)", () => {
  it("salva nota fiscal, as duas garantias e as outras informações", async () => {
    const { enviados } = preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    await userEvent.click(within(grupo(/emitimos nota fiscal/i)).getByRole("radio", { name: "Sim" }))
    await userEvent.type(screen.getByRole("textbox", { name: "Observação da nota fiscal" }), "só com CPF ou CNPJ")
    await userEvent.type(screen.getByRole("textbox", { name: "Garantia do novo" }), "1 ano")
    await userEvent.type(screen.getByRole("textbox", { name: "Garantia do seminovo" }), "90 dias")
    await userEvent.type(screen.getByRole("textbox", { name: "Outras informações" }), "Estacionamento ao lado")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({
      nota_fiscal: true,
      nota_fiscal_observacao: "só com CPF ou CNPJ",
      garantia_novo: "1 ano",
      garantia_seminovo: "90 dias",
      outras_informacoes: "Estacionamento ao lado",
    })
  })

  it("nota fiscal começa em não informado e vai como null", async () => {
    const { enviados } = preparar(PERFIL)
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/emitimos nota fiscal/i)).getByRole("radio", { name: "Não informado" })).toBeChecked()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({
      nota_fiscal: null,
      nota_fiscal_observacao: null,
      garantia_novo: null,
      garantia_seminovo: null,
      outras_informacoes: null,
    })
  })

  it("nota fiscal 'não' vem marcada e vai como false", async () => {
    const { enviados } = preparar({ ...PERFIL, nota_fiscal: false })
    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(within(grupo(/emitimos nota fiscal/i)).getByRole("radio", { name: "Não" })).toBeChecked()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ nota_fiscal: false })
  })

  it("loja só com o texto antigo de garantia: os dois campos vêm com ele", async () => {
    const { enviados } = preparar({ ...PERFIL, garantia: "90 dias no seminovo, 1 ano no novo" })
    expect(await screen.findByRole("textbox", { name: "Garantia do novo" })).toHaveValue(
      "90 dias no seminovo, 1 ano no novo",
    )
    expect(screen.getByRole("textbox", { name: "Garantia do seminovo" })).toHaveValue(
      "90 dias no seminovo, 1 ano no novo",
    )
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    // o texto antigo continua guardado (é o que vale para quem ainda não preencheu os novos)
    expect(enviados[0]).toMatchObject({
      garantia: "90 dias no seminovo, 1 ano no novo",
      garantia_novo: "90 dias no seminovo, 1 ano no novo",
      garantia_seminovo: "90 dias no seminovo, 1 ano no novo",
    })
  })

  it("outras informações: dica, contador de caracteres e limite de 1000", async () => {
    preparar({ ...PERFIL, outras_informacoes: "Estacionamento" })
    const campo = await screen.findByRole("textbox", { name: "Outras informações" })
    expect(screen.getByText(/embalagem, estacionamento, assistência/i)).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Outras informações" }))
    expect(screen.getByText(/preço e promoção não entram aqui/i)).toBeInTheDocument()
    expect(campo).toHaveAttribute("maxlength", "1000")
    expect(screen.getByText("14/1000")).toBeInTheDocument()
    await userEvent.type(campo, "s")
    expect(screen.getByText("15/1000")).toBeInTheDocument()
  })
})

describe("PassoPerfil: horário da loja em grade (EQ-405)", () => {
  it("edita o horário pela grade, sem tabela de texto", async () => {
    preparar({ ...PERFIL, horarios: { "Segunda a sexta": "9h às 18h" } })
    expect(await screen.findByLabelText("Segunda-feira: início")).toHaveValue("09:00")
    expect(screen.getByRole("switch", { name: "Domingo aberto" })).not.toBeChecked()
    expect(screen.getByRole("textbox", { name: "Observação" })).toHaveValue("Feriados: fechado")
    expect(screen.queryByRole("button", { name: "Adicionar horário" })).not.toBeInTheDocument()
  })

  it("salvar manda a grade para /config/horario-loja e o perfil sem horarios", async () => {
    const { enviados, enviadosHorario } = preparar({ ...PERFIL, horarios: { "Segunda a sexta": "9h às 18h" } })
    await screen.findByLabelText("Segunda-feira: início")
    fireEvent.change(screen.getByLabelText("Sábado: fim"), { target: { value: "14:00" } })
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).not.toHaveProperty("horarios")
    await waitFor(() => expect(enviadosHorario).toHaveLength(1))
    expect((enviadosHorario[0] as { dias: { fim: string }[] }).dias[5].fim).toBe("14:00")
    expect(enviadosHorario[0]).toMatchObject({ observacao: "Feriados: fechado" })
  })

  it("horário sem mudança não é enviado de novo", async () => {
    const { enviados, enviadosHorario } = preparar(PERFIL)
    await screen.findByLabelText("Segunda-feira: início")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviadosHorario).toHaveLength(0)
  })

  it("grade inválida não salva nada e mostra o erro no campo", async () => {
    const { enviados, enviadosHorario } = preparar(PERFIL)
    await screen.findByLabelText("Segunda-feira: início")
    fireEvent.change(screen.getByLabelText("Terça-feira: fim"), { target: { value: "08:00" } })
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await within(screen.getByTestId("dia-1")).findByText("O fim deve ser depois do início.")).toBeInTheDocument()
    expect(enviados).toHaveLength(0)
    expect(enviadosHorario).toHaveLength(0)
  })

  it("erro 422 do horário aparece no campo e a etapa não avança", async () => {
    const { aoSalvar, enviadosHorario } = preparar(PERFIL, {
      putHorario: () => json({ erros: [{ caminho: "dias[2].fim", mensagem: "Fim inválido." }] }, 422),
    })
    await screen.findByLabelText("Segunda-feira: início")
    fireEvent.change(screen.getByLabelText("Sábado: fim"), { target: { value: "14:00" } })
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await within(screen.getByTestId("dia-2")).findByText("Fim inválido.")).toBeInTheDocument()
    expect(enviadosHorario).toHaveLength(1)
    expect(aoSalvar).not.toHaveBeenCalled()
  })

  it("mostra o aviso do texto antigo", async () => {
    preparar(PERFIL, { horario: { ...HORARIO, cadastrado: false, texto_antigo: "Seg a sáb comercial" } })
    expect(await screen.findByText(/Não conseguimos ler o horário antigo \("Seg a sáb comercial"\)/)).toBeInTheDocument()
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
