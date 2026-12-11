import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { PassoPreco } from "./passo-preco"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/preco`

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

const PRECO = {
  max_parcelas: 12,
  repassa_taxa: true,
  desconto_pix_tipo: "nenhum",
  desconto_pix_valor: null,
  aceita_entrada_mais_cartao: true,
  desconto_teto: "100.00",
  desconto_degrau: "50.00",
  oportunidade_ativa: false,
  oportunidade_dias_minimos: 0,
  oportunidade_valor: "0.00",
  oportunidade_conta_no_teto: false,
}

const EXEMPLO = {
  preco: "3000.00",
  pix: "2850.00",
  debito: "2900.00",
  parcela_maxima: { parcelas: 12, valor_parcela: "250.00" },
  sem_juros: null,
  depende_de_taxas: false,
}

function preparar(
  preco: Record<string, unknown> = PRECO,
  aoPut?: () => { status: number; corpo: unknown },
  pagamento?: { status: number; corpo: unknown },
  exemplo?: (corpo: Record<string, unknown>) => { status: number; corpo: unknown },
) {
  const enviados: Record<string, unknown>[] = []
  const exemplos: Record<string, unknown>[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    if (pathname === `/lojas/${LOJA}/config/pagamento`) {
      return pagamento ? json(pagamento.corpo, pagamento.status) : json({}, 404)
    }
    if (pathname === `${ROTA}/exemplo`) {
      const corpo = (await req.json()) as Record<string, unknown>
      exemplos.push(corpo)
      const r = exemplo?.(corpo) ?? { status: 200, corpo: EXEMPLO }
      return json(r.corpo, r.status)
    }
    if (pathname !== ROTA) return json({}, 404)
    if (req.method === "PUT") {
      enviados.push(await req.json())
      const r = aoPut?.()
      return r ? json(r.corpo, r.status) : json(preco)
    }
    return json(preco)
  })
  render(<PassoPreco cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} aoSalvar={vi.fn()} />)
  return { enviados, exemplos }
}

describe("PassoPreco: escada de desconto", () => {
  it("mostra os rótulos do degrau e do teto com os valores da loja", async () => {
    preparar()
    expect(await screen.findByRole("textbox", { name: "Desconto por pedido (degrau)" })).toHaveValue("50")
    expect(screen.getByRole("textbox", { name: "Desconto máximo (teto)" })).toHaveValue("100")
  })

  it("a explicação do teto fica atrás do '?' e abre ao clicar", async () => {
    preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    const texto =
      "A IA libera o degrau a cada pedido do cliente até o teto. Se ele pedir mais que o teto, ou brinde/benefício, o atendimento vai para o vendedor com um resumo."
    expect(screen.queryByText(texto)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Desconto máximo (teto)" }))
    expect(screen.getByText(texto)).toBeInTheDocument()
  })

  it("salva o degrau e o teto editados", async () => {
    const { enviados } = preparar()
    const degrau = await screen.findByRole("textbox", { name: "Desconto por pedido (degrau)" })
    await userEvent.clear(degrau)
    await userEvent.type(degrau, "25")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_degrau: 25, desconto_teto: 100 })
  })
})

const PCT = "Desconto máximo (% do preço)"

describe("PassoPreco: teto de desconto em % do preço", () => {
  it("mostra o campo do % vazio e o teto em reais como alternativa", async () => {
    preparar()
    expect(await screen.findByRole("textbox", { name: PCT })).toHaveValue("")
    expect(screen.getByRole("textbox", { name: "Desconto máximo (teto)" })).toBeInTheDocument()
  })

  it("mostra o % que a loja já tem e esconde o teto em reais", async () => {
    preparar({ ...PRECO, desconto_teto_pct: "7.50" })
    expect(await screen.findByRole("textbox", { name: PCT })).toHaveValue("7,5")
    expect(screen.queryByRole("textbox", { name: "Desconto máximo (teto)" })).not.toBeInTheDocument()
  })

  it("salvar com % envia desconto_teto_pct", async () => {
    const { enviados } = preparar()
    await userEvent.type(await screen.findByRole("textbox", { name: PCT }), "10")
    expect(screen.queryByRole("textbox", { name: "Desconto máximo (teto)" })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_teto_pct: 10, desconto_teto: 100 })
  })

  it("limpar o % envia null e o teto em reais volta a valer", async () => {
    const { enviados } = preparar({ ...PRECO, desconto_teto_pct: "10.00" })
    await userEvent.clear(await screen.findByRole("textbox", { name: PCT }))
    expect(screen.getByRole("textbox", { name: "Desconto máximo (teto)" })).toHaveValue("100")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toHaveProperty("desconto_teto_pct", null)
  })

  it("sem mexer no %, salvar envia null", async () => {
    const { enviados } = preparar()
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toHaveProperty("desconto_teto_pct", null)
  })

  it("mostra a mensagem do servidor no campo quando o % é inválido", async () => {
    preparar(
      PRECO,
      () => ({
        status: 422,
        corpo: { erros: [{ caminho: "desconto_teto_pct", mensagem: "O teto em % deve ficar entre 0 e 100." }] },
      }),
    )
    await userEvent.type(await screen.findByRole("textbox", { name: PCT }), "150")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("O teto em % deve ficar entre 0 e 100.")).toBeInTheDocument()
    expect(screen.getByRole("textbox", { name: PCT })).toBeInvalid()
  })

  it("o exemplo ao vivo recebe o %", async () => {
    const { exemplos } = preparar({ ...PRECO, desconto_teto_pct: "10.00" })
    await screen.findByRole("textbox", { name: PCT })
    await vi.waitFor(() => expect(exemplos.length).toBeGreaterThan(0))
    expect(exemplos[exemplos.length - 1]).toMatchObject({ desconto_teto_pct: 10 })
  })
})

function grupo(nome: RegExp) {
  return screen.getByRole("radiogroup", { name: nome })
}

describe("PassoPreco: cartões e opções prontas", () => {
  it("degrau e teto ficam em cartões", async () => {
    preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.getByRole("group", { name: "Desconto por pedido (degrau)" })).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Desconto máximo (teto)" })).toBeInTheDocument()
  })

  it("parcelas 12x salvas abrem com 12x marcado e enviam max_parcelas=12", async () => {
    const { enviados } = preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(within(grupo(/parcelas/i)).getByRole("radio", { name: "12x" })).toBeChecked()
    await userEvent.click(within(grupo(/parcelas/i)).getByRole("radio", { name: "18x" }))
    await userEvent.click(within(grupo(/parcelas/i)).getByRole("radio", { name: "12x" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ max_parcelas: 12 })
  })

  it("parcelas fora das opções abrem em Outro com o número", async () => {
    preparar({ ...PRECO, max_parcelas: 6 })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(within(grupo(/parcelas/i)).getByRole("radio", { name: "Outro" })).toBeChecked()
    expect(screen.getByLabelText("Número de parcelas (1 a 21)")).toHaveValue("6")
  })

  it("Outro com 25 mostra o erro da API no cartão", async () => {
    const { enviados } = preparar(PRECO, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "max_parcelas", mensagem: "Informe de 1 a 21 parcelas." }] },
    }))
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await userEvent.click(within(grupo(/parcelas/i)).getByRole("radio", { name: "Outro" }))
    await userEvent.type(screen.getByLabelText("Número de parcelas (1 a 21)"), "25")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Informe de 1 a 21 parcelas.")).toBeInTheDocument()
    expect(enviados[0]).toMatchObject({ max_parcelas: 25 })
  })

  it("desconto no Pix em percentual envia tipo e valor", async () => {
    const { enviados } = preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await userEvent.click(within(grupo(/desconto no pix/i)).getByRole("radio", { name: "Percentual (%)" }))
    await userEvent.type(screen.getByLabelText("Desconto Pix (%)"), "5")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_pix_tipo: "percentual", desconto_pix_valor: 5 })
  })

  it("sem desconto no Pix envia valor null", async () => {
    const { enviados } = preparar({ ...PRECO, desconto_pix_tipo: "percentual", desconto_pix_valor: "5.00" })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.getByLabelText("Desconto Pix (%)")).toHaveValue("5")
    await userEvent.click(within(grupo(/desconto no pix/i)).getByRole("radio", { name: "Sem desconto" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ desconto_pix_tipo: "nenhum", desconto_pix_valor: null })
  })

  it("oportunidade única em sim/não mostra os campos só quando ativa", async () => {
    const { enviados } = preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.queryByRole("textbox", { name: "Oportunidade: valor (R$)" })).not.toBeInTheDocument()
    await userEvent.click(within(grupo(/oportunidade única/i)).getByRole("radio", { name: "Sim" }))
    await userEvent.type(screen.getByRole("textbox", { name: "Oportunidade: valor (R$)" }), "30")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ oportunidade_ativa: true, oportunidade_valor: 30 })
  })
})

describe("PassoPreco: dentro do onboarding em abas", () => {
  it("com registrarSalvar o botão Salvar some e o salvar registrado faz o PUT e devolve true", async () => {
    const enviados: unknown[] = []
    const fetchFalso = vi.fn(async (req: Request) => {
      if (req.method === "PUT") enviados.push(await req.json())
      return json(PRECO)
    })
    const registrar = vi.fn()
    render(
      <PassoPreco
        cliente={criarCliente("http://api.local", fetchFalso)}
        lojaId={LOJA}
        aoSalvar={vi.fn()}
        registrarSalvar={registrar}
      />,
    )
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
    // usa o salvar registrado por último: o primeiro pode ser de antes da carga terminar (instável no CI)
    const salvar = registrar.mock.calls.findLast(([, fn]) => fn)?.[1] as () => Promise<boolean>
    expect(await salvar()).toBe(true)
    expect(enviados).toHaveLength(1)
  })
})

describe("PassoPreco: regra do débito (cadastro 011)", () => {
  function regra() {
    return screen.getByRole("radiogroup", { name: /débito/i })
  }

  it("mostra a regra que veio da API e a devolve no PUT sem mexer", async () => {
    const { enviados } = preparar({ ...PRECO, regra_debito: "normal", desconto_debito_pct: "0.00" })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(within(regra()).getByRole("radio", { name: /preço normal/i })).toBeChecked()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ regra_debito: "normal", desconto_debito_pct: 0 })
  })

  it("o campo de % só aparece com a regra desconto", async () => {
    preparar({ ...PRECO, regra_debito: "com_taxa", desconto_debito_pct: "0.00" })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(within(regra()).getByRole("radio", { name: /com a taxa/i })).toBeChecked()
    expect(screen.queryByRole("textbox", { name: /desconto no débito/i })).not.toBeInTheDocument()
    await userEvent.click(within(regra()).getByRole("radio", { name: /desconto de/i }))
    expect(screen.getByRole("textbox", { name: /desconto no débito/i })).toBeInTheDocument()
  })

  it("desconto de 3%: o PUT leva regra_debito=desconto e desconto_debito_pct=3", async () => {
    const { enviados } = preparar({ ...PRECO, regra_debito: "com_taxa", desconto_debito_pct: "0.00" })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await userEvent.click(within(regra()).getByRole("radio", { name: /desconto de/i }))
    await userEvent.type(screen.getByRole("textbox", { name: /desconto no débito/i }), "3")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ regra_debito: "desconto", desconto_debito_pct: 3 })
  })

  it("carrega o desconto salvo e, ao trocar para outra regra, manda 0", async () => {
    const { enviados } = preparar({ ...PRECO, regra_debito: "desconto", desconto_debito_pct: "3.00" })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.getByRole("textbox", { name: /desconto no débito/i })).toHaveValue("3")
    await userEvent.click(within(regra()).getByRole("radio", { name: /preço normal/i }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ regra_debito: "normal", desconto_debito_pct: 0 })
  })

  it("mostra o erro da API no percentual do débito", async () => {
    preparar({ ...PRECO, regra_debito: "desconto", desconto_debito_pct: "3.00" }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "desconto_debito_pct", mensagem: "Informe o desconto do débito." }] },
    }))
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Informe o desconto do débito.")).toBeInTheDocument()
  })


  it("com o débito desligado nas formas de pagamento, a regra não aparece e o PUT mantém o que veio", async () => {
    const { enviados } = preparar(
      { ...PRECO, regra_debito: "desconto", desconto_debito_pct: "3.00" },
      undefined,
      { status: 200, corpo: { aceita_debito: false } },
    )
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await vi.waitFor(() => expect(screen.queryByRole("radiogroup", { name: /débito/i })).not.toBeInTheDocument())
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ regra_debito: "desconto", desconto_debito_pct: 3 })
  })

  it("com o débito ligado a regra aparece", async () => {
    preparar(PRECO, undefined, { status: 200, corpo: { aceita_debito: true } })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(regra()).toBeInTheDocument()
  })

  it("sem dado das formas de pagamento (erro), a regra aparece como antes", async () => {
    preparar(PRECO, undefined, { status: 500, corpo: {} })
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(regra()).toBeInTheDocument()
  })
})

describe("PassoPreco: parcelas sem juros até (spec 015)", () => {
  const CAMPO = { name: "Parcelas sem juros até" }

  it("mostra o valor salvo e o devolve no PUT", async () => {
    const { enviados } = preparar({ ...PRECO, sem_juros_ate: 3 })
    expect(await screen.findByRole("textbox", CAMPO)).toHaveValue("3")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ sem_juros_ate: 3 })
  })

  it("resposta sem o campo (API antiga) abre em 1", async () => {
    preparar()
    expect(await screen.findByRole("textbox", CAMPO)).toHaveValue("1")
  })

  it("edita e salva o novo número", async () => {
    const { enviados } = preparar()
    const campo = await screen.findByRole("textbox", CAMPO)
    await userEvent.clear(campo)
    await userEvent.type(campo, "4")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ sem_juros_ate: 4 })
  })

  it("fica desabilitado quando a loja não repassa a taxa e o PUT manda 1", async () => {
    const { enviados } = preparar({ ...PRECO, repassa_taxa: false, sem_juros_ate: 1 })
    expect(await screen.findByRole("textbox", CAMPO)).toBeDisabled()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(enviados).toHaveLength(1))
    expect(enviados[0]).toMatchObject({ repassa_taxa: false, sem_juros_ate: 1 })
  })

  it("habilita e desabilita junto com a resposta de repasse da taxa", async () => {
    preparar()
    const campo = await screen.findByRole("textbox", CAMPO)
    expect(campo).toBeEnabled()
    await userEvent.click(
      within(grupo(/repassa a taxa/i)).getByRole("radio", { name: "Não" }),
    )
    expect(campo).toBeDisabled()
    await userEvent.click(
      within(grupo(/repassa a taxa/i)).getByRole("radio", { name: "Sim" }),
    )
    expect(campo).toBeEnabled()
  })

  it("mostra o erro da API no campo (acima do máximo de parcelas)", async () => {
    preparar({ ...PRECO, sem_juros_ate: 20 }, () => ({
      status: 422,
      corpo: {
        erros: [
          { caminho: "sem_juros_ate", mensagem: "Parcelas sem juros não pode passar do máximo de parcelas." },
        ],
      },
    }))
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(
      await screen.findByText("Parcelas sem juros não pode passar do máximo de parcelas."),
    ).toBeInTheDocument()
  })
})

describe("PassoPreco: Como o cliente vai ver (spec 019)", () => {
  it("mostra o cartão com o exemplo calculado pela API a partir do formulário, sem salvar", async () => {
    const { exemplos, enviados } = preparar()
    expect(await screen.findByRole("heading", { name: "Como o cliente vai ver" })).toBeInTheDocument()
    expect(await screen.findByText(/R\$\s2\.850,00/)).toBeInTheDocument()
    expect(exemplos[0]).toMatchObject({ max_parcelas: 12, desconto_teto: 100, preco_exemplo: 3000 })
    expect(enviados).toHaveLength(0)
  })

  it("mudar o Pix no formulário recalcula o exemplo com o corpo da tela", async () => {
    const { exemplos } = preparar(PRECO, undefined, undefined, (corpo) => ({
      status: 200,
      corpo: { ...EXEMPLO, pix: corpo.desconto_pix_valor === 5 ? "2850.00" : "3100.00" },
    }))
    await screen.findByText(/R\$\s3\.100,00/)
    await userEvent.click(within(grupo(/desconto no pix/i)).getByRole("radio", { name: "Percentual (%)" }))
    await userEvent.type(screen.getByLabelText("Desconto Pix (%)"), "5")
    expect(await screen.findByText(/R\$\s2\.850,00/, undefined, { timeout: 3000 })).toBeInTheDocument()
    expect(exemplos.at(-1)).toMatchObject({ desconto_pix_tipo: "percentual", desconto_pix_valor: 5 })
  })

  it("422 da rota de exemplo mostra a mensagem de ajustar, sem números", async () => {
    preparar(PRECO, undefined, undefined, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "max_parcelas", mensagem: "Informe de 1 a 21 parcelas." }] },
    }))
    expect(await screen.findByText("Ajuste os campos destacados para ver o exemplo")).toBeInTheDocument()
  })

  it("a explicação das parcelas sem juros fica atrás do '?' e a dica visível é uma frase", async () => {
    preparar()
    await screen.findByRole("textbox", { name: "Parcelas sem juros até" })
    expect(screen.queryByText(/Use 1 se a loja não parcela sem juros/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Parcelas sem juros até" }))
    expect(screen.getByText(/Use 1 se a loja não parcela sem juros/)).toBeInTheDocument()
  })

  it("os rótulos de ajuda na tela são distintos", async () => {
    preparar()
    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    const nomes = screen.getAllByRole("button", { name: /^Ajuda:/ }).map((b) => b.getAttribute("aria-label"))
    expect(new Set(nomes).size).toBe(nomes.length)
  })
})
