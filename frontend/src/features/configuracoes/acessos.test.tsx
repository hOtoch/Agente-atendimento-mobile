import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { Toaster, toast } from "@/components/ui/toast"
import { criarCliente } from "@/lib/api"

import { AcessosPainel } from "./acessos"
import type { Acesso } from "./use-acessos"

const LOJA = "00000000-0000-4000-8000-00000000de30"

const acesso = (extra: Partial<Acesso>): Acesso => ({
  usuario_id: "u-1",
  email: "a@loja.com",
  papel: "vendedor",
  nome: null,
  vendedor_id: null,
  vendedor_nome: null,
  ativo: true,
  ultimo_login_em: null,
  ...extra,
})

const vend = (id: string, nome: string) => ({ id, nome, ativo: true, telefone: null, peso_percentual: "50" })

const ACESSOS_INICIAIS: Acesso[] = [
  acesso({ usuario_id: "u-ana", email: "ana@loja.com", vendedor_id: "v-ana", nome: "Ana" }),
  acesso({ usuario_id: "u-bia", email: "bia@loja.com", vendedor_id: "v-bia", ativo: false }),
  acesso({ usuario_id: "u-gil", email: "gil@loja.com", papel: "gerente", nome: "Gil" }),
  acesso({ usuario_id: "u-lia", email: "lia@loja.com", papel: "gerente", nome: "Lia", ativo: false }),
]
const VENDEDORES = [vend("v-ana", "Ana"), vend("v-bia", "Bia"), vend("v-caio", "Caio")]

type Falha = { status: number; corpo: unknown }

function clienteFalso(acessosIniciais: Acesso[] = ACESSOS_INICIAIS, falhaNoPost?: Falha) {
  let acessos = [...acessosIniciais]
  const posts: { rota: string; corpo: unknown }[] = []
  const deletes: string[] = []
  const json = (corpo: unknown, status = 200) =>
    new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
  const fetchFalso = vi.fn(async (req: Request) => {
    const rota = new URL(req.url).pathname.replace(`/lojas/${LOJA}`, "")
    if (req.method === "GET" && rota === "/acessos") return json({ acessos })
    if (req.method === "GET" && rota === "/config/vendedores") return json({ vendedores: VENDEDORES })
    if (req.method === "POST" && rota === "/acessos") {
      const corpo = await req.json()
      posts.push({ rota, corpo })
      if (falhaNoPost) return json(falhaNoPost.corpo, falhaNoPost.status)
      const novo = acesso({
        usuario_id: `novo-${acessos.length}`,
        email: corpo.email,
        papel: corpo.papel,
        vendedor_id: corpo.vendedor_id ?? null,
        nome: corpo.nome ?? null,
      })
      acessos = [...acessos, novo]
      return json({ acesso: novo, senha_provisoria: "Prov-Segredo-1" }, 201)
    }
    if (req.method === "POST" && rota.endsWith("/senha")) {
      posts.push({ rota, corpo: null })
      return json({ senha_provisoria: "Nova-Senha-2" })
    }
    if (req.method === "DELETE") {
      deletes.push(rota)
      const id = rota.split("/")[2]
      acessos = acessos.map((a) => (a.usuario_id === id ? { ...a, ativo: false } : a))
      return new Response(null, { status: 204 })
    }
    return json({}, 404)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), posts, deletes }
}

function montar(api = clienteFalso(), onSalvo?: () => void) {
  render(
    <>
      <AcessosPainel cliente={api.cliente} lojaId={LOJA} onSalvo={onSalvo} />
      <Toaster />
    </>,
  )
  return api
}

/** A linha do vendedor (ou do gerente) pelo nome. */
async function linha(nome: string) {
  const item = (await screen.findByText(nome, { selector: "[data-nome]" })).closest("li")
  if (!item) throw new Error(`sem linha para ${nome}`)
  return within(item as HTMLElement)
}

afterEach(() => toast.fechar())

