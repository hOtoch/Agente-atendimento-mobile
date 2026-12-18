import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { TEXTO_ACEITE, apiEnvio, versao } from "@/features/perfil-atendimento/testes"

import { ESTADO, LOJA, apiFalsa, estadoFalso } from "./api-falsa"
import { Onboarding } from "./onboarding"
import type { RespostasNegocio } from "./passos"

let params = new URLSearchParams()
const replace = vi.fn()

const recarregarIdentidade = vi.fn(async () => {})
vi.mock("@/lib/sessao/sessao", () => ({ useSessao: () => ({ recarregarIdentidade }), usePodeAgir: () => true }))

vi.mock("next/navigation", () => ({
  useSearchParams: () => params,
  usePathname: () => "/onboarding",
  useRouter: () => ({ replace, push: replace }),
}))

beforeEach(() => {
  params = new URLSearchParams()
  replace.mockReset()
})

/** A trilha de etapas, à esquerda (no celular, a barra "Etapa N de 11"). */
function trilha() {
  return screen.getByRole("navigation", { name: "Etapas do onboarding" })
}

/** O botão de uma etapa na trilha, pelo rótulo (o botão do celular começa por "Etapa N de 11"). */
function etapa(rotulo: string) {
  return within(trilha()).getByRole("button", { name: new RegExp(`^${rotulo}`) })
}

describe("Onboarding: trilha de etapas e progresso", () => {
  it("trilha: 11 etapas em 3 capítulos com o estado, 'N de 10 prontas', nenhum tablist", async () => {
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: {
        corpo: estadoFalso({
          abas: { negocio: { completa: true }, loja: { completa: true }, taxas: { adiada: true } },
        }),
      },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("heading", { level: 2, name: "Vendedores e distribuição" })
    const nav = trilha()
    expect(within(nav).getByText("3 de 10 prontas")).toBeInTheDocument()
    expect(within(nav).getByRole("progressbar", { name: "Etapas prontas" })).toHaveAttribute(
      "aria-valuetext",
      "3 de 10",
    )

    const grupos = within(nav).getAllByRole("list")
    expect(grupos).toHaveLength(3)
    expect(within(nav).getByText("Sua loja")).toBeInTheDocument()
    expect(within(nav).getByText("Suas regras")).toBeInTheDocument()
    expect(within(nav).getByText("Conectar")).toBeInTheDocument()
    expect(within(grupos[0]).getAllByRole("listitem")).toHaveLength(4)
    expect(within(grupos[1]).getAllByRole("listitem")).toHaveLength(5)
    expect(within(grupos[2]).getAllByRole("listitem")).toHaveLength(2)
    expect(etapa("Negócio")).toHaveTextContent("Feita")
    expect(etapa("Vendedores")).toHaveTextContent("Agora")
    expect(etapa("Taxas")).toHaveTextContent("Na reunião")
    expect(etapa("Preço")).toHaveTextContent("Falta")
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument()
    expect(screen.queryByRole("tab")).not.toBeInTheDocument()
  })

  it("trilha: a etapa aberta leva aria-current, as feitas e a opcional têm a palavra do estado", async () => {
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: {
        corpo: estadoFalso({ abas: { negocio: { completa: true }, loja: { completa: true } } }),
      },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { level: 2, name: "Vendedores e distribuição" })

    expect(within(trilha()).getAllByRole("listitem")).toHaveLength(11)
    expect(etapa("Negócio")).toHaveTextContent("Feita")
    expect(etapa("Loja")).toHaveTextContent("Feita")
    expect(etapa("Vendedores")).toHaveTextContent("Agora")
    expect(etapa("Vendedores")).toHaveAttribute("aria-current", "step")
    expect(etapa("Negócio")).not.toHaveAttribute("aria-current")
    expect(etapa("Atendimento")).toHaveTextContent("opcional")
    expect(screen.getAllByText("opcional")).toHaveLength(1)
  })

  it("trilha: etapa adiada aparece como 'Na reunião'; a aberta continua 'Agora'", async () => {
    params = new URLSearchParams("passo=taxas")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { taxas: { adiada: true } } }) },
      [`GET /lojas/${LOJA}/config/taxas`]: { corpo: { taxas: [] } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { level: 2, name: "Taxas da maquininha" })

    expect(etapa("Taxas")).toHaveTextContent("Agora")
    expect(etapa("Taxas")).toHaveAttribute("aria-current", "step")
    // Sai da etapa: a adiada vira "Na reunião" (não "Feita").
    expect(etapa("Preço")).toHaveTextContent("Falta")
    await userEvent.click(etapa("Preço"))
    await waitFor(() => expect(etapa("Taxas")).toHaveTextContent("Na reunião"))
  })

  it("sem cartões de capítulo nem botões de etapa no topo: só a trilha e o título da etapa", async () => {
    const { cliente } = apiFalsa({ [`GET ${ESTADO}`]: { corpo: estadoFalso() } })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { level: 2, name: "Sobre o seu negócio" })
    expect(screen.queryByRole("list", { name: "Capítulos do onboarding" })).not.toBeInTheDocument()
    expect(screen.queryByRole("navigation", { name: /^Etapas de / })).not.toBeInTheDocument()
    expect(screen.queryByRole("progressbar", { name: /progresso do onboarding/i })).not.toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: /bem-vindo/i })).not.toBeInTheDocument()
    expect(screen.getAllByRole("navigation", { name: "Etapas do onboarding" })).toHaveLength(1)
  })

  it("a etapa tem um título (h2) com o '?' que abre a descrição; a linha de apoio não fica à vista", async () => {
    const { cliente } = apiFalsa({ [`GET ${ESTADO}`]: { corpo: estadoFalso() } })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { level: 2, name: "Sobre o seu negócio" })
    expect(screen.queryByText("Conte como a loja funciona hoje.")).not.toBeInTheDocument()
    const ajuda = screen.getByRole("button", { name: "Ajuda: Sobre o seu negócio" })
    expect(ajuda).toHaveAttribute("aria-expanded", "false")
    await user.click(ajuda)
    expect(ajuda).toHaveAttribute("aria-expanded", "true")
    expect(screen.getByText("Conte como a loja funciona hoje.")).toBeInTheDocument()
    await user.click(ajuda)
    expect(screen.queryByText("Conte como a loja funciona hoje.")).not.toBeInTheDocument()
  })

  it("sem ?passo= abre a primeira aba pendente", async () => {
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: {
        corpo: estadoFalso({ abas: { negocio: { completa: true }, loja: { completa: true } } }),
      },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByRole("heading", { name: "Vendedores e distribuição", level: 2 })).toBeInTheDocument()
    expect(etapa("Vendedores")).toHaveAttribute("aria-current", "step")
  })

  it("?passo= abre a aba pedida; valor desconhecido cai na primeira pendente", async () => {
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/whatsapp/status`]: { corpo: { status: "desconectado" } },
    })
    params = new URLSearchParams("passo=whatsapp")
    const { unmount } = render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("heading", { name: "Conectar WhatsApp", level: 2 })).toBeInTheDocument()
    unmount()

    params = new URLSearchParams("passo=teste")
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("heading", { name: "Sobre o seu negócio", level: 2 })).toBeInTheDocument()
    expect(etapa("Negócio")).toHaveAttribute("aria-current", "step")
  })

  it("?passo=taxas abre a etapa Taxas na trilha", async () => {
    params = new URLSearchParams("passo=taxas")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/taxas`]: { corpo: { taxas: [] } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("heading", { name: "Taxas da maquininha", level: 2 })).toBeInTheDocument()
    const atual = within(trilha()).getByRole("button", { current: "step" })
    expect(atual).toHaveTextContent("Taxas")
    expect(
      screen.getByRole("button", { name: /Etapa 7 de 11 · Taxas/ }),
    ).toHaveAttribute("aria-expanded", "false")
  })

  it("não carregou: mostra o erro", async () => {
    const { cliente } = apiFalsa({ [`GET ${ESTADO}`]: { status: 500, corpo: { erros: [] } } })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("alert")).toHaveTextContent(/não foi possível carregar/i)
  })
})

