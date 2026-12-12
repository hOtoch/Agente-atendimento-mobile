import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { LoginForm } from "./login-form"

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  volta: null as string | null,
  definir: vi.fn(),
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
  useSearchParams: () => ({
    get: (k: string) => (k === "volta" ? mocks.volta : null),
  }),
}))

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  useSessao: () => ({ definirIdentidade: mocks.definir }),
}))

const IDENTIDADE = {
  loja_id: "00000000-0000-4000-8000-00000000de30",
  loja_nome: "Loja Demo",
  email: "dono@loja.com",
  senha_provisoria: false,
}

const cliente = { POST: vi.fn() }

function ok() {
  cliente.POST.mockResolvedValue({
    data: IDENTIDADE,
    response: new Response(null, { status: 200 }),
  })
}

function falha(status: number, headers: Record<string, string> = {}) {
  cliente.POST.mockResolvedValue({
    error: {
      erros: [{ caminho: "credenciais", mensagem: "Credenciais inválidas." }],
    },
    response: new Response(null, { status, headers }),
  })
}

async function entrar() {
  render(<LoginForm cliente={cliente as never} />)
  await userEvent.type(screen.getByLabelText("E-mail"), "dono@loja.com")
  await userEvent.type(screen.getByLabelText("Senha"), "segredo-12345")
  await userEvent.click(screen.getByRole("button", { name: "Entrar" }))
}

beforeEach(() => {
  mocks.replace.mockReset()
  mocks.definir.mockReset()
  mocks.volta = null
  cliente.POST.mockReset()
})

