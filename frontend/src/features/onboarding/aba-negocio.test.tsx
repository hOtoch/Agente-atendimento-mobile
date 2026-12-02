import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { AbaNegocio } from "./aba-negocio"
import { ESTADO, LOJA, apiFalsa, estadoFalso, type Estado } from "./api-falsa"

type Negocio = Estado["negocio"]

const COMPLETO: Negocio = {
  atendimentos_mes: "de_100_a_500",
  vendedores: "de_2_a_5",
  condicao: "ambos",
  marcas: ["apple"],
  aceita_troca: true,
  ticket_medio: "de_1500_a_3000",
  erp: "nenhum",
  canais: ["whatsapp"],
  objetivos: ["qualificar"],
  desafio: null,
}

function montar(
  negocio: Negocio = {},
  rotas = {},
  props: Partial<React.ComponentProps<typeof AbaNegocio>> = {},
) {
  const api = apiFalsa(rotas)
  const aoSalvar = vi.fn()
  const aoContinuar = vi.fn()
  const aoVoltar = vi.fn()
  render(
    <AbaNegocio
      cliente={api.cliente}
      lojaId={LOJA}
      negocio={negocio}
      editavel
      aoSalvar={aoSalvar}
      aoContinuar={aoContinuar}
      aoVoltar={aoVoltar}
      {...props}
    />,
  )
  return { ...api, aoSalvar, aoContinuar, aoVoltar }
}