describe("AcessosPainel: vendedores", () => {
  it("mostra o estado do acesso de cada vendedor ativo", async () => {
    montar()
    const ana = await linha("Ana")
    expect(ana.getByText("ana@loja.com")).toBeInTheDocument()
    expect(ana.getByRole("button", { name: /^Redefinir senha/ })).toBeInTheDocument()
    expect(ana.getByRole("button", { name: /^Tirar acesso/ })).toBeInTheDocument()
    expect(ana.queryByRole("button", { name: /^Dar acesso/ })).not.toBeInTheDocument()

    const bia = await linha("Bia")
    expect(bia.getByText("Acesso tirado")).toBeInTheDocument()
    expect(bia.getByRole("button", { name: /^Dar acesso/ })).toBeInTheDocument()

    const caio = await linha("Caio")
    expect(caio.getByText("Sem acesso")).toBeInTheDocument()
    expect(caio.getByRole("button", { name: /^Dar acesso/ })).toBeInTheDocument()
  })

  it("Dar acesso mostra a senha uma vez; ao fechar, ela não volta", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    const api = montar(clienteFalso(), onSalvo)
    const caio = await linha("Caio")
    await user.click(caio.getByRole("button", { name: /^Dar acesso/ }))

    const form = await screen.findByRole("dialog", { name: "Dar acesso a Caio" })
    await user.type(within(form).getByLabelText("E-mail"), "caio@loja.com")
    await user.click(within(form).getByRole("button", { name: "Dar acesso" }))

    const senha = await screen.findByRole("dialog", { name: "Senha provisória" })
    expect(senha).toHaveTextContent("Prov-Segredo-1")
    expect(senha).toHaveTextContent("caio@loja.com")
    expect(senha).toHaveTextContent("some ao fechar")
    expect(api.posts[0].corpo).toEqual({ email: "caio@loja.com", papel: "vendedor", vendedor_id: "v-caio" })
    expect(onSalvo).toHaveBeenCalledTimes(1)

    await user.click(within(senha).getAllByRole("button", { name: "Fechar" })[0])
    await waitFor(() => expect(screen.queryByText("Prov-Segredo-1")).not.toBeInTheDocument())
    expect(screen.queryByRole("dialog", { name: "Senha provisória" })).not.toBeInTheDocument()
    // a linha do Caio já mostra o novo e-mail com acesso
    expect(await (await linha("Caio")).findByText("caio@loja.com")).toBeInTheDocument()
  })

  it("o botão Copiar copia a senha", async () => {
    const user = userEvent.setup()
    const copiar = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue()
    montar()
    await user.click((await linha("Caio")).getByRole("button", { name: /^Dar acesso/ }))
    const form = await screen.findByRole("dialog", { name: "Dar acesso a Caio" })
    await user.type(within(form).getByLabelText("E-mail"), "caio@loja.com")
    await user.click(within(form).getByRole("button", { name: "Dar acesso" }))
    const senha = await screen.findByRole("dialog", { name: "Senha provisória" })
    await user.click(within(senha).getByRole("button", { name: "Copiar" }))
    await waitFor(() => expect(copiar).toHaveBeenCalledWith("Prov-Segredo-1"))
  })

  it("papel Gerente envia o vendedor ligado", async () => {
    const user = userEvent.setup()
    const api = montar()
    await user.click((await linha("Caio")).getByRole("button", { name: /^Dar acesso/ }))
    const form = await screen.findByRole("dialog", { name: "Dar acesso a Caio" })
    await user.type(within(form).getByLabelText("E-mail"), "caio@loja.com")
    await user.click(within(form).getByRole("radio", { name: "Gerente" }))
    await user.click(within(form).getByRole("button", { name: "Dar acesso" }))
    await screen.findByRole("dialog", { name: "Senha provisória" })
    expect(api.posts[0].corpo).toEqual({ email: "caio@loja.com", papel: "gerente", vendedor_id: "v-caio" })
  })

  it("409 mostra 'Este e-mail já tem acesso' e mantém o formulário", async () => {
    const user = userEvent.setup()
    const api = montar(
      clienteFalso(ACESSOS_INICIAIS, {
        status: 409,
        corpo: { erros: [{ caminho: "email", mensagem: "Este e-mail já tem acesso" }], codigo: "email_ja_tem_acesso" },
      }),
    )
    await user.click((await linha("Caio")).getByRole("button", { name: /^Dar acesso/ }))
    const form = await screen.findByRole("dialog", { name: "Dar acesso a Caio" })
    await user.type(within(form).getByLabelText("E-mail"), "ana@loja.com")
    await user.click(within(form).getByRole("button", { name: "Dar acesso" }))
    expect(await within(form).findByText("Este e-mail já tem acesso")).toBeInTheDocument()
    expect(api.posts).toHaveLength(1)
    expect(screen.queryByRole("dialog", { name: "Senha provisória" })).not.toBeInTheDocument()
  })

  it("e-mail sem @ nem chega ao servidor", async () => {
    const user = userEvent.setup()
    const api = montar()
    await user.click((await linha("Caio")).getByRole("button", { name: /^Dar acesso/ }))
    const form = await screen.findByRole("dialog", { name: "Dar acesso a Caio" })
    await user.type(within(form).getByLabelText("E-mail"), "caio")
    await user.click(within(form).getByRole("button", { name: "Dar acesso" }))
    expect(await within(form).findByText("Informe um e-mail válido.")).toBeInTheDocument()
    expect(api.posts).toHaveLength(0)
  })

  it("Redefinir senha mostra a senha nova uma vez", async () => {
    const user = userEvent.setup()
    montar()
    await user.click((await linha("Ana")).getByRole("button", { name: /^Redefinir senha/ }))
    const senha = await screen.findByRole("dialog", { name: "Senha provisória" })
    expect(senha).toHaveTextContent("Nova-Senha-2")
    expect(senha).toHaveTextContent("ana@loja.com")
    await user.click(within(senha).getAllByRole("button", { name: "Fechar" })[0])
    await waitFor(() => expect(screen.queryByText("Nova-Senha-2")).not.toBeInTheDocument())
  })

  it("Tirar acesso pede confirmação e depois a linha vira 'Acesso tirado'", async () => {
    const user = userEvent.setup()
    const api = montar()
    await user.click((await linha("Ana")).getByRole("button", { name: /^Tirar acesso/ }))
    const confirmar = await screen.findByRole("dialog", { name: "Tirar o acesso de Ana?" })
    expect(api.deletes).toHaveLength(0)
    await user.click(within(confirmar).getByRole("button", { name: "Cancelar" }))
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(api.deletes).toHaveLength(0)

    await user.click((await linha("Ana")).getByRole("button", { name: /^Tirar acesso/ }))
    const outra = await screen.findByRole("dialog", { name: "Tirar o acesso de Ana?" })
    await user.click(within(outra).getByRole("button", { name: "Tirar acesso" }))
    await waitFor(() => expect(api.deletes).toEqual(["/acessos/u-ana"]))
    expect(await (await linha("Ana")).findByText("Acesso tirado")).toBeInTheDocument()
  })
})