describe("Onboarding: navegação", () => {
  const rotas = (extra = {}) => ({
    [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { negocio: { completa: true }, loja: { completa: true } } }) },
    [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
    [`GET /lojas/${LOJA}/config/perfil`]: { corpo: null },
    [`GET /lojas/${LOJA}/config/regras-preco`]: { corpo: null },
    ...extra,
  })

  it("clicar numa etapa da trilha abre a etapa e guarda o passo na URL", async () => {
    const { cliente } = apiFalsa(rotas())
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("heading", { name: "Vendedores e distribuição", level: 2 })
    await user.click(etapa("Loja"))

    expect(await screen.findByRole("heading", { name: "Dados da loja", level: 2 })).toBeInTheDocument()
    expect(etapa("Loja")).toHaveAttribute("aria-current", "step")
    expect(replace).toHaveBeenCalledWith("/onboarding?passo=loja", { scroll: false })
  })

  it("Salvar e continuar pula a opcional (Vendedores vai para Preço) e Voltar leva à anterior da trilha (Loja)", async () => {
    const { cliente } = apiFalsa(
      rotas({ [`GET /lojas/${LOJA}/perfil-atendimento`]: { corpo: { ativo: false, vigente: null, recusada: null, texto_aceite: TEXTO_ACEITE } } }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("heading", { name: "Vendedores e distribuição", level: 2 })
    await user.click(await screen.findByRole("button", { name: "Salvar e continuar" }))
    expect(await screen.findByRole("heading", { name: "Regras de preço", level: 2 })).toBeInTheDocument()
    expect(replace).toHaveBeenLastCalledWith("/onboarding?passo=preco", { scroll: false })

    await user.click(screen.getByRole("button", { name: "Voltar" }))
    expect(replace).toHaveBeenLastCalledWith("/onboarding?passo=atendimento", { scroll: false })
    expect(await screen.findByRole("heading", { name: "Como sua loja atende", level: 2 })).toBeInTheDocument()
  })

  it("Atendimento: Pular por agora vai para Preço (o capítulo muda para Suas regras)", async () => {
    params = new URLSearchParams("passo=atendimento")
    const { cliente } = apiFalsa(
      rotas({ [`GET /lojas/${LOJA}/perfil-atendimento`]: { corpo: { ativo: false, vigente: null, recusada: null, texto_aceite: TEXTO_ACEITE } } }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("button", { name: "Pular por agora" }))
    expect(replace).toHaveBeenCalledWith("/onboarding?passo=preco", { scroll: false })
    expect(await screen.findByRole("heading", { name: "Regras de preço", level: 2 })).toBeInTheDocument()
    expect(etapa("Preço")).toHaveAttribute("aria-current", "step")
  })

  it("Voltar da primeira etapa de um capítulo volta para a última do anterior", async () => {
    params = new URLSearchParams("passo=preco")
    const { cliente } = apiFalsa(
      rotas({ [`GET /lojas/${LOJA}/perfil-atendimento`]: { corpo: { ativo: false, vigente: null, recusada: null, texto_aceite: TEXTO_ACEITE } } }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("heading", { name: "Regras de preço", level: 2 })
    await user.click(screen.getByRole("button", { name: "Voltar" }))
    expect(replace).toHaveBeenCalledWith("/onboarding?passo=atendimento", { scroll: false })
  })

  it("na primeira aba o Voltar fica desabilitado; Negócio não repete a lista do que falta (a pergunta já mostra)", async () => {
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: {
        corpo: estadoFalso({ abas: { negocio: { pendencias: ["falta responder: Ticket médio da loja"] } } }),
      },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("button", { name: "Voltar" })).toBeDisabled()
    expect(screen.queryByText(/falta responder: ticket médio da loja/i)).not.toBeInTheDocument()
  })

  it("uma pendência aparece inteira; várias viram 'Faltam N itens' com a lista no ?", async () => {
    const um = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { preco: { completa: true }, pagamento: { pendencias: ["Informe a chave Pix"] } } }) },
    })
    const { unmount } = render(<Onboarding cliente={um.cliente} lojaId={LOJA} />)
    await userEvent.click(await screen.findByRole("button", { name: /^Pagamento/ }))
    expect(await screen.findByText("Informe a chave Pix")).toBeInTheDocument()
    unmount()

    const varios = apiFalsa({
      [`GET ${ESTADO}`]: {
        corpo: estadoFalso({
          abas: { preco: { completa: true }, pagamento: { pendencias: ["Informe a chave Pix", "Escolha as formas"] } },
        }),
      },
    })
    render(<Onboarding cliente={varios.cliente} lojaId={LOJA} />)
    await userEvent.click(await screen.findByRole("button", { name: /^Pagamento/ }))
    expect(await screen.findByText("Faltam 2 itens nesta etapa.")).toBeInTheDocument()
    expect(screen.queryByText("Escolha as formas")).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: O que falta nesta etapa" }))
    expect(screen.getByText("Escolha as formas")).toBeInTheDocument()
  })

  it("Salvar e continuar na aba Negócio salva e abre a próxima aba", async () => {
    let salvo: unknown = null
    // Negócio todo respondido: a aba abre na última pergunta, onde está o "Salvar e continuar".
    const respondido = {
      atendimentos_mes: "ate_100",
      ticket_medio: "de_1500_a_3000",
      vendedores: "de_2_a_5",
      erp: "nenhum",
      condicao: "ambos",
      aceita_troca: true,
      marcas: ["apple"],
      canais: ["whatsapp"],
      objetivos: ["responder_rapido"],
      desafio: "Responder rápido.",
    } satisfies RespostasNegocio
    const completo = estadoFalso({ negocio: respondido, abas: { negocio: { completa: true } } })
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: () => ({ corpo: salvo ? completo : estadoFalso({ negocio: respondido }) }),
      [`PUT ${ESTADO}/negocio`]: async (req) => {
        salvo = await req.json()
        return { corpo: completo }
      },
      [`GET /lojas/${LOJA}/config/perfil`]: { corpo: null },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).toMatchObject({ atendimentos_mes: "ate_100" }))
    expect(await screen.findByRole("heading", { name: "Dados da loja", level: 2 })).toBeInTheDocument()
    expect(replace).toHaveBeenCalledWith("/onboarding?passo=loja", { scroll: false })
    await waitFor(() => expect(etapa("Negócio")).toHaveTextContent("Feita"))
  })
})

