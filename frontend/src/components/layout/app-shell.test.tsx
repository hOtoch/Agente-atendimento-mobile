import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { CHAVE_TEMA } from "@/lib/tema"

import { useState } from "react"

import { AppShell } from "./app-shell"
import { NAV_ITEMS } from "./nav-items"

const CHAVE_BARRA = "equaitor:barra-recolhida"

const LOJAS = [
  { id: "loja-1", nome: "Loja Demo", email_dono: "d@l.com", situacao: "liberado", enviado_em: null, perfil_em_uso: null },
  { id: "loja-2", nome: "Loja B", email_dono: "b@l.com", situacao: "liberado", enviado_em: null, perfil_em_uso: null },
]

const rota = vi.hoisted(() => ({
  atual: "/conversas",
  sair: vi.fn(),
  loja: "Loja Demo",
  lojaId: "loja-1",
  situacao: "liberado",
  admin: false,
  lojas: [] as unknown[],
  papel: "gerente" as "gerente" | "vendedor" | null,
  nome: null as string | null,
}))

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  useSessao: () => ({
    lojaId: rota.lojaId,
    lojaNome: rota.loja,
    email: "dono@loja.com",
    situacaoAgente: rota.situacao,
    admin: rota.admin,
    papel: rota.admin ? null : rota.papel,
    nome: rota.nome,
    lojasDoAdmin: rota.lojas,
    escolherLoja: vi.fn(),
    sair: rota.sair,
  }),
}))

const api = vi.hoisted(() => ({ GET: vi.fn(), assinar: vi.fn() }))

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: api.GET },
  assinarEventosLoja: api.assinar,
}))

vi.mock("next/navigation", () => ({
  usePathname: () => rota.atual,
  useRouter: () => ({ push: vi.fn() }),
}))

beforeEach(() => {
  rota.atual = "/conversas"
  rota.loja = "Loja Demo"
  rota.lojaId = "loja-1"
  rota.situacao = "liberado"
  rota.admin = false
  rota.lojas = []
  rota.papel = "gerente"
  rota.nome = null
  rota.sair.mockReset()
  api.GET.mockReset()
  api.GET.mockResolvedValue({ data: { total: 0 } })
  api.assinar.mockReset()
  api.assinar.mockReturnValue(() => {})
  localStorage.clear()
})

afterEach(() => {
  vi.restoreAllMocks()
  document.documentElement.classList.remove("dark")
  document.documentElement.removeAttribute("data-tema")
  document.documentElement.style.colorScheme = ""
})

/** Tela com estado próprio, como os formulários de configuração (carregados da loja da sessão). */
function TelaComEstado() {
  const [dado, setDado] = useState("vazio")
  return (
    <button type="button" onClick={() => setDado(`dados da ${rota.lojaId}`)}>
      {dado}
    </button>
  )
}

describe("AppShell por papel", () => {
  const links = () =>
    within(screen.getByRole("navigation", { name: /principal/i }))
      .getAllByRole("link")
      .map((l) => [l.textContent, l.getAttribute("href")])

  it("vendedor: o menu tem só Hoje e Conversas", () => {
    rota.papel = "vendedor"
    render(<AppShell>x</AppShell>)
    expect(links()).toEqual([
      ["Hoje", "/hoje"],
      ["Conversas", "/conversas"],
    ])
  })

  it("vendedor aguardando o onboarding: continua com Hoje e Conversas, sem a faixa do onboarding", () => {
    rota.papel = "vendedor"
    rota.situacao = "aguardando_onboarding"
    render(<AppShell>x</AppShell>)
    expect(links().map((l) => l[0])).toEqual(["Hoje", "Conversas"])
    expect(screen.queryByText(/onboarding/i)).toBeNull()
    expect(api.GET).not.toHaveBeenCalledWith("/lojas/{loja_id}/onboarding", expect.anything())
  })

  it("vendedor com a loja liberada não consulta o onboarding (a API é do gerente)", () => {
    rota.papel = "vendedor"
    render(<AppShell>x</AppShell>)
    expect(api.GET).not.toHaveBeenCalledWith("/lojas/{loja_id}/onboarding", expect.anything())
  })

  it("gerente: o menu completo de hoje", () => {
    render(<AppShell>x</AppShell>)
    expect(links().map((l) => l[0])).toEqual(["Hoje", "Conversas", "Desempenho", "Estoque do ERP", "Erros apontados", "Ajustes"])
  })

  it("mostra o nome de quem está logado no menu; sem nome, o e-mail", () => {
    rota.nome = "Bia Souza"
    const { unmount } = render(<AppShell>x</AppShell>)
    expect(screen.getAllByText("Bia Souza").length).toBeGreaterThan(0)
    unmount()

    rota.nome = null
    render(<AppShell>x</AppShell>)
    expect(screen.getAllByText("dono@loja.com").length).toBeGreaterThan(0)
  })
})

