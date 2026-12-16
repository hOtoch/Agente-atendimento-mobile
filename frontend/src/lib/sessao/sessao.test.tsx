import { act, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { notificarNaoAutorizado } from "@/lib/api"

import { CHAVE_LOJA_ADMIN, SessaoProvider, useEhVendedor, usePodeAgir, usePodeResetar, useSessao } from "./sessao"

const nav = vi.hoisted(() => ({ pathname: "/kanban", replace: vi.fn() }))

vi.mock("next/navigation", () => ({
  usePathname: () => nav.pathname,
  useRouter: () => ({ replace: nav.replace, push: nav.replace }),
}))

const LOJA = "00000000-0000-4000-8000-00000000de30"
const IDENTIDADE = {
  loja_id: LOJA, loja_nome: "Loja Demo", email: "dono@loja.com",
  senha_provisoria: false,
  situacao_agente: "liberado",
  admin: false,
}

const cliente = { GET: vi.fn(), POST: vi.fn() }

function resposta(status: number, data?: unknown) {
  return {
    data: status === 200 ? data : undefined,
    error: status === 200 ? undefined : { erros: [{ caminho: "sessao", mensagem: "Sem sessão." }] },
    response: new Response(null, { status }),
  }
}

function Sonda() {
  const { lojaId, lojaNome, email, senhaProvisoria, situacaoAgente, admin, recarregarIdentidade, sair } = useSessao()
  return (
    <div>
      <p>{`loja=${lojaId};nome=${lojaNome};email=${email};prov=${String(senhaProvisoria)}`}</p>
      <p>{`situacao=${situacaoAgente};admin=${String(admin)}`}</p>
      <button onClick={() => void recarregarIdentidade()}>recarregar</button>
      <button onClick={() => void sair()}>sair</button>
    </div>
  )
}

function montar() {
  return render(
    <SessaoProvider cliente={cliente as never}>
      <Sonda />
    </SessaoProvider>,
  )
}

beforeEach(() => {
  nav.pathname = "/kanban"
  nav.replace.mockReset()
  cliente.GET.mockReset()
  cliente.POST.mockReset()
})

describe("SessaoProvider", () => {
  it("mostra esqueleto enquanto carrega e depois expõe a sessão", async () => {
    let liberar: (v: unknown) => void = () => {}
    cliente.GET.mockReturnValue(new Promise((r) => (liberar = r)))
    montar()

    expect(screen.getByRole("status", { name: /carregando/i })).toBeInTheDocument()
    expect(screen.queryByText(/loja=/)).toBeNull()

    liberar(resposta(200, IDENTIDADE))
    expect(
      await screen.findByText(`loja=${LOJA};nome=Loja Demo;email=dono@loja.com;prov=false`),
    ).toBeInTheDocument()
    expect(cliente.GET).toHaveBeenCalledWith("/auth/eu")
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("401 manda para /login com a rota de origem em `volta`", async () => {
    cliente.GET.mockResolvedValue(resposta(401))
    montar()
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login?volta=/kanban"))
    expect(screen.queryByText(/loja=/)).toBeNull()
  })

  it("403 também é sessão inválida para esta loja", async () => {
    cliente.GET.mockResolvedValue(resposta(403))
    montar()
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login?volta=/kanban"))
  })

  it("com senha provisória, qualquer rota cai em /conta/senha sem mostrar a página", async () => {
    cliente.GET.mockResolvedValue(resposta(200, { ...IDENTIDADE, senha_provisoria: true }))
    montar()
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/conta/senha"))
    expect(screen.queryByText(/loja=/)).toBeNull()
  })

  it("em /conta/senha com senha provisória a página abre normalmente", async () => {
    nav.pathname = "/conta/senha"
    cliente.GET.mockResolvedValue(resposta(200, { ...IDENTIDADE, senha_provisoria: true }))
    montar()
    expect(await screen.findByText(/prov=true/)).toBeInTheDocument()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it.each(["/login", "/"])("rota pública %s não chama /auth/eu nem redireciona", async (rota) => {
    nav.pathname = rota
    render(
      <SessaoProvider cliente={cliente as never}>
        <p>pública</p>
      </SessaoProvider>,
    )
    expect(await screen.findByText("pública")).toBeInTheDocument()
    expect(cliente.GET).not.toHaveBeenCalled()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("sair chama POST /auth/logout, limpa a sessão e vai para /login", async () => {
    cliente.GET.mockResolvedValue(resposta(200, IDENTIDADE))
    cliente.POST.mockResolvedValue({ response: new Response(null, { status: 204 }) })
    montar()
    await userEvent.click(await screen.findByRole("button", { name: "sair" }))

    expect(cliente.POST).toHaveBeenCalledWith("/auth/logout")
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login"))
    expect(screen.queryByText(/loja=/)).toBeNull()
  })

  it("qualquer 401 da API depois do login limpa a sessão e vai para /login?volta=", async () => {
    cliente.GET.mockResolvedValue(resposta(200, IDENTIDADE))
    montar()
    await screen.findByText(/loja=/)

    act(() => notificarNaoAutorizado())

    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login?volta=/kanban"))
    expect(screen.queryByText(/loja=/)).toBeNull()
  })

  it("expõe a situação do agente vinda de /auth/eu", async () => {
    cliente.GET.mockResolvedValue(resposta(200, { ...IDENTIDADE, situacao_agente: "aguardando_onboarding" }))
    montar()
    expect(await screen.findByText("situacao=aguardando_onboarding;admin=false")).toBeInTheDocument()
  })

  it("admin sem loja: loja_id nulo vira texto vazio e a situação cai no padrão", async () => {
    nav.pathname = "/lojas"
    cliente.GET.mockImplementation(async (caminho: string) =>
      caminho === "/auth/eu"
        ? resposta(200, { ...IDENTIDADE, loja_id: null, loja_nome: null, situacao_agente: null, admin: true })
        : resposta(200, []),
    )
    montar()
    expect(await screen.findByText("situacao=liberado;admin=true")).toBeInTheDocument()
    expect(screen.getByText("loja=;nome=;email=dono@loja.com;prov=false")).toBeInTheDocument()
  })

  it("expõe se o login é de admin", async () => {
    nav.pathname = "/lojas"
    cliente.GET.mockImplementation(async (caminho: string) =>
      caminho === "/auth/eu" ? resposta(200, { ...IDENTIDADE, admin: true }) : resposta(200, []),
    )
    montar()
    expect(await screen.findByText("situacao=liberado;admin=true")).toBeInTheDocument()
  })

  it("recarregarIdentidade busca /auth/eu de novo e atualiza a situação", async () => {
    cliente.GET.mockResolvedValueOnce(resposta(200, { ...IDENTIDADE, situacao_agente: "aguardando_onboarding" }))
    montar()
    await screen.findByText("situacao=aguardando_onboarding;admin=false")

    cliente.GET.mockResolvedValueOnce(resposta(200, { ...IDENTIDADE, situacao_agente: "aguardando_liberacao" }))
    await userEvent.click(screen.getByRole("button", { name: "recarregar" }))

    expect(await screen.findByText("situacao=aguardando_liberacao;admin=false")).toBeInTheDocument()
    expect(cliente.GET).toHaveBeenCalledTimes(2)
    expect(screen.queryByRole("status", { name: /carregando/i })).toBeNull()
  })

  it("recarregarIdentidade que falha mantém a identidade atual", async () => {
    cliente.GET.mockResolvedValueOnce(resposta(200, { ...IDENTIDADE, situacao_agente: "aguardando_onboarding" }))
    montar()
    await screen.findByText("situacao=aguardando_onboarding;admin=false")

    cliente.GET.mockRejectedValueOnce(new Error("rede"))
    await userEvent.click(screen.getByRole("button", { name: "recarregar" }))

    await waitFor(() => expect(cliente.GET).toHaveBeenCalledTimes(2))
    expect(screen.getByText("situacao=aguardando_onboarding;admin=false")).toBeInTheDocument()
  })

  it("useSessao fora do provider avisa o erro de uso", () => {
    const erro = vi.spyOn(console, "error").mockImplementation(() => {})
    expect(() => render(<Sonda />)).toThrow(/SessaoProvider/)
    erro.mockRestore()
  })
})

describe("SessaoProvider: admin geral", () => {
  const ADMIN = { ...IDENTIDADE, loja_id: null, loja_nome: null, situacao_agente: null, admin: true }
  const LOJA_A = "00000000-0000-4000-8000-0000000000a1"
  const LOJA_B = "00000000-0000-4000-8000-0000000000b2"
  const LISTA = [
    { id: LOJA_A, nome: "Loja A", email_dono: "a@a.com", situacao: "liberado", enviado_em: null, perfil_em_uso: null },
    { id: LOJA_B, nome: "Loja B", email_dono: "b@b.com", situacao: "aguardando_liberacao", enviado_em: null, perfil_em_uso: 2 },
  ]

  function SondaAdmin() {
    const { lojaId, lojaNome, situacaoAgente, lojasDoAdmin, escolherLoja, recarregarLojas, sair } = useSessao()
    const podeAgir = usePodeAgir()
    return (
      <div>
        <p>{`loja=${lojaId};nome=${lojaNome};situacao=${situacaoAgente};lojas=${lojasDoAdmin.length};agir=${String(podeAgir)}`}</p>
        <button onClick={() => escolherLoja(LOJA_B)}>escolher B</button>
        <button onClick={() => escolherLoja(null)}>sair da loja</button>
        <button onClick={() => void recarregarLojas()}>recarregar lojas</button>
        <button onClick={() => void sair()}>sair</button>
      </div>
    )
  }

  function montarAdmin(lojas: unknown[] = LISTA, identidade: unknown = ADMIN) {
    cliente.GET.mockImplementation(async (caminho: string) => {
      if (caminho === "/auth/eu") return resposta(200, identidade)
      if (caminho === "/admin/lojas") return resposta(200, lojas)
      throw new Error(`rota inesperada ${caminho}`)
    })
    return render(
      <SessaoProvider cliente={cliente as never}>
        <SondaAdmin />
      </SessaoProvider>,
    )
  }

  beforeEach(() => {
    localStorage.clear()
  })

  it("carrega as lojas de GET /admin/lojas; sem loja escolhida a sessão fica sem loja e o admin só consulta", async () => {
    nav.pathname = "/lojas"
    montarAdmin()
    expect(await screen.findByText("loja=;nome=;situacao=liberado;lojas=2;agir=false")).toBeInTheDocument()
    expect(cliente.GET).toHaveBeenCalledWith("/admin/lojas")
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("admin sem loja em rota de loja volta para /lojas com o aviso, sem mostrar a tela", async () => {
    nav.pathname = "/conversas"
    montarAdmin()
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/lojas?aviso=escolha-loja"))
    expect(screen.queryByText(/loja=/)).toBeNull()
  })

  it("rotas que não são de loja (Qualidade, trocar senha) abrem sem escolher loja", async () => {
    nav.pathname = "/qualidade"
    montarAdmin()
    expect(await screen.findByText(/lojas=2/)).toBeInTheDocument()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("escolher a Loja B muda loja, nome e situação da sessão e lembra no navegador", async () => {
    nav.pathname = "/lojas"
    montarAdmin()
    await userEvent.click(await screen.findByRole("button", { name: "escolher B" }))

    expect(
      await screen.findByText(`loja=${LOJA_B};nome=Loja B;situacao=aguardando_liberacao;lojas=2;agir=false`),
    ).toBeInTheDocument()
    expect(localStorage.getItem(CHAVE_LOJA_ADMIN)).toBe(LOJA_B)
  })

  it("recarregar a página mantém a escolha e abre a tela de loja", async () => {
    localStorage.setItem(CHAVE_LOJA_ADMIN, LOJA_A)
    nav.pathname = "/kanban"
    montarAdmin()
    expect(await screen.findByText(`loja=${LOJA_A};nome=Loja A;situacao=liberado;lojas=2;agir=false`)).toBeInTheDocument()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("escolha lembrada que não está mais na lista é apagada e o admin volta para /lojas", async () => {
    localStorage.setItem(CHAVE_LOJA_ADMIN, "00000000-0000-4000-8000-0000000000ff")
    nav.pathname = "/kanban"
    montarAdmin()
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/lojas?aviso=escolha-loja"))
    expect(localStorage.getItem(CHAVE_LOJA_ADMIN)).toBeNull()
  })

  it("sair da loja apaga a escolha", async () => {
    localStorage.setItem(CHAVE_LOJA_ADMIN, LOJA_A)
    nav.pathname = "/lojas"
    montarAdmin()
    await screen.findByText(/loja=00000000-0000-4000-8000-0000000000a1/)
    await userEvent.click(screen.getByRole("button", { name: "sair da loja" }))

    expect(await screen.findByText(/^loja=;nome=;/)).toBeInTheDocument()
    expect(localStorage.getItem(CHAVE_LOJA_ADMIN)).toBeNull()
  })

  it("recarregarLojas atualiza a lista e esquece a loja escolhida que sumiu", async () => {
    nav.pathname = "/lojas"
    montarAdmin()
    await userEvent.click(await screen.findByRole("button", { name: "escolher B" }))
    await screen.findByText(/nome=Loja B/)

    cliente.GET.mockImplementation(async () => resposta(200, [LISTA[0]]))
    await userEvent.click(screen.getByRole("button", { name: "recarregar lojas" }))

    expect(await screen.findByText("loja=;nome=;situacao=liberado;lojas=1;agir=false")).toBeInTheDocument()
    expect(localStorage.getItem(CHAVE_LOJA_ADMIN)).toBeNull()
  })

  it("lista que falha não derruba a sessão nem apaga a escolha lembrada", async () => {
    localStorage.setItem(CHAVE_LOJA_ADMIN, LOJA_A)
    nav.pathname = "/lojas"
    cliente.GET.mockImplementation(async (caminho: string) => {
      if (caminho === "/auth/eu") return resposta(200, ADMIN)
      throw new Error("rede")
    })
    render(
      <SessaoProvider cliente={cliente as never}>
        <SondaAdmin />
      </SessaoProvider>,
    )
    expect(await screen.findByText(`loja=${LOJA_A};nome=;situacao=liberado;lojas=0;agir=false`)).toBeInTheDocument()
    expect(localStorage.getItem(CHAVE_LOJA_ADMIN)).toBe(LOJA_A)
  })

  it("sair da sessão esquece a loja escolhida", async () => {
    localStorage.setItem(CHAVE_LOJA_ADMIN, LOJA_A)
    cliente.POST.mockResolvedValue({ response: new Response(null, { status: 204 }) })
    nav.pathname = "/lojas"
    montarAdmin()
    await userEvent.click(await screen.findByRole("button", { name: "sair" }))
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login"))
    expect(localStorage.getItem(CHAVE_LOJA_ADMIN)).toBeNull()
  })

  it("lojista: não chama /admin/lojas, escolherLoja não faz nada e pode agir", async () => {
    localStorage.setItem(CHAVE_LOJA_ADMIN, LOJA_B)
    montarAdmin(LISTA, IDENTIDADE)
    expect(await screen.findByText(`loja=${LOJA};nome=Loja Demo;situacao=liberado;lojas=0;agir=true`)).toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: "escolher B" }))
    expect(screen.getByText(/^loja=00000000-0000-4000-8000-00000000de30;/)).toBeInTheDocument()
    expect(cliente.GET).not.toHaveBeenCalledWith("/admin/lojas")
  })

  it("usePodeAgir vale true fora do provider (telas isoladas)", () => {
    function Sonda2() {
      return <p>{`agir=${String(usePodeAgir())}`}</p>
    }
    render(<Sonda2 />)
    expect(screen.getByText("agir=true")).toBeInTheDocument()
  })
})


describe("SessaoProvider: papéis", () => {
  const VENDEDOR_ID = "00000000-0000-4000-8000-0000000000aa"
  const GERENTE = { ...IDENTIDADE, papel: "gerente", vendedor_id: null, nome: "Dona Ana" }
  const VENDEDOR = { ...IDENTIDADE, email: "v@loja.com", papel: "vendedor", vendedor_id: VENDEDOR_ID, nome: "Bia" }

  function SondaPapel() {
    const { papel, vendedorId, nome, recarregarIdentidade } = useSessao()
    return (
      <div>
        <p>{`papel=${String(papel)};vendedor=${String(vendedorId)};nome=${String(nome)}`}</p>
        <p>{`resetar=${String(usePodeResetar())};vendedora=${String(useEhVendedor())}`}</p>
        <button onClick={() => void recarregarIdentidade()}>recarregar</button>
      </div>
    )
  }

  function montarPapel() {
    return render(
      <SessaoProvider cliente={cliente as never}>
        <SondaPapel />
      </SessaoProvider>,
    )
  }

  it("expõe papel, vendedor e nome vindos de /auth/eu (gerente pode resetar)", async () => {
    nav.pathname = "/conversas"
    cliente.GET.mockResolvedValue(resposta(200, GERENTE))
    montarPapel()
    expect(await screen.findByText("papel=gerente;vendedor=null;nome=Dona Ana")).toBeInTheDocument()
    expect(screen.getByText("resetar=true;vendedora=false")).toBeInTheDocument()
  })

  it("vendedor: não pode resetar e é vendedor", async () => {
    nav.pathname = "/conversas"
    cliente.GET.mockResolvedValue(resposta(200, VENDEDOR))
    montarPapel()
    expect(await screen.findByText(`papel=vendedor;vendedor=${VENDEDOR_ID};nome=Bia`)).toBeInTheDocument()
    expect(screen.getByText("resetar=false;vendedora=true")).toBeInTheDocument()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("admin geral: sem papel e sem resetar", async () => {
    nav.pathname = "/lojas"
    cliente.GET.mockImplementation(async (url: string) =>
      url === "/admin/lojas"
        ? resposta(200, [])
        : resposta(200, { ...IDENTIDADE, loja_id: null, loja_nome: null, situacao_agente: null, admin: true }),
    )
    montarPapel()
    expect(await screen.findByText("papel=null;vendedor=null;nome=null")).toBeInTheDocument()
    expect(screen.getByText("resetar=false;vendedora=false")).toBeInTheDocument()
  })

  it("sessão antiga sem os campos do papel vale como gerente", async () => {
    nav.pathname = "/conversas"
    cliente.GET.mockResolvedValue(resposta(200, IDENTIDADE))
    montarPapel()
    expect(await screen.findByText("papel=gerente;vendedor=null;nome=null")).toBeInTheDocument()
  })

  it.each(["/configuracoes", "/configuracoes/atendimento", "/desempenho", "/onboarding", "/simulador", "/erros-apontados"])(
    "vendedor em %s vai para /conversas sem mostrar a tela",
    async (rota) => {
      nav.pathname = rota
      cliente.GET.mockResolvedValue(resposta(200, VENDEDOR))
      montarPapel()
      await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/conversas"))
      expect(screen.queryByText(/papel=/)).toBeNull()
    },
  )

  it.each(["/hoje", "/conversas", "/conta/senha"])("vendedor em %s fica onde está", async (rota) => {
    nav.pathname = rota
    cliente.GET.mockResolvedValue(resposta(200, VENDEDOR))
    montarPapel()
    expect(await screen.findByText(/papel=vendedor/)).toBeInTheDocument()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("gerente abre Ajustes normalmente", async () => {
    nav.pathname = "/configuracoes"
    cliente.GET.mockResolvedValue(resposta(200, GERENTE))
    montarPapel()
    expect(await screen.findByText(/papel=gerente/)).toBeInTheDocument()
    expect(nav.replace).not.toHaveBeenCalled()
  })

  it("recarregarIdentidade traz o vendedor que o servidor ligou ao gerente", async () => {
    nav.pathname = "/conversas"
    cliente.GET.mockResolvedValueOnce(resposta(200, GERENTE))
    montarPapel()
    await screen.findByText("papel=gerente;vendedor=null;nome=Dona Ana")
    cliente.GET.mockResolvedValueOnce(resposta(200, { ...GERENTE, vendedor_id: VENDEDOR_ID }))
    await userEvent.click(screen.getByRole("button", { name: "recarregar" }))
    expect(await screen.findByText(`papel=gerente;vendedor=${VENDEDOR_ID};nome=Dona Ana`)).toBeInTheDocument()
  })

  it("usePodeResetar vale true e useEhVendedor false fora do provider", () => {
    function Sonda3() {
      return <p>{`resetar=${String(usePodeResetar())};vendedora=${String(useEhVendedor())}`}</p>
    }
    render(<Sonda3 />)
    expect(screen.getByText("resetar=true;vendedora=false")).toBeInTheDocument()
  })
})