describe("Onboarding: a aba trocada recarrega o estado", () => {
  it("trocar de aba busca o estado de novo (ex.: WhatsApp conectado)", async () => {
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { level: 2, name: "Sobre o seu negócio" })
    const gets = () => chamadas.filter((c) => c.method === "GET" && c.url.endsWith("/onboarding")).length
    expect(gets()).toBe(1)
    await user.click(etapa("Vendedores"))
    await waitFor(() => expect(gets()).toBe(2))
  })
})

const LINHA_TROCA = {
  marca: "Apple",
  modelo: "iPhone 16",
  capacidade_gb: 128,
  valor_sem_detalhes: "3100.00",
  desconto_tela: "600.00",
  desconto_tela_sem: false,
  desconto_traseira: "300.00",
  desconto_traseira_sem: false,
  desconto_carcaca: "0.00",
  desconto_carcaca_sem: false,
  desconto_bateria: "190.00",
  desconto_bateria_sem: false,
  limite_bateria_pct: 80,
}

function trocaComDuasLinhas() {
  return { tabela_troca: [LINHA_TROCA, { ...LINHA_TROCA, modelo: "iPhone 15", valor_sem_detalhes: "2500.00" }] }
}

describe("Onboarding: tabela de troca (grade editável)", () => {
  it("edita uma célula e salva com PUT; depois atualiza o checklist", async () => {
    params = new URLSearchParams("passo=troca")
    let salvo: unknown = null
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: trocaComDuasLinhas() },
      [`PUT /lojas/${LOJA}/config/troca`]: async (req) => {
        salvo = await req.json()
        return { corpo: salvo }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const campo = await screen.findByLabelText("Valor sem detalhes (R$), linha 2")
    expect(campo).toHaveValue("2500")
    await user.clear(campo)
    await user.type(campo, "2600,50")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).not.toBeNull())
    const corpo = salvo as { tabela_troca: Record<string, unknown>[] }
    expect(corpo.tabela_troca).toHaveLength(2)
    expect(corpo.tabela_troca[1]).toMatchObject({ modelo: "iPhone 15", valor_sem_detalhes: 2600.5 })
    expect(corpo.tabela_troca[0]).toMatchObject({ desconto_tela: 600, desconto_tela_sem: false })
    await waitFor(() =>
      expect(chamadas.filter((c) => c.method === "GET" && c.url.endsWith("/onboarding"))).toHaveLength(2),
    )
  })

  it("a caixa de mostrar o valor do usado vem desmarcada e vai no PUT quando o dono marca", async () => {
    params = new URLSearchParams("passo=troca")
    let salvo: unknown = null
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: { ...trocaComDuasLinhas(), mostrar_valor_troca: false } },
      [`PUT /lojas/${LOJA}/config/troca`]: async (req) => {
        salvo = await req.json()
        return { corpo: salvo }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const caixa = await screen.findByRole("checkbox", {
      name: "Mostrar ao cliente quanto vale o aparelho da troca",
    })
    expect(caixa).not.toBeChecked()
    await user.click(caixa)
    expect(caixa).toBeChecked()
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).not.toBeNull())
    const corpo = salvo as { mostrar_valor_troca: boolean; tabela_troca: unknown[] }
    expect(corpo.mostrar_valor_troca).toBe(true)
    expect(corpo.tabela_troca).toHaveLength(2)
  })

  it("a caixa vem marcada quando a loja já escolheu mostrar e desmarcar manda false", async () => {
    params = new URLSearchParams("passo=troca")
    let salvo: unknown = null
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: { ...trocaComDuasLinhas(), mostrar_valor_troca: true } },
      [`PUT /lojas/${LOJA}/config/troca`]: async (req) => {
        salvo = await req.json()
        return { corpo: salvo }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const caixa = await screen.findByRole("checkbox", {
      name: "Mostrar ao cliente quanto vale o aparelho da troca",
    })
    expect(caixa).toBeChecked()
    await user.click(caixa)
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).not.toBeNull())
    expect((salvo as { mostrar_valor_troca: boolean }).mostrar_valor_troca).toBe(false)
  })

  it("sem mexer na caixa, o PUT não manda a opção (o servidor mantém o valor gravado)", async () => {
    params = new URLSearchParams("passo=troca")
    let salvo: unknown = null
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: { ...trocaComDuasLinhas(), mostrar_valor_troca: true } },
      [`PUT /lojas/${LOJA}/config/troca`]: async (req) => {
        salvo = await req.json()
        return { corpo: salvo }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const campo = await screen.findByLabelText("Valor sem detalhes (R$), linha 2")
    await user.clear(campo)
    await user.type(campo, "2700")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).not.toBeNull())
    expect(salvo).not.toHaveProperty("mostrar_valor_troca")
  })

  it("resposta sem a opção (API antiga) deixa a caixa desmarcada", async () => {
    params = new URLSearchParams("passo=troca")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: trocaComDuasLinhas() },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(
      await screen.findByRole("checkbox", { name: "Mostrar ao cliente quanto vale o aparelho da troca" }),
    ).not.toBeChecked()
  })

  it("erro de validação da API aparece na célula certa (linha e coluna)", async () => {
    params = new URLSearchParams("passo=troca")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: trocaComDuasLinhas() },
      [`PUT /lojas/${LOJA}/config/troca`]: {
        status: 422,
        corpo: {
          erros: [{ caminho: "tabela_troca[1].desconto_tela", mensagem: "Desconto maior que o valor base." }],
        },
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByLabelText("Desconto tela, linha 2")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    const celula = await screen.findByLabelText("Desconto tela, linha 2")
    await waitFor(() => expect(celula).toHaveAttribute("aria-invalid", "true"))
    expect(celula).toHaveAccessibleDescription("Desconto maior que o valor base.")
    expect(screen.getByLabelText("Desconto tela, linha 1")).not.toHaveAttribute("aria-invalid")
    expect(screen.getByLabelText("Valor sem detalhes (R$), linha 2")).not.toHaveAttribute("aria-invalid")
  })

  it("erro de taxas na API vai para a célula da bandeira correta", async () => {
    params = new URLSearchParams("passo=taxas")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/taxas`]: {
        corpo: {
          taxas: [
            { chave: 1, bandeira: "mastercard", taxa_pct: "3.10" },
            { chave: 1, bandeira: "visa", taxa_pct: "3.20" },
            { chave: 2, bandeira: "mastercard", taxa_pct: "4.00" },
          ],
        },
      },
      [`PUT /lojas/${LOJA}/config/taxas`]: {
        status: 422,
        corpo: { erros: [{ caminho: "taxas[2].taxa_pct", mensagem: "Taxa deve estar entre 0 e 100 (%)." }] },
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByLabelText("Mastercard, linha 1")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    // item 2 enviado = (linha 2, Mastercard): 1x mastercard, 1x visa, 2x mastercard
    await waitFor(() =>
      expect(screen.getByLabelText("Mastercard, linha 2")).toHaveAttribute("aria-invalid", "true"),
    )
    expect(screen.getByLabelText("Visa, linha 1")).not.toHaveAttribute("aria-invalid")
  })
})

describe("Onboarding: vendedores e percentuais", () => {
  const VENDEDORES = {
    vendedores: [
      { id: "11111111-1111-4111-8111-111111111111", nome: "Ana", telefone: null, peso_percentual: "60.00", ativo: true },
      { id: "22222222-2222-4222-8222-222222222222", nome: "Bruno", telefone: null, peso_percentual: "40.00", ativo: true },
    ],
  }

  it("não salva quando a soma dos % não dá 100 e mostra quanto falta", async () => {
    params = new URLSearchParams("passo=vendedores")
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: VENDEDORES },
      [`PUT /lojas/${LOJA}/config/vendedores`]: { corpo: VENDEDORES },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const bruno = await screen.findByLabelText("Percentual (%), linha 2")
    expect(screen.getByText(/soma: 100%/i)).toBeInTheDocument()
    await user.clear(bruno)
    await user.type(bruno, "30")
    expect(screen.getByText(/soma: 90%/i)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    expect(await screen.findByRole("alert")).toHaveTextContent(/somar 100/i)
    expect(chamadas.some((c) => c.method === "PUT")).toBe(false)
  })

  it("com soma 100 envia a lista mantendo o id dos existentes e criando os novos", async () => {
    params = new URLSearchParams("passo=vendedores")
    let corpoPut: { vendedores: Record<string, unknown>[] } | null = null
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: VENDEDORES },
      [`PUT /lojas/${LOJA}/config/vendedores`]: async (req) => {
        corpoPut = await req.json()
        return { corpo: VENDEDORES }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const bruno = await screen.findByLabelText("Percentual (%), linha 2")
    await user.clear(bruno)
    await user.type(bruno, "30")
    await user.click(screen.getByRole("button", { name: "Adicionar vendedor" }))
    await user.type(screen.getByLabelText("Nome, linha 3"), "Carla")
    await user.type(screen.getByLabelText("Percentual (%), linha 3"), "10")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(corpoPut).not.toBeNull())
    const lista = corpoPut!.vendedores
    expect(lista.map((v) => v.nome)).toEqual(["Ana", "Bruno", "Carla"])
    expect(lista[0].id).toBe("11111111-1111-4111-8111-111111111111")
    expect(lista[2].id).toBeNull()
    expect(lista.map((v) => v.peso_percentual)).toEqual([60, 30, 10])
  })

  it("erro do servidor no percentual cai na célula da linha", async () => {
    params = new URLSearchParams("passo=vendedores")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: VENDEDORES },
      [`PUT /lojas/${LOJA}/config/vendedores`]: {
        status: 422,
        corpo: { erros: [{ caminho: "vendedores[1].nome", mensagem: "Informe o nome do vendedor." }] },
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Nome, linha 2")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    await waitFor(() => expect(screen.getByLabelText("Nome, linha 2")).toHaveAttribute("aria-invalid", "true"))
    expect(screen.getByLabelText("Nome, linha 1")).not.toHaveAttribute("aria-invalid")
  })
})

describe("Onboarding: vendedores do ERP", () => {
  it("importar do ERP recarrega a grade com os vendedores novos (peso 0) e o checklist", async () => {
    params = new URLSearchParams("passo=vendedores")
    const importado = {
      vendedores: [
        {
          id: "33333333-3333-4333-8333-333333333333",
          nome: "Fulano de Tal",
          telefone: null,
          peso_percentual: "0.00",
          ativo: true,
          codigo_erp: "9",
        },
      ],
    }
    let importou = false
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/vendedores`]: () => ({ corpo: importou ? importado : { vendedores: [] } }),
      [`POST /lojas/${LOJA}/vendedores/importar-erp`]: () => {
        importou = true
        return { corpo: { criados: 1, atualizados: 0, desativados: 0, sem_alteracao: 0 } }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByText(/nenhuma linha ainda/i)
    await user.click(screen.getByRole("button", { name: "Importar do ERP" }))

    expect(await screen.findByDisplayValue("Fulano de Tal")).toBeInTheDocument()
    expect(screen.getByLabelText("Percentual (%), linha 1")).toHaveValue("0")
    expect(screen.getByRole("status")).toHaveTextContent("1 criado")
    const gets = (fim: string) => chamadas.filter((c) => c.method === "GET" && c.url.endsWith(fim))
    expect(gets("/config/vendedores")).toHaveLength(2)
    expect(gets("/onboarding").length).toBeGreaterThanOrEqual(2)
  })

  it("só o passo de vendedores oferece a importação do ERP", async () => {
    params = new URLSearchParams("passo=taxas")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/taxas`]: { corpo: { taxas: [] } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { name: "Taxas da maquininha", level: 2 })
    expect(screen.queryByRole("button", { name: "Importar do ERP" })).not.toBeInTheDocument()
  })
})

describe("Onboarding: importar planilha", () => {
  function arquivo() {
    return new File(["xlsx"], "troca.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    })
  }

  it("valida primeiro e lista os erros por célula, sem oferecer aplicar", async () => {
    params = new URLSearchParams("passo=troca")
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: trocaComDuasLinhas() },
      [`POST /lojas/${LOJA}/importar/troca`]: {
        status: 422,
        corpo: {
          ok: false,
          erros: [{ caminho: "troca!D7", mensagem: "Desconto maior que o valor base." }],
          resumo: {},
        },
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByLabelText("Modelo, linha 1")
    await user.upload(screen.getByLabelText("Arquivo da planilha"), arquivo())

    const lista = await screen.findByRole("list", { name: /erros da planilha/i })
    const item = within(lista).getByRole("listitem")
    expect(item).toHaveTextContent("linha 7")
    expect(item).toHaveTextContent("Desconto tela")
    expect(item).toHaveTextContent("D7")
    expect(item).toHaveTextContent("Desconto maior que o valor base.")
    expect(screen.queryByRole("button", { name: /aplicar importação/i })).not.toBeInTheDocument()
    const post = chamadas.find((c) => c.method === "POST")!
    expect(new URL(post.url).searchParams.get("modo")).toBe("validar")
  })

  it("planilha válida: mostra o resumo e só grava ao aplicar; depois recarrega a grade", async () => {
    params = new URLSearchParams("passo=troca")
    const modos: string[] = []
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/troca`]: { corpo: trocaComDuasLinhas() },
      [`POST /lojas/${LOJA}/importar/troca`]: (req) => {
        modos.push(new URL(req.url).searchParams.get("modo") ?? "")
        return { corpo: { ok: true, erros: [], resumo: { linhas: 12, apple: 12, outras_marcas: 0 } } }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByLabelText("Modelo, linha 1")
    await user.upload(screen.getByLabelText("Arquivo da planilha"), arquivo())
    expect(await screen.findByText(/planilha válida/i)).toBeInTheDocument()
    expect(screen.getByText(/12 linhas/i)).toBeInTheDocument()
    expect(modos).toEqual(["validar"])

    await user.click(screen.getByRole("button", { name: /aplicar importação/i }))
    await waitFor(() => expect(modos).toEqual(["validar", "aplicar"]))
    await waitFor(() =>
      expect(chamadas.filter((c) => c.method === "GET" && c.url.endsWith("/config/troca"))).toHaveLength(2),
    )
    expect(screen.queryByRole("button", { name: /aplicar importação/i })).not.toBeInTheDocument()
  })

  it("oferece o download do modelo vazio", async () => {
    params = new URLSearchParams("passo=estoque")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/estoque`]: { corpo: { estoque: [], origem: "loja" } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    const link = await screen.findByRole("link", { name: /baixar modelo/i })
    expect(link.getAttribute("href")).toMatch(/\/modelos\/estoque$/)
  })

  it("estoque grande (ex.: vindo do ERP) é paginado de 50 em 50 e filtrável", async () => {
    const user = userEvent.setup()
    params = new URLSearchParams("passo=estoque")
    const estoque = Array.from({ length: 60 }, (_, i) => ({
      sku: `SKU-${i + 1}`,
      marca: "Apple",
      modelo: i < 5 ? "iPhone 13" : "iPhone 15",
      capacidade_gb: 128,
      cor: "Preto",
      condicao: "seminovo",
      preco_pix: "3000.00",
      quantidade: 1,
      bateria_pct: null,
    }))
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/estoque`]: { corpo: { estoque, origem: "loja" } },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    const grade = await screen.findByRole("table", { name: "Estoque" })
    expect(within(grade).getAllByRole("textbox", { name: /^SKU, linha/ })).toHaveLength(50)
    expect(screen.getByText("Mostrando 1–50 de 60")).toBeInTheDocument()

    await user.type(screen.getByRole("searchbox", { name: "Filtrar Estoque" }), "iphone 13")
    expect(within(grade).getAllByRole("textbox", { name: /^SKU, linha/ })).toHaveLength(5)
  }, 20_000)
})