describe("LoginForm", () => {
  it("o título 'Entrar' usa a fonte de títulos da marca", () => {
    render(<LoginForm cliente={cliente as never} />)
    expect(screen.getByRole("heading", { level: 1, name: "Entrar" })).toHaveClass("font-heading")
  })

  it("mostra o formulário com um único h1 'Entrar' e o apoio da tela", () => {
    render(<LoginForm cliente={cliente as never} />)
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1)
    expect(screen.getByRole("heading", { level: 1, name: "Entrar" })).toBeInTheDocument()
    expect(screen.getByText("Acesse o painel de atendimento da loja.")).toBeInTheDocument()
    expect(screen.getByLabelText("E-mail")).toBeInTheDocument()
  })

  it("o contêiner da tela vive em escopo escuro (Deep Space nos dois temas) e ocupa a altura da tela", () => {
    const { container } = render(<LoginForm cliente={cliente as never} />)
    const raiz = container.firstElementChild as HTMLElement
    expect(raiz.tagName).toBe("MAIN")
    expect(raiz).toHaveClass("dark", "bg-background", "text-foreground", "min-h-screen")
  })

  it("a arte do eixo fica na coluna da marca, escondida abaixo de lg", () => {
    const { container } = render(<LoginForm cliente={cliente as never} />)
    const arte = container.querySelector('[data-slot="arte-eixo"]')
    expect(arte).not.toBeNull()
    const coluna = arte?.closest("[data-slot='coluna-marca']")
    expect(coluna).not.toBeNull()
    expect(coluna).toHaveClass("hidden", "lg:flex")
  })

  it("a assinatura e a frase de apoio moram na coluna da marca (e não são título)", () => {
    const { container } = render(<LoginForm cliente={cliente as never} />)
    const coluna = container.querySelector("[data-slot='coluna-marca']") as HTMLElement
    const assinatura = within(coluna).getByText("Inteligência no seu eixo.")
    expect(assinatura.tagName).toBe("P")
    expect(assinatura).toHaveClass("font-heading")
    expect(within(coluna).getByText("A IA atende. Seu vendedor fecha.")).toHaveClass("text-muted-foreground")
    // a assinatura só existe uma vez na tela: abaixo de lg ela some junto com a coluna
    expect(screen.getAllByText("Inteligência no seu eixo.")).toHaveLength(1)
  })

  it("o logotipo aparece nas duas posições (coluna da marca e acima do formulário), cada uma com link para a landing", () => {
    render(<LoginForm cliente={cliente as never} />)
    const links = screen.getAllByRole("link", { name: "EquAItor" })
    expect(links).toHaveLength(2)
    for (const link of links) expect(link).toHaveAttribute("href", "/")
  })

  it("o logotipo do celular só aparece abaixo de lg e o formulário fica na coluna de cartão", () => {
    const { container } = render(<LoginForm cliente={cliente as never} />)
    const coluna = container.querySelector("[data-slot='coluna-formulario']") as HTMLElement
    expect(coluna).toHaveClass("bg-card", "lg:border-l", "lg:w-110")
    const linkCelular = within(coluna).getByRole("link", { name: "EquAItor" })
    expect(linkCelular).toHaveClass("lg:hidden")
    expect(within(coluna).getByRole("heading", { level: 1, name: "Entrar" })).toBeInTheDocument()
  })

  it("o horizonte não aparece mais no login", () => {
    const { container } = render(<LoginForm cliente={cliente as never} />)
    expect(container.querySelector('[data-slot="horizonte"]')).toBeNull()
  })

  it("login ok envia e-mail e senha, guarda a identidade e vai para o Hoje", async () => {
    ok()
    await entrar()

    expect(cliente.POST).toHaveBeenCalledWith("/auth/login", {
      body: { email: "dono@loja.com", senha: "segredo-12345" },
    })
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/hoje"))
    expect(mocks.definir).toHaveBeenCalledWith(IDENTIDADE)
  })

  it("volta para a rota pedida em `volta`", async () => {
    mocks.volta = "/conversas?lead=1"
    ok()
    await entrar()
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/conversas?lead=1"))
  })

  it("admin sem `volta` vai direto para a tela Lojas", async () => {
    cliente.POST.mockResolvedValue({
      data: { ...IDENTIDADE, loja_id: null, loja_nome: null, admin: true },
      response: new Response(null, { status: 200 }),
    })
    await entrar()
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/lojas"))
  })

  it("admin com `volta` explícita volta para ela", async () => {
    mocks.volta = "/qualidade"
    cliente.POST.mockResolvedValue({
      data: { ...IDENTIDADE, loja_id: null, loja_nome: null, admin: true },
      response: new Response(null, { status: 200 }),
    })
    await entrar()
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/qualidade"))
  })

  it("lojista continua indo para o Hoje (a tela Lojas é só do admin)", async () => {
    cliente.POST.mockResolvedValue({
      data: { ...IDENTIDADE, admin: false },
      response: new Response(null, { status: 200 }),
    })
    await entrar()
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/hoje"))
  })

  it.each(["https://evil.com/x", "//evil.com"])("`volta` externo (%s) é ignorado", async (externo) => {
    mocks.volta = externo
    ok()
    await entrar()
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/hoje"))
  })

  it("credencial errada mostra o erro genérico e não navega", async () => {
    falha(401)
    await entrar()
    expect(await screen.findByText("E-mail ou senha incorretos")).toBeInTheDocument()
    expect(mocks.replace).not.toHaveBeenCalled()
    expect(mocks.definir).not.toHaveBeenCalled()
  })

  it("429 mostra a espera em minutos, arredondada para cima", async () => {
    falha(429, { "Retry-After": "125" })
    await entrar()
    expect(await screen.findByText("Muitas tentativas, tente em 3 min")).toBeInTheDocument()
  })

  it("429 com poucos segundos mostra no mínimo 1 min", async () => {
    falha(429, { "Retry-After": "20" })
    await entrar()
    expect(await screen.findByText("Muitas tentativas, tente em 1 min")).toBeInTheDocument()
  })

  it("falha de rede mostra mensagem própria", async () => {
    cliente.POST.mockRejectedValue(new TypeError("Failed to fetch"))
    await entrar()
    expect(await screen.findByText(/não foi possível entrar/i)).toBeInTheDocument()
  })

  it("sem preencher não envia", async () => {
    render(<LoginForm cliente={cliente as never} />)
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))
    expect(cliente.POST).not.toHaveBeenCalled()
  })
})

/** `window.turnstile` falso: o teste nunca carrega o script real da Cloudflare. */
type ParamsTurnstile = {
  sitekey: string
  language?: string
  callback: (token: string) => void
  "expired-callback": () => void
  "error-callback": () => void
}

function instalarTurnstileFalso() {
  const estado = { params: null as ParamsTurnstile | null }
  const reset = vi.fn()
  const remove = vi.fn()
  const render = vi.fn((_el: HTMLElement, params: ParamsTurnstile) => {
    estado.params = params
    return "widget-1"
  })
  ;(window as unknown as { turnstile: unknown }).turnstile = { render, reset, remove }
  return { estado, reset, remove, render }
}

function entregarToken(estado: { params: ParamsTurnstile | null }, token: string) {
  act(() => estado.params?.callback(token))
}