describe("AcessosPainel: gerentes", () => {
  it("lista só gerentes com acesso ativo", async () => {
    montar()
    const gil = await linha("Gil")
    expect(gil.getByText("gil@loja.com")).toBeInTheDocument()
    expect(screen.queryByText("Lia", { selector: "[data-nome]" })).not.toBeInTheDocument()
  })

  it("o último gerente não pode tirar o acesso: botão desabilitado com o motivo", async () => {
    montar()
    const gil = await linha("Gil")
    const botao = gil.getByRole("button", { name: /^Tirar acesso/ })
    expect(botao).toBeDisabled()
    expect(botao).toHaveAccessibleDescription("A loja precisa de ao menos um gerente.")
  })

  it("com dois gerentes, qualquer um pode sair", async () => {
    const dois = [...ACESSOS_INICIAIS, acesso({ usuario_id: "u-ivo", email: "ivo@loja.com", papel: "gerente", nome: "Ivo" })]
    montar(clienteFalso(dois))
    expect((await (await linha("Gil")).getByRole("button", { name: /^Tirar acesso/ }))).toBeEnabled()
    expect((await linha("Ivo")).getByRole("button", { name: /^Tirar acesso/ })).toBeEnabled()
  })

  it("gerente ligado a um vendedor aparece na linha dele e na lista de gerentes", async () => {
    const lista = [
      acesso({ usuario_id: "u-ana", email: "ana@loja.com", papel: "gerente", vendedor_id: "v-ana", nome: "Ana G" }),
      acesso({ usuario_id: "u-gil", email: "gil@loja.com", papel: "gerente", nome: "Gil" }),
    ]
    montar(clienteFalso(lista))
    const ana = await linha("Ana")
    expect(ana.getByText("ana@loja.com")).toBeInTheDocument()
    expect(ana.getByText("Gerente")).toBeInTheDocument()
    expect(await linha("Ana G")).toBeTruthy()
  })

  it("Criar gerente envia nome e e-mail e mostra a senha uma vez", async () => {
    const user = userEvent.setup()
    const api = montar()
    await user.click(await screen.findByRole("button", { name: "Criar gerente" }))
    const form = await screen.findByRole("dialog", { name: "Criar gerente" })
    await user.type(within(form).getByLabelText("Nome"), "Marta")
    await user.type(within(form).getByLabelText("E-mail"), "marta@loja.com")
    await user.click(within(form).getByRole("button", { name: "Criar gerente" }))
    const senha = await screen.findByRole("dialog", { name: "Senha provisória" })
    expect(senha).toHaveTextContent("Prov-Segredo-1")
    expect(api.posts[0].corpo).toEqual({ email: "marta@loja.com", papel: "gerente", nome: "Marta" })
    await user.click(within(senha).getAllByRole("button", { name: "Fechar" })[0])
    expect(await linha("Marta")).toBeTruthy()
  })

  it("Criar gerente exige o nome", async () => {
    const user = userEvent.setup()
    const api = montar()
    await user.click(await screen.findByRole("button", { name: "Criar gerente" }))
    const form = await screen.findByRole("dialog", { name: "Criar gerente" })
    await user.type(within(form).getByLabelText("E-mail"), "marta@loja.com")
    await user.click(within(form).getByRole("button", { name: "Criar gerente" }))
    expect(await within(form).findByText("Informe o nome.")).toBeInTheDocument()
    expect(api.posts).toHaveLength(0)
  })
})

describe("AcessosPainel: carga", () => {
  it("falha na leitura mostra o aviso com Tentar de novo", async () => {
    const fetchFalso = vi.fn(async () => new Response("{}", { status: 500 }))
    render(<AcessosPainel cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