describe("Onboarding: aba Pagamento", () => {
  it("mostra a pendência da API e o campo da chave Pix", async () => {
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: {
        corpo: estadoFalso({
          abas: { pagamento: { pendencias: ["O Pix está aceito, mas falta cadastrar a chave Pix."] } },
        }),
      },
      [`GET /lojas/${LOJA}/config/pagamento`]: {
        corpo: {
          aceita_pix: true,
          aceita_debito: true,
          aceita_credito: true,
          aceita_entrada_mais_credito: true,
          chave_pix_tipo: null,
          chave_pix: null,
          chave_pix_favorecido: null,
        },
      },
    })
    params = new URLSearchParams("passo=pagamento")
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByText(/falta cadastrar a chave pix/i)).toBeInTheDocument()
    expect(await screen.findByRole("textbox", { name: "Chave Pix" })).toBeInTheDocument()
  })
})

describe("Onboarding: adiar (vou ver isso na reunião)", () => {
  it("adiar: marcar na aba Taxas envia o conjunto inteiro de abas adiadas e completa a aba", async () => {
    params = new URLSearchParams("passo=taxas")
    let corpo: unknown = null
    const depois = estadoFalso({ abas: { troca: { adiada: true }, taxas: { adiada: true } } })
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { troca: { adiada: true } } }) },
      [`GET /lojas/${LOJA}/config/taxas`]: { corpo: { taxas: [] } },
      [`PUT ${ESTADO}/adiadas`]: async (req) => {
        corpo = await req.json()
        return { corpo: depois }
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("radio", { name: /vou ver isso na reunião/i }))

    await waitFor(() => expect(corpo).toEqual({ abas: ["troca", "taxas"] }))
    await waitFor(() => expect(within(trilha()).getByText("2 de 10 prontas")).toBeInTheDocument())
    expect(etapa("Troca")).toHaveTextContent("Na reunião")
  })
})

