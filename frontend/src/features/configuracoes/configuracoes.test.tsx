import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { Toaster, toast } from "@/components/ui/toast"
import { criarCliente } from "@/lib/api"

import { Configuracoes } from "./configuracoes"

const LOJA = "00000000-0000-4000-8000-00000000de30"

let params = new URLSearchParams()
const replace = vi.fn()
vi.mock("next/navigation", () => ({
  useSearchParams: () => params,
  usePathname: () => "/configuracoes",
  useRouter: () => ({ replace, push: replace }),
}))
vi.mock("@/lib/sessao", () => ({ usePodeAgir: () => true }))

const GRADE_PADRAO = [
  ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
  { aberto: false, inicio: null, fim: null },
  { aberto: false, inicio: null, fim: null },
]

const FOLLOWUP = {
  ligado: true,
  horas_por_etapa: {},
  max_tentativas: 2,
  intervalo_horas: 24,
  hora_inicio: "09:00",
  hora_fim: "18:00",
  max_dias_parado: 7,
  retorno_ia_minutos: 5,
  ia_nunca_volta: false,
}

const ERP = {
  configurada: false,
  provedor: "mercadophone",
  system_unit_id: null,
  filtro_loja: null,
  ativo: false,
  intervalo_min: 15,
  exportar_handoff: false,
  usar_taxas_erp: true,
  taxas_do_erp: false,
  chave_configurada: false,
  chave_atualizada_em: null,
  ultima_sincronizacao_em: null,
  ultimo_status: null,
  ultimo_relatorio: null,
}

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

const ONBOARDING = {
  abas: [],
  concluidas: 3,
  enviado_em: null,
  negocio: {},
  negocio_editavel: true,
  pendencias_envio: [],
  pode_enviar: false,
  situacao: "aguardando_onboarding",
  total: 10,
}

const ACESSOS = [
  {
    usuario_id: "u-ana",
    email: "ana@loja.com",
    papel: "vendedor",
    nome: "Ana",
    vendedor_id: "v-ana",
    vendedor_nome: "Ana",
    ativo: true,
    ultimo_login_em: null,
  },
  {
    usuario_id: "u-gil",
    email: "gil@loja.com",
    papel: "gerente",
    nome: "Gil",
    vendedor_id: null,
    vendedor_nome: null,
    ativo: true,
    ultimo_login_em: null,
  },
]

const VENDEDORES = ["Ana", "Bia"].map((nome) => ({
  id: `v-${nome.toLowerCase()}`,
  nome,
  ativo: true,
  telefone: null,
  peso_percentual: "50",
}))

type Opcoes = {
  followup?: Record<string, unknown>
  perfilAtendimento?: unknown
  falhar?: string[]
  horario?: { modo: string }
  horarioLoja?: Record<string, unknown>
  whatsapp?: { status: string; numero: string | null }
}

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function clienteFalso(opcoes: Opcoes = {}) {
  const puts: Record<string, unknown[]> = {}
  let perfil: unknown = PERFIL
  let whatsapp = opcoes.whatsapp ?? { status: "desconectado", numero: null }
  let horario = { modo: opcoes.horario?.modo ?? "24h", dias: GRADE_PADRAO }
  let horarioLoja: Record<string, unknown> = opcoes.horarioLoja ?? {
    cadastrado: false,
    dias: GRADE_PADRAO,
    observacao: "",
    texto_antigo: null,
  }
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    const rota = pathname.replace(`/lojas/${LOJA}`, "")
    if (opcoes.falhar?.includes(rota)) return json({ erros: [] }, 500)
    if (req.method === "POST" && rota === "/whatsapp/desvincular") {
      whatsapp = { status: "desconectado", numero: null }
      return json(whatsapp)
    }
    if (req.method === "PUT") {
      const corpo = await req.json()
      ;(puts[rota] ??= []).push(corpo)
      if (rota === "/config/horario-ia") horario = corpo
      if (rota === "/config/horario-loja") {
        horarioLoja = { cadastrado: true, texto_antigo: null, ...corpo }
        return json(horarioLoja)
      }
      if (rota === "/config/perfil") perfil = corpo
      return json(corpo)
    }
    switch (rota) {
      case "/config/horario-ia":
        return json(horario)
      case "/config/horario-loja":
        return json(horarioLoja)
      case "/config/followup":
        return json({ ...FOLLOWUP, ...opcoes.followup })
      case "/config/perfil":
        return json(perfil)
      case "/config/erp":
        return json(ERP)
      case "/regras-equipe":
        return json([])
      case "/perfil-atendimento":
        return json(opcoes.perfilAtendimento ?? { ativo: false, recusada: null, vigente: null, texto_aceite: "x" })
      case "/acessos":
        return json({ acessos: ACESSOS })
      case "/config/vendedores":
        return json({ vendedores: VENDEDORES })
      case "/onboarding":
        return json(ONBOARDING)
      case "/ia":
        return json({ situacao: "liberado", pausada: false, ligada: true })
      case "/whatsapp/status":
        return json(whatsapp)
      default:
        return json({ erros: [] }, 404)
    }
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), puts }
}