describe("AbaNegocio", () => {
  it("mostra as 10 perguntas do PRD, cada uma num cartão", () => {
    montar()
    const titulos = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)
    expect(titulos).toEqual([
      "Quantos atendimentos por mês chegam no WhatsApp?",
      "Quantos vendedores atendem clientes?",
      "O que a loja vende?",
      "Quais marcas?",
      "Aceita aparelho usado na troca?",
      "Qual o ticket médio?",
      "Qual sistema (ERP) a loja usa?",
      "Onde atende clientes hoje?",
      "O que espera da IA?",
      "Qual o maior desafio do atendimento hoje?",
    ])
    expect(screen.getByRole("radio", { name: "Mais de 2.000" })).toBeInTheDocument()
    expect(screen.getByRole("checkbox", { name: "Instagram" })).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Mercado Phone" })).toBeInTheDocument()
  })

  it("mostra as respostas já salvas", () => {
    montar({ ...COMPLETO, marcas: ["apple", "samsung"], desafio: "Demoro a responder" })
    expect(screen.getByRole("radio", { name: "100 a 500" })).toBeChecked()
    expect(screen.getByRole("checkbox", { name: "Samsung" })).toBeChecked()
    expect(screen.getByRole("checkbox", { name: "Motorola" })).not.toBeChecked()
    expect(screen.getByRole("radio", { name: "Sim" })).toBeChecked()
    expect(screen.getByDisplayValue("Demoro a responder")).toBeInTheDocument()
  })

  it("Salvar e continuar envia as respostas (PUT /onboarding/negocio) e segue para a próxima aba", async () => {
    const salvo = estadoFalso({ negocio: COMPLETO, abas: { negocio: { completa: true } } })
    const { chamadas, aoSalvar, aoContinuar } = montar(
      { ...COMPLETO, objetivos: [], erp: null },
      { [`PUT ${ESTADO}/negocio`]: { corpo: salvo } },
    )
    const user = userEvent.setup()
    await user.click(screen.getByRole("checkbox", { name: "Qualificar antes do vendedor" }))
    await user.click(screen.getByRole("radio", { name: "Nenhum" }))
    await user.type(screen.getByRole("textbox", { name: /maior desafio/i }), "  Fila de espera ")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(aoContinuar).toHaveBeenCalledTimes(1))
    expect(aoSalvar).toHaveBeenCalledWith(salvo)
    const put = chamadas.find((c) => c.method === "PUT")!
    expect(await put.json()).toEqual({
      atendimentos_mes: "de_100_a_500",
      vendedores: "de_2_a_5",
      condicao: "ambos",
      marcas: ["apple"],
      aceita_troca: true,
      ticket_medio: "de_1500_a_3000",
      erp: "nenhum",
      erp_outro: null,
      canais: ["whatsapp"],
      objetivos: ["qualificar"],
      desafio: "Fila de espera",
    })
  })

  it("salvar parcial é permitido (nada respondido vai como vazio)", async () => {
    const { chamadas, aoContinuar } = montar({}, { [`PUT ${ESTADO}/negocio`]: { corpo: estadoFalso() } })
    await userEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    await waitFor(() => expect(aoContinuar).toHaveBeenCalled())
    const corpo = await chamadas.find((c) => c.method === "PUT")!.json()
    expect(corpo).toMatchObject({ atendimentos_mes: null, marcas: [], aceita_troca: null, erp: null })
  })

  it("erro_erp_outro: 'outro' abre o campo 'qual?' e, sem nome, mostra o erro da API no cartão", async () => {
    const { aoContinuar } = montar(
      { ...COMPLETO, erp: null },
      {
        [`PUT ${ESTADO}/negocio`]: {
          status: 422,
          corpo: { erros: [{ caminho: "erp_outro", mensagem: "Diga qual sistema a loja usa" }] },
        },
      },
    )
    const user = userEvent.setup()
    expect(screen.queryByLabelText(/qual\?/i)).not.toBeInTheDocument()
    await user.click(screen.getByRole("radio", { name: /outro/i }))
    expect(screen.getByLabelText(/qual\?/i)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    const cartao = screen.getByRole("group", { name: /qual sistema \(erp\)/i })
    expect(await within(cartao).findByText("Diga qual sistema a loja usa")).toBeInTheDocument()
    expect(aoContinuar).not.toHaveBeenCalled()
  })

  it("o 'qual?' vai no corpo quando o ERP é outro", async () => {
    const { chamadas } = montar(
      { ...COMPLETO, erp: "outro", erp_outro: "Bling" },
      { [`PUT ${ESTADO}/negocio`]: { corpo: estadoFalso() } },
    )
    expect(screen.getByLabelText(/qual\?/i)).toHaveValue("Bling")
    await userEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    await waitFor(() => expect(chamadas.some((c) => c.method === "PUT")).toBe(true))
    expect(await chamadas.find((c) => c.method === "PUT")!.json()).toMatchObject({
      erp: "outro",
      erp_outro: "Bling",
    })
  })

  it("o desafio é opcional e limitado a 500 caracteres", () => {
    montar()
    const campo = screen.getByRole("textbox", { name: /maior desafio/i })
    expect(campo).toHaveAttribute("maxlength", "500")
    expect(screen.getByText(/opcional/i)).toBeInTheDocument()
  })

  it("erro de rede ao salvar avisa e não avança", async () => {
    const { aoContinuar } = montar({}, { [`PUT ${ESTADO}/negocio`]: { status: 500, corpo: {} } })
    await userEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(/não foi possível salvar/i)
    expect(aoContinuar).not.toHaveBeenCalled()
  })

  it("somente_leitura: liberada, mostra as respostas sem editar nem salvar", async () => {
    const { chamadas, aoContinuar } = montar(COMPLETO, {}, { editavel: false })
    const user = userEvent.setup()
    expect(screen.getByText(/somente leitura/i)).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "100 a 500" })).toBeChecked()
    await user.click(screen.getByRole("radio", { name: "Até 100" }))
    expect(screen.getByRole("radio", { name: "100 a 500" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: /maior desafio/i })).toHaveAttribute("readonly")
    expect(screen.queryByRole("button", { name: "Salvar e continuar" })).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Continuar" }))
    expect(aoContinuar).toHaveBeenCalled()
    expect(chamadas).toHaveLength(0)
  })

  it("sem aoVoltar (primeira aba) o Voltar fica desabilitado", () => {
    montar({}, {}, { aoVoltar: undefined })
    expect(screen.getByRole("button", { name: "Voltar" })).toBeDisabled()
  })
})