describe("Onboarding: rodapé Salvar e continuar nas abas de configuração", () => {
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

  it("Preço: Salvar e continuar faz o PUT e abre a próxima aba; o passo não tem botão Salvar", async () => {
    params = new URLSearchParams("passo=preco")
    let salvo: unknown = null
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/preco`]: { corpo: PRECO },
      [`PUT /lojas/${LOJA}/config/preco`]: async (req) => {
        salvo = await req.json()
        return { corpo: PRECO }
      },
      [`GET /lojas/${LOJA}/config/pagamento`]: { corpo: null },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).toMatchObject({ max_parcelas: 12 }))
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/onboarding?passo=pagamento", { scroll: false }))
  })

  it("Preço aberto, Pagamento feito e Taxas faltando: Salvar e continuar abre Taxas", async () => {
    params = new URLSearchParams("passo=preco")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { pagamento: { completa: true } } }) },
      [`GET /lojas/${LOJA}/config/preco`]: { corpo: PRECO },
      [`PUT /lojas/${LOJA}/config/preco`]: { corpo: PRECO },
      [`GET /lojas/${LOJA}/config/taxas`]: { corpo: { taxas: [] } },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/onboarding?passo=taxas", { scroll: false }))
    expect(await screen.findByRole("heading", { name: "Taxas da maquininha", level: 2 })).toBeInTheDocument()
  })

  it("Preço: erro 422 não avança e mostra o erro no campo", async () => {
    params = new URLSearchParams("passo=preco")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/preco`]: { corpo: PRECO },
      [`PUT /lojas/${LOJA}/config/preco`]: {
        status: 422,
        corpo: { erros: [{ caminho: "desconto_teto", mensagem: "O teto não pode ser negativo." }] },
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    expect(await screen.findByText("O teto não pode ser negativo.")).toBeInTheDocument()
    expect(replace).not.toHaveBeenCalled()
    expect(screen.getByRole("heading", { name: "Regras de preço", level: 2 })).toBeInTheDocument()
  })

  it("Loja: Salvar e continuar faz o PUT do perfil e abre a próxima aba", async () => {
    params = new URLSearchParams("passo=loja")
    let salvo = false
    const PERFIL = {
      nome_exibicao: "Loja X",
      tom_de_voz: "Amigável e acolhedor",
      endereco: "Rua A",
      whatsapp_contato: "11999990000",
      responder_em_audio: true,
      entrega_motoboy: false,
      comandos_cliente_ativos: true,
      horarios: {},
    }
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/perfil`]: { corpo: PERFIL },
      [`PUT /lojas/${LOJA}/config/perfil`]: () => {
        salvo = true
        return { corpo: PERFIL }
      },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("textbox", { name: "Nome da loja" })
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() => expect(salvo).toBe(true))
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/onboarding?passo=vendedores", { scroll: false }))
  })

  it("Vendedores: soma diferente de 100 não avança nem faz PUT", async () => {
    params = new URLSearchParams("passo=vendedores")
    const V = {
      vendedores: [
        { id: "11111111-1111-4111-8111-111111111111", nome: "Ana", telefone: null, peso_percentual: "60.00", ativo: true },
        { id: "22222222-2222-4222-8222-222222222222", nome: "Bruno", telefone: null, peso_percentual: "40.00", ativo: true },
      ],
    }
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: V },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    const bruno = await screen.findByLabelText("Percentual (%), linha 2")
    await user.clear(bruno)
    await user.type(bruno, "30")
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    expect(await screen.findByRole("alert")).toHaveTextContent(/somar 100/i)
    expect(chamadas.some((c) => c.method === "PUT")).toBe(false)
    expect(replace).not.toHaveBeenCalled()
  })

  it("grade sem alterações avança sem PUT; com 'vou ver na reunião' o rodapé é só Continuar", async () => {
    params = new URLSearchParams("passo=taxas")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { taxas: { adiada: true } } }) },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("button", { name: "Continuar" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Salvar e continuar" })).not.toBeInTheDocument()
  })

  function rotasEstoque(extra: Parameters<typeof apiFalsa>[0], origem: "loja" | "erp" = "loja") {
    return {
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/estoque`]: { corpo: { estoque: [], origem } },
      [`GET /lojas/${LOJA}/estoque/fotos`]: { corpo: { fotos: [] } },
      ...extra,
    }
  }

  it("Estoque: a etapa se chama 'Estoque e fotos' na trilha e no título", async () => {
    params = new URLSearchParams("passo=estoque")
    const { cliente } = apiFalsa(rotasEstoque({}))
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("heading", { level: 2, name: "Estoque e fotos" })
    expect(etapa("Estoque e fotos")).toBeInTheDocument()
    expect(screen.queryByText("Estoque e SKU")).not.toBeInTheDocument()
  })

  it("Estoque (loja sem ERP): planilha, grade e fotos, sem o mapeamento de SKU", async () => {
    params = new URLSearchParams("passo=estoque")
    const { cliente, chamadas } = apiFalsa(rotasEstoque({}))
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByRole("table", { name: "Estoque" })).toBeInTheDocument()
    expect(screen.getByText("Fotos dos aparelhos")).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Enviar a planilha modelo" })).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Mapeamento de SKU" })).not.toBeInTheDocument()
    expect(screen.queryByText("Abrir o Estoque")).not.toBeInTheDocument()
    expect(chamadas.some((c) => c.url.includes("mapeamento-sku"))).toBe(false)
    expect(chamadas.some((c) => c.url.includes("cadastro-erp"))).toBe(false)
  })

  it("Estoque (loja com ERP): quadro e fotos, sem a grade, a planilha nem o mapeamento", async () => {
    params = new URLSearchParams("passo=estoque")
    const estoque = Array.from({ length: 54 }, (_, i) => ({
      sku: `SKU-${i + 1}`,
      marca: "Apple",
      modelo: "iPhone 15",
      capacidade_gb: 128,
      cor: "Preto",
      condicao: "seminovo",
      preco_pix: "3000.00",
      quantidade: 1,
      bateria_pct: null,
    }))
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso() },
      [`GET /lojas/${LOJA}/config/estoque`]: { corpo: { estoque, origem: "erp" } },
      [`GET /lojas/${LOJA}/estoque/fotos`]: { corpo: { fotos: [] } },
      [`GET /lojas/${LOJA}/cadastro-erp`]: {
        corpo: {
          alertas: [],
          capacidades_gb: [],
          marcas: [],
          modelos_conhecidos: [],
          pendentes: [{ erp_id: "1" }],
          regras: {},
          ultima_sincronizacao_em: "2026-12-17T22:10:00Z",
          ultimo_status: "ok",
          vistos: null,
        },
      },
    })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByText("54 aparelhos no estoque")).toBeInTheDocument()
    expect(await screen.findByText("1 aparelho espera você")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Abrir o Estoque" })).toHaveAttribute("href", "/estoque-erp")
    expect(screen.getByText("Fotos dos aparelhos")).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Ver o estoque do ERP" })).toBeInTheDocument()
    expect(screen.queryByRole("radio", { name: "Enviar a planilha modelo" })).not.toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Estoque" })).not.toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Mapeamento de SKU" })).not.toBeInTheDocument()
    expect(chamadas.some((c) => c.url.includes("mapeamento-sku"))).toBe(false)
  })

  it("Estoque: falha ao ler a origem mostra o aviso e 'Tentar de novo' busca outra vez", async () => {
    params = new URLSearchParams("passo=estoque")
    let tentativas = 0
    const { cliente } = apiFalsa(
      rotasEstoque({
        [`GET /lojas/${LOJA}/config/estoque`]: () => {
          tentativas += 1
          return tentativas <= 1
            ? { status: 500, corpo: { erros: [{ caminho: "x", mensagem: "falhou" }] } }
            : { corpo: { estoque: [], origem: "loja" } }
        },
      }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByText("Não foi possível carregar o estoque")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByRole("table", { name: "Estoque" })).toBeInTheDocument()
  })

  it("Estoque: salva a grade; se ela falhar, não avança", async () => {
    params = new URLSearchParams("passo=estoque")
    const { cliente, chamadas } = apiFalsa(
      rotasEstoque({
        [`PUT /lojas/${LOJA}/config/estoque`]: {
          status: 422,
          corpo: { erros: [{ caminho: "estoque[0].modelo", mensagem: "Informe o modelo." }] },
        },
      }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("button", { name: "Adicionar item" }))
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))

    await waitFor(() =>
      expect(chamadas.some((c) => c.method === "PUT" && c.url.endsWith("/config/estoque"))).toBe(true),
    )
    expect(replace).not.toHaveBeenCalled()
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
  })

  it("Estoque: 409 estoque_do_erp ao salvar mostra a mensagem da API", async () => {
    params = new URLSearchParams("passo=estoque")
    const mensagem = "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."
    const { cliente } = apiFalsa(
      rotasEstoque({
        [`PUT /lojas/${LOJA}/config/estoque`]: {
          status: 409,
          corpo: { codigo: "estoque_do_erp", mensagem, erros: [{ caminho: "estoque", mensagem }] },
        },
      }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("button", { name: "Adicionar item" }))
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    expect(await screen.findByText(mensagem)).toBeInTheDocument()
    expect(replace).not.toHaveBeenCalled()
  })

  it("Estoque: com a grade alterada salva e avança para o WhatsApp", async () => {
    params = new URLSearchParams("passo=estoque")
    const { cliente } = apiFalsa(
      rotasEstoque({
        [`PUT /lojas/${LOJA}/config/estoque`]: { corpo: { estoque: [], origem: "loja" } },
        [`GET /lojas/${LOJA}/whatsapp/status`]: { corpo: { status: "desconectado" } },
      }),
    )
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("button", { name: "Adicionar item" }))
    await user.click(screen.getByRole("button", { name: "Salvar e continuar" }))
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/onboarding?passo=whatsapp", { scroll: false }))
  })
})

