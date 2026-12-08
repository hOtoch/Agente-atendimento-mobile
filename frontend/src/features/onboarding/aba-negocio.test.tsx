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

const TITULOS = [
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
]

function tituloAtual() {
  return screen.getByRole("heading", { level: 3 }).textContent
}

describe("AbaNegocio", () => {
  it("editável: mostra só uma pergunta, com 'Pergunta N de 10'", () => {
    montar()
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(1)
    expect(tituloAtual()).toBe(TITULOS[0])
    expect(screen.getByText("Pergunta 1 de 10")).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Mais de 2.000" })).toBeInTheDocument()
    expect(screen.queryByRole("radio", { name: "Mercado Phone" })).not.toBeInTheDocument()
  })

  it("Próxima salva o que já foi respondido e mostra a pergunta seguinte", async () => {
    const { chamadas, aoSalvar, aoContinuar } = montar({}, { [`PUT ${ESTADO}/negocio`]: { corpo: estadoFalso() } })
    const user = userEvent.setup()
    await user.click(screen.getByRole("radio", { name: "100 a 500" }))
    await user.click(screen.getByRole("button", { name: "Próxima" }))

    expect(await screen.findByText("Pergunta 2 de 10")).toBeInTheDocument()
    expect(tituloAtual()).toBe(TITULOS[1])
    expect(aoSalvar).toHaveBeenCalledTimes(1)
    expect(aoContinuar).not.toHaveBeenCalled()
    const puts = chamadas.filter((c) => c.method === "PUT")
    expect(puts).toHaveLength(1)
    expect(await puts[0].json()).toMatchObject({ atendimentos_mes: "de_100_a_500", vendedores: null, marcas: [] })
  })

  it("abre na primeira pergunta sem resposta (respostas até a 4ª: abre na 5ª)", () => {
    montar({
      atendimentos_mes: "de_100_a_500",
      vendedores: "de_2_a_5",
      condicao: "ambos",
      marcas: ["apple"],
    })
    expect(screen.getByText("Pergunta 5 de 10")).toBeInTheDocument()
    expect(tituloAtual()).toBe(TITULOS[4])
  })

  it("com tudo respondido, abre na última pergunta", () => {
    montar(COMPLETO)
    expect(screen.getByText("Pergunta 10 de 10")).toBeInTheDocument()
  })

  it("mostra a resposta já salva da pergunta atual", () => {
    montar({ atendimentos_mes: "de_100_a_500", vendedores: "de_2_a_5", condicao: "ambos", marcas: ["apple", "samsung"] })
    expect(screen.getByText("Pergunta 5 de 10")).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Sim" })).not.toBeChecked()
  })

  it("Voltar na primeira pergunta chama aoVoltar; nas outras volta uma pergunta sem salvar", async () => {
    const { chamadas, aoVoltar } = montar({}, { [`PUT ${ESTADO}/negocio`]: { corpo: estadoFalso() } })
    const user = userEvent.setup()
    await user.click(screen.getByRole("button", { name: "Voltar" }))
    expect(aoVoltar).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole("radio", { name: "Até 100" }))
    await user.click(screen.getByRole("button", { name: "Próxima" }))
    expect(await screen.findByText("Pergunta 2 de 10")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Voltar" }))
    expect(screen.getByText("Pergunta 1 de 10")).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Até 100" })).toBeChecked()
    expect(aoVoltar).toHaveBeenCalledTimes(1)
    expect(chamadas.filter((c) => c.method === "PUT")).toHaveLength(1)
  })

  it("sem aoVoltar (primeira aba) o Voltar da primeira pergunta fica desabilitado", () => {
    montar({}, {}, { aoVoltar: undefined })
    expect(screen.getByRole("button", { name: "Voltar" })).toBeDisabled()
  })

  it("percorre as 10 perguntas e, na última, 'Salvar e continuar' envia tudo e segue", async () => {
    const salvo = estadoFalso({ negocio: COMPLETO, abas: { negocio: { completa: true } } })
    const { chamadas, aoSalvar, aoContinuar } = montar(
      {},
      { [`PUT ${ESTADO}/negocio`]: { corpo: salvo } },
    )
    const user = userEvent.setup()
    const proxima = async (n: number) => {
      await user.click(screen.getByRole("button", { name: "Próxima" }))
      expect(await screen.findByText(`Pergunta ${n} de 10`)).toBeInTheDocument()
    }
    await user.click(screen.getByRole("radio", { name: "100 a 500" }))
    await proxima(2)
    await user.click(screen.getByRole("radio", { name: "2 a 5" }))
    await proxima(3)
    await user.click(screen.getByRole("radio", { name: "Novos e seminovos" }))
    await proxima(4)
    await user.click(screen.getByRole("checkbox", { name: "Apple" }))
    await proxima(5)
    await user.click(screen.getByRole("radio", { name: "Sim" }))
    await proxima(6)
    await user.click(screen.getByRole("radio", { name: "R$ 1.500 a 3.000" }))
    await proxima(7)
    await user.click(screen.getByRole("radio", { name: "Nenhum" }))
    await proxima(8)
    await user.click(screen.getByRole("checkbox", { name: "WhatsApp" }))
    await proxima(9)
    await user.click(screen.getByRole("checkbox", { name: "Qualificar antes do vendedor" }))
    await proxima(10)
    expect(screen.queryByRole("button", { name: "Próxima" })).not.toBeInTheDocument()
    await user.type(screen.getByRole("textbox", { name: /maior desafio/i }), "  Fila de espera ")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(aoContinuar).toHaveBeenCalledTimes(1))
    expect(aoSalvar).toHaveBeenCalledTimes(10)
    const puts = chamadas.filter((c) => c.method === "PUT")
    expect(await puts[puts.length - 1].json()).toEqual({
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

  it("salvar parcial é permitido: Próxima sem responder vai com a resposta vazia", async () => {
    const { chamadas } = montar({}, { [`PUT ${ESTADO}/negocio`]: { corpo: estadoFalso() } })
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    expect(await screen.findByText("Pergunta 2 de 10")).toBeInTheDocument()
    const corpo = await chamadas.find((c) => c.method === "PUT")!.json()
    expect(corpo).toMatchObject({ atendimentos_mes: null, marcas: [], aceita_troca: null, erp: null })
  })

  it("erro_erp_outro: 'outro' abre o campo 'qual?' e, sem nome, mostra o erro da API no cartão", async () => {
    montar(
      { ...COMPLETO, erp: null },
      {
        [`PUT ${ESTADO}/negocio`]: {
          status: 422,
          corpo: { erros: [{ caminho: "erp_outro", mensagem: "Diga qual sistema a loja usa" }] },
        },
      },
    )
    const user = userEvent.setup()
    expect(screen.getByText("Pergunta 7 de 10")).toBeInTheDocument()
    expect(screen.queryByLabelText(/qual\?/i)).not.toBeInTheDocument()
    await user.click(screen.getByRole("radio", { name: /outro/i }))
    expect(screen.getByLabelText(/qual\?/i)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Próxima" }))

    const cartao = screen.getByRole("group", { name: /qual sistema \(erp\)/i })
    expect(await within(cartao).findByText("Diga qual sistema a loja usa")).toBeInTheDocument()
    expect(screen.getByText("Pergunta 7 de 10")).toBeInTheDocument()
  })

  it("erro de uma resposta antiga leva de volta à pergunta com problema", async () => {
    montar(
      { ...COMPLETO, erp: "outro", erp_outro: "Bling", canais: [] },
      {
        [`PUT ${ESTADO}/negocio`]: {
          status: 422,
          corpo: { erros: [{ caminho: "erp_outro", mensagem: "Diga qual sistema a loja usa" }] },
        },
      },
    )
    // abre no 8 (canais vazios); o servidor reclama do ERP (7): a tela volta para lá
    expect(screen.getByText("Pergunta 8 de 10")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("checkbox", { name: "WhatsApp" }))
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    expect(await screen.findByText("Pergunta 7 de 10")).toBeInTheDocument()
    expect(screen.getByText("Diga qual sistema a loja usa")).toBeInTheDocument()
  })

  it("o 'qual?' vai no corpo quando o ERP é outro", async () => {
    const { chamadas } = montar(
      { ...COMPLETO, erp: "outro", erp_outro: "Bling", canais: [] },
      { [`PUT ${ESTADO}/negocio`]: { corpo: estadoFalso() } },
    )
    await userEvent.click(screen.getByRole("button", { name: "Voltar" }))
    expect(screen.getByLabelText(/qual\?/i)).toHaveValue("Bling")
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    await waitFor(() => expect(chamadas.some((c) => c.method === "PUT")).toBe(true))
    expect(await chamadas.find((c) => c.method === "PUT")!.json()).toMatchObject({
      erp: "outro",
      erp_outro: "Bling",
    })
  })

  it("o desafio (última) é opcional e limitado a 500 caracteres", () => {
    montar(COMPLETO)
    const campo = screen.getByRole("textbox", { name: /maior desafio/i })
    expect(campo).toHaveAttribute("maxlength", "500")
    expect(screen.getByText(/opcional/i)).toBeInTheDocument()
  })

  it("erro de rede ao salvar avisa e não avança", async () => {
    montar({}, { [`PUT ${ESTADO}/negocio`]: { status: 500, corpo: {} } })
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(/não foi possível salvar/i)
    expect(screen.getByText("Pergunta 1 de 10")).toBeInTheDocument()
  })

  it("na última, erro ao salvar não segue para a próxima aba", async () => {
    const { aoContinuar } = montar(COMPLETO, { [`PUT ${ESTADO}/negocio`]: { status: 500, corpo: {} } })
    await userEvent.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(/não foi possível salvar/i)
    expect(aoContinuar).not.toHaveBeenCalled()
  })

  it("explicações longas ficam atrás do '?'", async () => {
    montar({ ...COMPLETO, erp: null, ticket_medio: "de_1500_a_3000" })
    const botao = screen.getByRole("button", { name: /ajuda/i })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    await userEvent.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
  })

  it("somente_leitura: liberada, mostra o resumo de todas as respostas, sem editar nem salvar", async () => {
    const { chamadas, aoContinuar } = montar(
      { ...COMPLETO, marcas: ["apple", "samsung"], desafio: "Demoro a responder" },
      {},
      { editavel: false },
    )
    const user = userEvent.setup()
    expect(screen.getByText(/somente leitura/i)).toBeInTheDocument()
    expect(screen.queryByText(/Pergunta \d+ de 10/)).not.toBeInTheDocument()
    const resumo = screen.getByRole("list", { name: /respostas/i })
    for (const t of TITULOS) expect(within(resumo).getByText(t)).toBeInTheDocument()
    expect(within(resumo).getByText("100 a 500")).toBeInTheDocument()
    expect(within(resumo).getByText("Apple, Samsung")).toBeInTheDocument()
    expect(within(resumo).getByText("Sim")).toBeInTheDocument()
    expect(within(resumo).getByText("Demoro a responder")).toBeInTheDocument()
    expect(screen.queryByRole("radio")).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Próxima" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Salvar e continuar" })).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Continuar" }))
    expect(aoContinuar).toHaveBeenCalled()
    expect(chamadas).toHaveLength(0)
  })

  it("somente_leitura: pergunta sem resposta aparece como não respondida", () => {
    montar({}, {}, { editavel: false })
    expect(screen.getAllByText("Não respondida").length).toBeGreaterThanOrEqual(9)
  })
})