describe("LoginForm com Turnstile", () => {
  let fake: ReturnType<typeof instalarTurnstileFalso>

  beforeEach(() => {
    fake = instalarTurnstileFalso()
  })

  afterEach(() => {
    delete (window as unknown as { turnstile?: unknown }).turnstile
  })

  async function preencher() {
    await userEvent.type(screen.getByLabelText("E-mail"), "dono@loja.com")
    await userEvent.type(screen.getByLabelText("Senha"), "segredo-12345")
  }

  function renderizar() {
    render(<LoginForm cliente={cliente as never} siteKey="chave-publica" />)
  }

  it("renderiza o widget com a chave pública, em pt-br", () => {
    renderizar()
    expect(fake.render).toHaveBeenCalledTimes(1)
    expect(fake.estado.params?.sitekey).toBe("chave-publica")
    expect(fake.estado.params?.language).toBe("pt-br")
  })

  it("'Entrar' fica desabilitado até o widget entregar o token", async () => {
    renderizar()
    expect(screen.getByRole("button", { name: "Entrar" })).toBeDisabled()
    entregarToken(fake.estado, "tok-1")
    expect(screen.getByRole("button", { name: "Entrar" })).toBeEnabled()
  })

  it("manda o turnstile_token no corpo e entra", async () => {
    ok()
    renderizar()
    await preencher()
    entregarToken(fake.estado, "tok-1")
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))

    expect(cliente.POST).toHaveBeenCalledWith("/auth/login", {
      body: { email: "dono@loja.com", senha: "segredo-12345", turnstile_token: "tok-1" },
    })
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/hoje"))
  })

  it("token expirado ou erro do widget desabilita o botão de novo", () => {
    renderizar()
    entregarToken(fake.estado, "tok-1")
    act(() => fake.estado.params?.["expired-callback"]())
    expect(screen.getByRole("button", { name: "Entrar" })).toBeDisabled()

    entregarToken(fake.estado, "tok-2")
    expect(screen.getByRole("button", { name: "Entrar" })).toBeEnabled()
    act(() => fake.estado.params?.["error-callback"]())
    expect(screen.getByRole("button", { name: "Entrar" })).toBeDisabled()
  })

  it("401 reinicia o widget e o botão espera o novo token", async () => {
    falha(401)
    renderizar()
    await preencher()
    entregarToken(fake.estado, "tok-1")
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))

    expect(await screen.findByText("E-mail ou senha incorretos")).toBeInTheDocument()
    expect(fake.reset).toHaveBeenCalledWith("widget-1")
    expect(screen.getByRole("button", { name: "Entrar" })).toBeDisabled()

    entregarToken(fake.estado, "tok-2")
    expect(screen.getByRole("button", { name: "Entrar" })).toBeEnabled()
  })

  it("429 também reinicia o widget", async () => {
    falha(429, { "Retry-After": "60" })
    renderizar()
    await preencher()
    entregarToken(fake.estado, "tok-1")
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))

    expect(await screen.findByText("Muitas tentativas, tente em 1 min")).toBeInTheDocument()
    expect(fake.reset).toHaveBeenCalledTimes(1)
  })

  it("400 verificacao_humana mostra a mensagem própria e reinicia o widget", async () => {
    cliente.POST.mockResolvedValue({
      error: { detail: "verificacao_humana" },
      response: new Response(null, { status: 400 }),
    })
    renderizar()
    await preencher()
    entregarToken(fake.estado, "tok-1")
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))

    expect(
      await screen.findByText("Não foi possível confirmar que você não é um robô. Tente de novo."),
    ).toBeInTheDocument()
    expect(fake.reset).toHaveBeenCalledTimes(1)
    expect(screen.getByRole("button", { name: "Entrar" })).toBeDisabled()
  })

  it("falha de rede também reinicia o widget", async () => {
    cliente.POST.mockRejectedValue(new TypeError("Failed to fetch"))
    renderizar()
    await preencher()
    entregarToken(fake.estado, "tok-1")
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))

    expect(await screen.findByText(/não foi possível entrar/i)).toBeInTheDocument()
    expect(fake.reset).toHaveBeenCalledTimes(1)
  })

  it("sem a chave pública não há widget e o login é como antes", async () => {
    ok()
    render(<LoginForm cliente={cliente as never} siteKey="" />)
    expect(fake.render).not.toHaveBeenCalled()
    await preencher()
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }))

    expect(cliente.POST).toHaveBeenCalledWith("/auth/login", {
      body: { email: "dono@loja.com", senha: "segredo-12345" },
    })
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/hoje"))
  })
})