describe("AppShell", () => {
  it("admin troca de loja: a tela é montada de novo e o estado da loja anterior some (PR #290, rodada 1)", async () => {
    // Revisão de 2026-12-07: com a tela montada, trocar a loja no seletor deixava o formulário da Loja A
    // editável e um "salvar" mandava os dados da A para a Loja B (o PUT substitui a linha inteira).
    rota.admin = true
    rota.lojas = LOJAS
    const { rerender } = render(
      <AppShell>
        <TelaComEstado />
      </AppShell>,
    )
    await userEvent.click(screen.getByRole("button", { name: "vazio" }))
    expect(screen.getByRole("button", { name: "dados da loja-1" })).toBeInTheDocument()

    rota.lojaId = "loja-2"
    rerender(
      <AppShell>
        <TelaComEstado />
      </AppShell>,
    )
    expect(screen.queryByRole("button", { name: "dados da loja-1" })).toBeNull()
    expect(screen.getByRole("button", { name: "vazio" })).toBeInTheDocument()
  })

  it("mostra o aviso da situação do agente no topo das telas do painel", () => {
    rota.situacao = "suspenso"
    render(<AppShell>x</AppShell>)
    expect(screen.getByText("O atendimento da IA está pausado. Fale com a equipe EquAItor")).toBeInTheDocument()
  })

  it("não mostra aviso com o agente liberado", () => {
    render(<AppShell>x</AppShell>)
    expect(screen.queryByText(/atendimento da IA está pausado|Aguardando liberação/)).toBeNull()
  })

  it("renderiza a navegação com todas as seções do painel", () => {
    render(
      <AppShell>
        <p>conteúdo</p>
      </AppShell>,
    )

    const nav = screen.getByRole("navigation", { name: /principal/i })
    expect(within(nav).getAllByRole("link").map((l) => l.textContent)).toEqual([
      "Hoje",
      "Conversas",
      "Desempenho",
      "Estoque do ERP",
      "Erros apontados",
      "Ajustes",
    ])
    expect(NAV_ITEMS).toHaveLength(6)
    expect(screen.getByText("conteúdo")).toBeInTheDocument()
  })

  it("lojista aguardando o onboarding: Minha loja aparece primeiro e leva a /onboarding", () => {
    rota.situacao = "aguardando_onboarding"
    render(<AppShell>x</AppShell>)
    const nav = screen.getByRole("navigation", { name: /principal/i })
    expect(within(nav).getAllByRole("link").map((l) => l.textContent)).toEqual([
      "Minha loja",
      "Hoje",
      "Conversas",
      "Desempenho",
      "Estoque do ERP",
      "Erros apontados",
      "Ajustes",
    ])
    expect(within(nav).getByRole("link", { name: "Minha loja" })).toHaveAttribute("href", "/onboarding")
  })

  it("Conversas fica ativo também com ?visao= (o pathname não leva a query)", () => {
    rota.atual = "/conversas"
    render(<AppShell>x</AppShell>)
    expect(screen.getByRole("link", { name: "Conversas" })).toHaveAttribute("aria-current", "page")
  })

  it("lojista: não consulta os pendentes da equipe e o menu não leva contador", () => {
    render(<AppShell>x</AppShell>)
    expect(api.GET).not.toHaveBeenCalledWith("/admin/apontamentos/pendentes")
    const nav = screen.getByRole("navigation", { name: /principal/i })
    expect(within(nav).getByRole("link", { name: "Erros apontados" })).toHaveAttribute("href", "/erros-apontados")
  })

  it("lojista: sem seletor de loja, sem faixa e sem Lojas/Qualidade", () => {
    render(<AppShell>x</AppShell>)
    const nav = screen.getByRole("navigation", { name: /principal/i })
    expect(within(nav).queryByRole("link", { name: "Qualidade da IA" })).toBeNull()
    expect(within(nav).queryByRole("link", { name: "Lojas" })).toBeNull()
    expect(screen.queryByRole("combobox", { name: "Loja" })).toBeNull()
    expect(screen.queryByText(/Vendo como admin/)).toBeNull()
  })

  describe("admin", () => {
    beforeEach(() => {
      rota.admin = true
      rota.lojas = LOJAS
    })

    it("sem loja escolhida: menu só com Lojas, Qualidade da IA, Eval da IA e Erros apontados, seletor e sem faixa", () => {
      rota.lojaId = ""
      rota.loja = ""
      rota.atual = "/lojas"
      render(<AppShell>x</AppShell>)
      const nav = screen.getByRole("navigation", { name: /principal/i })
      expect(within(nav).getAllByRole("link").map((l) => l.textContent)).toEqual(["Lojas", "Qualidade da IA", "Eval da IA", "Erros apontados"])
      expect(within(nav).getByRole("link", { name: "Lojas" })).toHaveAttribute("href", "/lojas")
      expect(within(nav).getByRole("link", { name: "Qualidade da IA" })).toHaveAttribute("href", "/qualidade")
      expect(screen.getByRole("combobox", { name: "Loja" })).toHaveTextContent("Escolher loja")
      expect(screen.queryByText(/Vendo como admin/)).toBeNull()
    })

    it("com loja escolhida: faixa, seletor na loja e o menu da loja (sem Minha loja, mesmo aguardando)", () => {
      rota.situacao = "aguardando_onboarding"
      render(<AppShell>x</AppShell>)
      const nav = screen.getByRole("navigation", { name: /principal/i })
      expect(within(nav).getAllByRole("link").map((l) => l.textContent)).toEqual([
        "Lojas",
        "Qualidade da IA",
        "Eval da IA",
        "Erros apontados",
        "Hoje",
        "Conversas",
        "Desempenho",
        "Estoque do ERP",
        "Ajustes",
      ])
      expect(screen.getByRole("status")).toHaveTextContent("Vendo como admin: Loja Demo")
      expect(screen.getByRole("combobox", { name: "Loja" })).toHaveTextContent("Loja Demo")
    })

    it("contador de pendentes ao lado de Erros apontados (SCRUM-198)", async () => {
      api.GET.mockResolvedValue({ data: { total: 3 } })
      render(<AppShell>x</AppShell>)
      const nav = screen.getByRole("navigation", { name: /principal/i })
      const link = within(nav).getByRole("link", { name: /Erros apontados/ })
      expect(link).toHaveAttribute("href", "/apontamentos")
      await waitFor(() => expect(link).toHaveTextContent(/3/))
      expect(link).toHaveAccessibleName(/Erros apontados.*3 pendentes/)
      expect(api.GET).toHaveBeenCalledWith("/admin/apontamentos/pendentes")
    })

    it("sem pendentes não mostra contador", async () => {
      render(<AppShell>x</AppShell>)
      await waitFor(() => expect(api.GET).toHaveBeenCalled())
      const nav = screen.getByRole("navigation", { name: /principal/i })
      expect(within(nav).getByRole("link", { name: "Erros apontados" })).toHaveTextContent(/^Erros apontados$/)
    })

    it("com a barra recolhida o contador continua no nome acessível", async () => {
      localStorage.setItem(CHAVE_BARRA, "1")
      api.GET.mockResolvedValue({ data: { total: 5 } })
      render(<AppShell>x</AppShell>)
      const barra = screen.getByRole("complementary")
      expect(await within(barra).findByRole("link", { name: "Erros apontados, 5 pendentes" })).toHaveAttribute("title", "Erros apontados, 5 pendentes")
    })

    it("não mostra o aviso de situação da IA, mesmo com a loja suspensa", () => {
      rota.situacao = "suspenso"
      render(<AppShell>x</AppShell>)
      expect(screen.queryByText(/atendimento da IA está pausado/)).toBeNull()
    })
  })

  it("aponta cada item para a rota correta e marca a rota ativa", () => {
    render(<AppShell>x</AppShell>)

    expect(screen.getByRole("link", { name: "Hoje" })).toHaveAttribute(
      "href",
      "/hoje",
    )
    expect(screen.getByRole("link", { name: "Conversas" })).toHaveAttribute(
      "aria-current",
      "page",
    )
    expect(screen.getByRole("link", { name: "Hoje" })).not.toHaveAttribute(
      "aria-current",
    )
  })

  it("o item Desempenho leva para /desempenho", () => {
    render(<AppShell>x</AppShell>)
    expect(screen.getByRole("link", { name: "Desempenho" })).toHaveAttribute("href", "/desempenho")
  })

  it("o chat não é mais rota pública: /chat/<loja> leva a navegação do painel", () => {
    rota.atual = "/chat/00000000-0000-4000-8000-00000000de30"
    render(<AppShell>x</AppShell>)
    expect(screen.getByRole("navigation", { name: /principal/i })).toBeInTheDocument()
  })

  it("não confunde rotas do painel parecidas com /chat", () => {
    rota.atual = "/chatx"
    render(<AppShell>x</AppShell>)
    expect(screen.getByRole("navigation", { name: /principal/i })).toBeInTheDocument()
  })

  it("mostra o nome da loja da sessão, o item Trocar senha e o botão Sair", async () => {
    render(<AppShell>x</AppShell>)
    expect(screen.getByText("Loja Demo")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Trocar senha" })).toHaveAttribute("href", "/conta/senha")
    await userEvent.click(screen.getByRole("button", { name: "Sair" }))
    expect(rota.sair).toHaveBeenCalledTimes(1)
  })

  it("a barra lateral fica presa à altura da tela, para Sair ficar visível em páginas longas", () => {
    render(<AppShell>x</AppShell>)
    const barra = screen.getByRole("complementary")
    expect(barra).toHaveClass("sticky", "top-0", "h-screen")
    expect(within(barra).getByRole("button", { name: "Sair" })).toBeInTheDocument()
  })

  it("na tela de login renderiza só o conteúdo, sem barra lateral", () => {
    rota.atual = "/login"
    render(<AppShell>entrar</AppShell>)
    expect(screen.getByText("entrar")).toBeInTheDocument()
    expect(screen.queryByRole("navigation")).toBeNull()
    expect(screen.queryByRole("button", { name: "Sair" })).toBeNull()
  })

  it("mostra o logo EquAItor e o nome da loja no topo da barra", () => {
    render(<AppShell>x</AppShell>)
    const barra = screen.getByRole("complementary")
    expect(within(barra).getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
    const loja = within(barra).getByText("Loja Demo")
    expect(loja).toHaveClass("truncate")
    expect(loja).toHaveAttribute("title", "Loja Demo")
    expect(within(barra).queryByText("Atendimento Mobile")).toBeNull()
  })

  it("mostra o descritor Atendimento sob o logo na barra aberta, sem ®", () => {
    render(<AppShell>x</AppShell>)
    const barra = screen.getByRole("complementary")
    expect(within(barra).getByText("Atendimento")).toBeInTheDocument()
    expect(barra.querySelector('[data-slot="registro"]')).toBeNull()
    expect(barra.textContent).not.toContain("®")
  })

  describe("escopo escuro local (preto nos dois temas)", () => {
    it.each(["claro", "escuro"])("com o tema %s, aside e barra do celular têm a classe dark", (tema) => {
      localStorage.setItem(CHAVE_TEMA, tema)
      render(<AppShell>x</AppShell>)
      expect(screen.getByRole("complementary")).toHaveClass("dark")
      expect(screen.getByRole("banner")).toHaveClass("dark")
    })

    it.each(["claro", "escuro"])("com o tema %s, o sheet do menu tem a classe dark e o descritor", async (tema) => {
      localStorage.setItem(CHAVE_TEMA, tema)
      render(<AppShell>x</AppShell>)
      await userEvent.click(screen.getByRole("button", { name: "Abrir menu" }))
      const menu = await screen.findByRole("dialog")
      expect(menu).toHaveClass("dark")
      expect(within(menu).getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
      expect(within(menu).getByText("Atendimento")).toBeInTheDocument()
      expect(within(menu).getByText("Loja Demo")).toBeInTheDocument()
    })

    it("o conteúdo da página fica fora do escopo escuro", () => {
      render(<AppShell>x</AppShell>)
      expect(screen.getByRole("main")).not.toHaveClass("dark")
    })
  })

  it("a barra do celular mostra o logo com o descritor Atendimento", () => {
    render(<AppShell>x</AppShell>)
    const topo = screen.getByRole("banner")
    expect(within(topo).getByText("Atendimento")).toBeInTheDocument()
  })

  it("enquanto a sessão carrega, reserva o espaço do nome da loja", () => {
    rota.loja = ""
    render(<AppShell>x</AppShell>)
    const barra = screen.getByRole("complementary")
    expect(barra.querySelector('[data-slot="skeleton"]')).not.toBeNull()
  })

  describe("barra recolhível (computador)", () => {
    it("recolhe só com ícones, mantém o nome acessível e grava a escolha", async () => {
      render(<AppShell>x</AppShell>)
      const barra = screen.getByRole("complementary")
      expect(barra).toHaveClass("w-sidebar")

      await userEvent.click(within(barra).getByRole("button", { name: "Recolher menu" }))

      expect(barra).toHaveClass("w-sidebar-recolhida")
      expect(barra).not.toHaveClass("w-sidebar")
      for (const item of NAV_ITEMS) {
        const link = within(barra).getByRole("link", { name: item.label })
        expect(link).toHaveAttribute("aria-label", item.label)
        expect(link).toHaveAttribute("title", item.label)
        expect(within(link).queryByText(item.label)).toBeNull()
      }
      expect(within(barra).queryByText("Loja Demo")).toBeNull()
      expect(within(barra).queryByText("Atendimento")).toBeNull()
      expect(within(barra).getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
      expect(barra).toHaveClass("dark")
      expect(within(barra).getByRole("button", { name: "Sair" })).toBeInTheDocument()
      expect(localStorage.getItem(CHAVE_BARRA)).toBe("1")
    })

    it("abre já recolhida quando a escolha está salva e expande de volta", async () => {
      localStorage.setItem(CHAVE_BARRA, "1")
      render(<AppShell>x</AppShell>)
      const barra = screen.getByRole("complementary")
      expect(barra).toHaveClass("w-sidebar-recolhida")

      await userEvent.click(within(barra).getByRole("button", { name: "Expandir menu" }))

      expect(barra).toHaveClass("w-sidebar")
      expect(within(barra).getByText("Hoje")).toBeInTheDocument()
      expect(localStorage.getItem(CHAVE_BARRA)).not.toBe("1")
    })

    it("com o storage bloqueado recolhe sem erro", async () => {
      const erro = () => {
        throw new DOMException("bloqueado", "SecurityError")
      }
      vi.spyOn(Storage.prototype, "getItem").mockImplementation(erro)
      vi.spyOn(Storage.prototype, "setItem").mockImplementation(erro)
      vi.spyOn(Storage.prototype, "removeItem").mockImplementation(erro)

      render(<AppShell>x</AppShell>)
      const barra = screen.getByRole("complementary")
      await userEvent.click(within(barra).getByRole("button", { name: "Recolher menu" }))
      expect(barra).toHaveClass("w-sidebar-recolhida")
    })
  })

  describe("menu no celular", () => {
    it("tem barra superior com o logo e o botão Abrir menu", () => {
      render(<AppShell>x</AppShell>)
      const topo = screen.getByRole("banner")
      expect(within(topo).getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
      expect(within(topo).getByRole("button", { name: "Abrir menu" })).toBeInTheDocument()
      expect(screen.queryByRole("dialog")).toBeNull()
    })

    it("abre a navegação e fecha ao escolher um item", async () => {
      render(<AppShell>x</AppShell>)
      await userEvent.click(screen.getByRole("button", { name: "Abrir menu" }))

      const menu = await screen.findByRole("dialog")
      const nav = within(menu).getByRole("navigation", { name: /principal/i })
      expect(within(nav).getAllByRole("link")).toHaveLength(NAV_ITEMS.length)
      expect(within(menu).getByText("Loja Demo")).toBeInTheDocument()

      const hoje = within(nav).getByRole("link", { name: "Hoje" })
      expect(hoje).toHaveAttribute("href", "/hoje")
      await userEvent.click(hoje)

      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
    })
  })

  describe("tema", () => {
    it("sem escolha salva começa escuro; o botão troca para claro na hora, depois volta, e grava a escolha", async () => {
      render(<AppShell>x</AppShell>)
      const barra = screen.getByRole("complementary")

      await userEvent.click(within(barra).getByRole("button", { name: "Tema claro" }))
      expect(document.documentElement).not.toHaveClass("dark")
      expect(localStorage.getItem(CHAVE_TEMA)).toBe("claro")

      await userEvent.click(within(barra).getByRole("button", { name: "Tema escuro" }))
      expect(document.documentElement).toHaveClass("dark")
      expect(localStorage.getItem(CHAVE_TEMA)).toBe("escuro")
    })

    it("o botão também aparece no menu do celular", async () => {
      render(<AppShell>x</AppShell>)
      await userEvent.click(screen.getByRole("button", { name: "Abrir menu" }))
      const menu = await screen.findByRole("dialog")
      await userEvent.click(within(menu).getByRole("button", { name: "Tema claro" }))
      expect(document.documentElement).not.toHaveClass("dark")
      expect(localStorage.getItem(CHAVE_TEMA)).toBe("claro")
    })
  })
})


describe("AppShell: avisos de conversas", () => {
  const LEADS = ["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"]

  function pendencias(leads: string[]) {
    api.GET.mockImplementation(async (caminho: string) =>
      caminho === "/lojas/{loja_id}/leads/pendencias" ? { data: { total: leads.length, leads } } : { data: { total: 0 } },
    )
  }

  const nav = () => screen.getByRole("navigation", { name: /principal/i })

  afterEach(() => {
    vi.unstubAllGlobals()
    document.title = ""
  })

  it("número ao lado de Conversas no menu e '(2) título' na aba", async () => {
    document.title = "Conversas · EquAItor"
    pendencias(LEADS)
    render(<AppShell>x</AppShell>)
    const link = within(nav()).getByRole("link", { name: /^Conversas/ })
    await waitFor(() => expect(link).toHaveTextContent("2"))
    expect(link).toHaveTextContent("2 precisam de você")
    expect(document.title).toBe("(2) Conversas · EquAItor")
    // só o item de Conversas leva o número
    expect(within(nav()).getByRole("link", { name: "Hoje" })).not.toHaveTextContent("2")
  })

  it("sem pendências: o menu fica sem número e o título intacto", async () => {
    document.title = "Conversas · EquAItor"
    pendencias([])
    render(<AppShell>x</AppShell>)
    await waitFor(() => expect(api.GET).toHaveBeenCalledWith("/lojas/{loja_id}/leads/pendencias", expect.anything()))
    expect(within(nav()).getByRole("link", { name: "Conversas" })).toBeInTheDocument()
    expect(document.title).toBe("Conversas · EquAItor")
  })

  it("vendedor também vê o número", async () => {
    rota.papel = "vendedor"
    pendencias(LEADS.slice(0, 1))
    render(<AppShell>x</AppShell>)
    await waitFor(() => expect(within(nav()).getByRole("link", { name: /^Conversas/ })).toHaveTextContent("1"))
  })

  it("a barra recolhida mostra o número no ícone e nomeia o link", async () => {
    localStorage.setItem(CHAVE_BARRA, "1")
    pendencias(LEADS)
    render(<AppShell>x</AppShell>)
    await waitFor(() =>
      expect(within(nav()).getByRole("link", { name: "Conversas, 2 precisam de você" })).toBeInTheDocument(),
    )
  })

  it("admin geral: sem número, sem botões de aviso e sem consulta de pendências", async () => {
    rota.admin = true
    rota.lojaId = ""
    render(<AppShell>x</AppShell>)
    await waitFor(() => expect(api.GET).toHaveBeenCalled())
    expect(api.GET).not.toHaveBeenCalledWith("/lojas/{loja_id}/leads/pendencias", expect.anything())
    expect(screen.queryByRole("button", { name: "Silenciar" })).toBeNull()
    expect(screen.queryByRole("button", { name: "Ativar avisos" })).toBeNull()
  })

  it("Silenciar é lembrado no navegador e dá para tirar do silêncio", async () => {
    const user = userEvent.setup()
    pendencias([])
    render(<AppShell>x</AppShell>)
    const [silenciar] = screen.getAllByRole("button", { name: "Silenciar" })
    await user.click(silenciar)
    expect(localStorage.getItem("equaitor:avisos-silenciados")).toBe("1")
    expect(screen.queryByRole("button", { name: "Silenciar" })).toBeNull()
    await user.click(screen.getAllByRole("button", { name: "Tirar do silêncio" })[0])
    expect(localStorage.getItem("equaitor:avisos-silenciados")).toBeNull()
  })

  function notificacao(permissao: NotificationPermission) {
    const pedir = vi.fn().mockImplementation(async () => {
      Falsa.permission = "granted"
      return "granted"
    })
    class Falsa {
      static permission = permissao
      static requestPermission = pedir
    }
    vi.stubGlobal("Notification", Falsa)
    return pedir
  }

  it("Ativar avisos pede a permissão e some depois de concedida", async () => {
    const user = userEvent.setup()
    const pedir = notificacao("default")
    pendencias([])
    render(<AppShell>x</AppShell>)
    await user.click(screen.getAllByRole("button", { name: "Ativar avisos" })[0])
    expect(pedir).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.queryByRole("button", { name: "Ativar avisos" })).toBeNull())
  })

  it("permissão negada: o botão Ativar avisos não aparece", () => {
    notificacao("denied")
    pendencias([])
    render(<AppShell>x</AppShell>)
    expect(screen.queryByRole("button", { name: "Ativar avisos" })).toBeNull()
    expect(screen.getAllByRole("button", { name: "Silenciar" }).length).toBeGreaterThan(0)
  })

  it("navegador sem notificações: sem o botão Ativar avisos", () => {
    pendencias([])
    render(<AppShell>x</AppShell>)
    expect(screen.queryByRole("button", { name: "Ativar avisos" })).toBeNull()
  })
})