function montar(opcoes: Opcoes = {}) {
  const api = clienteFalso(opcoes)
  render(
    <>
      <Configuracoes lojaId={LOJA} cliente={api.cliente} />
      <Toaster />
    </>,
  )
  return api
}

const NOMES = [
  "Voz da IA",
  "Horário da IA",
  "Horário da loja",
  "Regras da equipe",
  "Follow-up automático",
  "Se o vendedor não responder",
  "Programa de indicação",
  "Equipe e acessos",
  "Conexão com o ERP",
  "WhatsApp",
  "Minha loja",
  "Comandos de teste",
]

/** O bloco ou link da grade, pelo nome que começa com o do ajuste. */
function bloco(nome: string) {
  return screen.getByRole(nome === "Voz da IA" || nome === "Minha loja" ? "link" : "button", {
    name: new RegExp(`^${nome}`),
  })
}

beforeEach(() => {
  params = new URLSearchParams()
  replace.mockReset()
})

// O sonner guarda os avisos ativos e repete no próximo Toaster: fecha os do teste anterior.
afterEach(() => toast.fechar())

describe("Configuracoes (grade de Ajustes)", () => {
  it("mostra o interruptor 'IA atendendo' no topo, ao lado de Testar a IA", async () => {
    montar()
    expect(await screen.findByRole("switch", { name: "IA atendendo" })).toBeChecked()
    expect(screen.getByRole("link", { name: "Testar a IA" })).toBeInTheDocument()
  })

  it("mostra 3 grupos com rótulo e os 12 blocos com nome", () => {
    montar()
    for (const grupo of ["Sua IA", "Atendimento", "Loja e sistema"]) {
      expect(screen.getByRole("group", { name: grupo })).toBeInTheDocument()
    }
    const sua = within(screen.getByRole("group", { name: "Sua IA" }))
    expect(sua.getAllByRole("button").concat(sua.getAllByRole("link"))).toHaveLength(3)
    for (const nome of NOMES) expect(bloco(nome)).toBeInTheDocument()
  })

  it("não tem cartões antigos nem linha de apoio (sem 'Como sua IA atende' nem títulos de cartão)", () => {
    montar()
    expect(screen.queryByRole("heading", { name: "Como sua IA atende" })).not.toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Comandos do cliente" })).not.toBeInTheDocument()
    expect(screen.queryByLabelText("Unidade do ERP")).not.toBeInTheDocument()
  })

  it("follow-up ligado: o bloco diz Ligado", async () => {
    montar()
    expect(await screen.findByRole("button", { name: "Follow-up automático, Ligado" })).toBeInTheDocument()
  })

  it("os blocos trazem o estado vindo dos resumos", async () => {
    montar()
    expect(await screen.findByRole("button", { name: "Horário da IA, 24h" })).toBeInTheDocument()
    expect(await screen.findByRole("button", { name: "Se o vendedor não responder, Volta em 5 min" })).toBeInTheDocument()
    expect(await screen.findByRole("button", { name: "Regras da equipe, Nenhuma" })).toBeInTheDocument()
    expect(await screen.findByRole("button", { name: "Comandos de teste, Ligados" })).toBeInTheDocument()
    expect(await screen.findByRole("button", { name: "Programa de indicação, Desligado" })).toBeInTheDocument()
  })

  it("resumo que não carrega mostra 'Não carregou' no bloco", async () => {
    montar({ falhar: ["/config/followup"] })
    expect(await screen.findByRole("button", { name: "Follow-up automático, Não carregou" })).toBeInTheDocument()
  })

  it("Voz da IA é um link para /configuracoes/atendimento com o estado do perfil", async () => {
    montar()
    const voz = await screen.findByRole("link", { name: "Voz da IA, Padrão da Power" })
    expect(voz).toHaveAttribute("href", "/configuracoes/atendimento")
  })

  it.each([
    [{ ativo: true, vigente: { numero: 1 }, recusada: null }, "Em uso"],
    [{ ativo: false, vigente: null, recusada: { numero: 1, situacao: "recusado" } }, "Recusado pela equipe"],
    [{ ativo: false, vigente: { numero: 1 }, recusada: null }, "Desativado"],
  ])("estado da Voz da IA para %j é %s", async (perfilAtendimento, estado) => {
    montar({ perfilAtendimento })
    expect(await screen.findByRole("link", { name: `Voz da IA, ${estado}` })).toBeInTheDocument()
  })

  it("Minha loja é um link para /onboarding com o estado do onboarding", async () => {
    montar()
    const loja = await screen.findByRole("link", { name: /^Minha loja, 3 de 10/ })
    expect(loja).toHaveAttribute("href", "/onboarding")
  })

  it("Testar a IA fica no topo e leva a /simulador", () => {
    montar()
    expect(screen.getByRole("link", { name: "Testar a IA" })).toHaveAttribute("href", "/simulador")
  })

  it("clicar num bloco abre o painel daquele ajuste e Fechar volta à grade", async () => {
    const user = userEvent.setup()
    montar()
    await user.click(await screen.findByRole("button", { name: "Follow-up automático, Ligado" }))
    const painel = await screen.findByRole("dialog", { name: "Follow-up automático" })
    expect(await within(painel).findByLabelText("Máximo de tentativas")).toBeInTheDocument()
    await user.click(within(painel).getAllByRole("button", { name: "Fechar" })[0])
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
  })

  it("salvar 'Horário próprio' no painel atualiza o bloco", async () => {
    const user = userEvent.setup()
    montar()
    await user.click(await screen.findByRole("button", { name: "Horário da IA, 24h" }))
    const painel = await screen.findByRole("dialog", { name: "Horário da IA" })
    await user.click(await within(painel).findByRole("radio", { name: "Horário próprio" }))
    await user.click(within(painel).getByRole("button", { name: "Salvar horário" }))
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /^Horário da IA, Horário próprio/, hidden: true })).toBeInTheDocument(),
    )
  })

  it("Horário da loja não cadastrado: o bloco diz Não cadastrado", async () => {
    montar()
    expect(await screen.findByRole("button", { name: "Horário da loja, Não cadastrado" })).toBeInTheDocument()
  })

  it("Horário da loja cadastrado: o bloco mostra o resumo da grade", async () => {
    montar({
      horarioLoja: {
        cadastrado: true,
        dias: [
          ...Array.from({ length: 5 }, () => ({ aberto: true, inicio: "09:00", fim: "18:00" })),
          { aberto: true, inicio: "09:00", fim: "13:00" },
          { aberto: false, inicio: null, fim: null },
        ],
        observacao: "",
        texto_antigo: null,
      },
    })
    expect(await screen.findByRole("button", { name: "Horário da loja, Seg–sex 9h–18h, sáb 9h–13h" })).toBeInTheDocument()
  })

  it("salvar a grade no painel Horário da loja atualiza o bloco", async () => {
    const user = userEvent.setup()
    const { puts } = montar()
    await user.click(await screen.findByRole("button", { name: "Horário da loja, Não cadastrado" }))
    const painel = await screen.findByRole("dialog", { name: "Horário da loja" })
    await user.click(await within(painel).findByRole("button", { name: "Salvar horário" }))
    await waitFor(() => expect(puts["/config/horario-loja"]).toHaveLength(1))
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /^Horário da loja, Seg–sex 9h–18h/, hidden: true }),
      ).toBeInTheDocument(),
    )
  })

  it("?ajuste=horario-loja abre o painel do horário da loja, não o da IA", async () => {
    params = new URLSearchParams({ ajuste: "horario-loja" })
    montar()
    expect(await screen.findByRole("dialog", { name: "Horário da loja" })).toBeInTheDocument()
    expect(screen.queryByRole("dialog", { name: "Horário da IA" })).not.toBeInTheDocument()
  })

  it("Equipe e acessos mostra quantos vendedores têm acesso e abre o painel", async () => {
    const user = userEvent.setup()
    montar()
    const bloco = await screen.findByRole("button", { name: "Equipe e acessos, 1 de 2 vendedores com acesso" })
    expect(within(screen.getByRole("group", { name: "Loja e sistema" })).getByRole("button", { name: /^Equipe e acessos/ })).toBe(bloco)
    await user.click(bloco)
    const painel = await screen.findByRole("dialog", { name: "Equipe e acessos" })
    expect(await within(painel).findByText("ana@loja.com")).toBeInTheDocument()
    expect(within(painel).getByRole("button", { name: "Criar gerente" })).toBeInTheDocument()
  })

  it("bloco WhatsApp mostra Conectado e abre a tela de conexão", async () => {
    const user = userEvent.setup()
    montar({ whatsapp: { status: "conectado", numero: "5511987654321" } })
    const bloco = await screen.findByRole("button", { name: "WhatsApp, Conectado" })
    expect(within(screen.getByRole("group", { name: "Loja e sistema" })).getByRole("button", { name: /^WhatsApp/ })).toBe(bloco)
    await user.click(bloco)
    const painel = await screen.findByRole("dialog", { name: "WhatsApp" })
    expect(await within(painel).findByText("Conectado: (11) 98765-4321")).toBeInTheDocument()
    expect(within(painel).getByRole("button", { name: "Desvincular" })).toBeInTheDocument()
  })

  it.each([
    [{ status: "conectando", numero: null }, "Conectando"],
    [{ status: "desconectado", numero: null }, "Desconectado"],
    [{ status: "inexistente", numero: null }, "Desconectado"],
  ])("o resumo do WhatsApp para %j é %s", async (whatsapp, estado) => {
    montar({ whatsapp })
    expect(await screen.findByRole("button", { name: `WhatsApp, ${estado}` })).toBeInTheDocument()
  })

  it("WhatsApp que não carrega mostra 'Não carregou' no bloco", async () => {
    montar({ falhar: ["/whatsapp/status"] })
    expect(await screen.findByRole("button", { name: "WhatsApp, Não carregou" })).toBeInTheDocument()
  })

  it("?ajuste=whatsapp abre a tela de conexão", async () => {
    params = new URLSearchParams("ajuste=whatsapp")
    montar()
    const painel = await screen.findByRole("dialog", { name: "WhatsApp" })
    expect(await within(painel).findByRole("button", { name: "Conectar" })).toBeInTheDocument()
  })

  it("desvincular no painel atualiza o resumo do bloco", async () => {
    const user = userEvent.setup()
    montar({ whatsapp: { status: "conectado", numero: "5511987654321" } })
    await user.click(await screen.findByRole("button", { name: "WhatsApp, Conectado" }))
    const painel = await screen.findByRole("dialog", { name: "WhatsApp" })
    await user.click(await within(painel).findByRole("button", { name: "Desvincular" }))
    const dialogo = await screen.findByRole("dialog", { name: "Desvincular o WhatsApp?" })
    await user.click(within(dialogo).getByRole("button", { name: "Desvincular" }))
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "WhatsApp, Desconectado", hidden: true })).toBeInTheDocument(),
    )
  })

  it("?ajuste=acessos abre o painel de Equipe e acessos", async () => {
    params = new URLSearchParams("ajuste=acessos")
    montar()
    expect(await screen.findByRole("dialog", { name: "Equipe e acessos" })).toBeInTheDocument()
  })

  it("?ajuste=erp abre o painel do ERP", async () => {
    params = new URLSearchParams("ajuste=erp")
    montar()
    const painel = await screen.findByRole("dialog", { name: "Conexão com o ERP" })
    expect(painel).toBeInTheDocument()
  })

  it("fechar o painel aberto por ?ajuste= limpa o parâmetro", async () => {
    const user = userEvent.setup()
    params = new URLSearchParams("ajuste=comandos")
    montar()
    const painel = await screen.findByRole("dialog", { name: "Comandos de teste" })
    await user.click(within(painel).getAllByRole("button", { name: "Fechar" })[0])
    expect(replace).toHaveBeenCalledWith("/configuracoes", { scroll: false })
  })

  it("?ajuste= com id desconhecido ou de link (voz, loja) mostra só a grade", async () => {
    for (const id of ["inexistente", "voz", "loja"]) {
      params = new URLSearchParams(`ajuste=${id}`)
      const { unmount } = render(<Configuracoes lojaId={LOJA} cliente={clienteFalso().cliente} />)
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
      unmount()
    }
  })

  it("o painel dos Comandos de teste desliga salvando o perfil inteiro", async () => {
    const user = userEvent.setup()
    params = new URLSearchParams("ajuste=comandos")
    const { puts } = montar()
    const caixa = await screen.findByRole("checkbox", { name: /\/reset e \/ia/i })
    expect(caixa).toBeChecked()
    await user.click(caixa)
    await waitFor(() => expect(puts["/config/perfil"]).toHaveLength(1))
    expect(puts["/config/perfil"][0]).toEqual({ ...PERFIL, comandos_cliente_ativos: false })
    expect(await screen.findByRole("button", { name: /^Comandos de teste, Desligados/, hidden: true })).toBeInTheDocument()
  })
})