describe("Onboarding: aba opcional Como sua loja atende", () => {
  const PERFIL = `/lojas/${LOJA}/perfil-atendimento`
  const VERSOES = `${PERFIL}/versoes`
  const SEM_PERFIL = { ativo: false, vigente: null, recusada: null, texto_aceite: TEXTO_ACEITE }
  const TUDO_OK = {
    negocio: { completa: true },
    loja: { completa: true },
    vendedores: { completa: true },
    preco: { completa: true },
    pagamento: { completa: true },
    taxas: { completa: true },
    troca: { completa: true },
    estoque: { completa: true },
    whatsapp: { completa: true },
  } as const

  it("fecha o capítulo Sua loja, marcada como opcional, e não conta na barra de progresso", async () => {
    params = new URLSearchParams("passo=atendimento")
    const { cliente } = apiFalsa({ [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: TUDO_OK }) } })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("heading", { level: 2, name: "Como sua loja atende" })
    const barra = within(trilha()).getByRole("progressbar", { name: "Etapas prontas" })
    expect(barra).toHaveAttribute("aria-valuetext", "9 de 10")
    expect(within(trilha()).getByText("9 de 10 prontas")).toBeInTheDocument()
    expect(etapa("Atendimento")).toHaveTextContent("opcional")
    expect(etapa("Atendimento")).not.toHaveTextContent("Feita")
    // Só a aba opcional tem a marcação.
    expect(screen.getAllByText("opcional")).toHaveLength(1)
  })

  it("com todo o resto pronto, sem ?passo=, abre a Revisão (a opcional não é pendência)", async () => {
    const { cliente } = apiFalsa({ [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: TUDO_OK }) } })
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("heading", { level: 2, name: "Revisão e envio" })).toBeInTheDocument()
  })

  it("pular: a Revisão não lista a aba como pendente e o envio continua liberado", async () => {
    params = new URLSearchParams("passo=revisao")
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: TUDO_OK, pode_enviar: true }) },
      [`POST ${ESTADO}/enviar`]: {
        corpo: estadoFalso({ abas: TUDO_OK, pode_enviar: true, situacao: "aguardando_liberacao" }),
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await screen.findByRole("heading", { level: 2, name: "Revisão e envio" })
    expect(screen.queryByRole("region", { name: "Pendentes" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /como sua loja atende/i })).not.toBeInTheDocument()
    const enviar = screen.getByRole("button", { name: "Enviar onboarding" })
    expect(enviar).toBeEnabled()
    await user.click(enviar)
    await waitFor(() => expect(chamadas.some((c) => c.method === "POST" && c.url.endsWith("/onboarding/enviar"))).toBe(true))
  })

  it("o rodapé segue para a Revisão (tudo feito) sem enviar o perfil", async () => {
    params = new URLSearchParams("passo=atendimento")
    const { cliente, chamadas } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: TUDO_OK }) },
      [`GET ${PERFIL}`]: { corpo: SEM_PERFIL },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByRole("heading", { level: 2, name: "Como sua loja atende" })).toBeInTheDocument()
    expect(await screen.findByRole("radio", { name: "Formal" })).toBeInTheDocument()
    expect(screen.queryByText(/consentimento|participante|conversas/i)).not.toBeInTheDocument()
    expect(screen.queryByLabelText("Escolher conversas (.txt)")).not.toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Sim (recomendado)" })).toBeChecked()
    await user.click(screen.getByRole("button", { name: "Pular por agora" }))
    expect(replace).toHaveBeenCalledWith("/onboarding?passo=revisao", { scroll: false })
    expect(chamadas.some((c) => c.method === "POST" && c.url.endsWith("/versoes"))).toBe(false)
    expect(screen.getByRole("button", { name: "Voltar" })).toBeEnabled()
  })

  it("responder o questionário com o aceite cria a versão em uso e a aba aparece como preenchida", async () => {
    params = new URLSearchParams("passo=atendimento")
    let enviado = false
    const enviadoOk = {
      ativo: true,
      vigente: versao(),
      recusada: null,
      texto_aceite: TEXTO_ACEITE,
    }
    const rotas: Record<string, { status?: number; corpo: unknown }> = {
      get [`GET ${PERFIL}`]() {
        return { corpo: enviado ? enviadoOk : SEM_PERFIL }
      },
      get [`GET ${ESTADO}`]() {
        return {
          corpo: estadoFalso({ abas: { ...TUDO_OK, atendimento: { completa: enviado } } }),
        }
      },
      get [`POST ${VERSOES}`]() {
        enviado = true
        return { status: 201, corpo: enviadoOk }
      },
    }
    const { cliente, chamadas } = apiEnvio(rotas)
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    await user.click(await screen.findByRole("radio", { name: "Formal" }))
    await user.click(screen.getByRole("radio", { name: "Nenhum" }))
    await user.click(screen.getByRole("radio", { name: "Direto ao ponto" }))
    const enviarPerfil = screen.getByRole("button", { name: "Enviar" })
    expect(enviarPerfil).toBeDisabled()
    await user.click(screen.getByRole("checkbox", { name: TEXTO_ACEITE }))
    await user.click(enviarPerfil)

    expect(await screen.findByText("Em uso", { selector: "span" })).toBeInTheDocument()
    expect(chamadas.filter((c) => c === `POST ${VERSOES}`)).toHaveLength(1)
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Continuar" })).toBeEnabled()
  })

  it("já com perfil em uso, mostra desde quando e deixa refazer", async () => {
    params = new URLSearchParams("passo=atendimento")
    const { cliente } = apiFalsa({
      [`GET ${ESTADO}`]: { corpo: estadoFalso({ abas: { ...TUDO_OK, atendimento: { completa: true } } }) },
      [`GET ${PERFIL}`]: {
        corpo: { ativo: true, vigente: versao(), recusada: null, texto_aceite: TEXTO_ACEITE },
      },
    })
    const user = userEvent.setup()
    render(<Onboarding cliente={cliente} lojaId={LOJA} />)

    expect(await screen.findByText("Em uso", { selector: "span" })).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Refazer" }))
    expect(screen.getByRole("radio", { name: "Descontraído" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: "Cumprimento 1" })).toHaveValue("Opa, tudo certo?")
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeInTheDocument()
  })
})
