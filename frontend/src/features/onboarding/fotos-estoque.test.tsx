import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { FotosEstoque, rotuloDaFoto } from "./fotos-estoque"

const LOJA = "00000000-0000-4000-8000-00000000f070"
const ROTA = `/lojas/${LOJA}/estoque/fotos`

type FotoApi = {
  id: string
  modelo: string
  cor: string | null
  sku: string | null
  midia_url: string
  ordem: number
}

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

function foto(id: string, extra: Partial<FotoApi> = {}): FotoApi {
  return {
    id,
    modelo: "iPhone 16",
    cor: "Black",
    sku: null,
    midia_url: `http://api.local/midias/${id}.jpg`,
    ordem: 0,
    ...extra,
  }
}

function preparar(inicial: FotoApi[], respostaPost?: () => Response) {
  let fotos = [...inicial]
  const posts: string[] = []
  const campos: Record<string, string> = {}
  const append = FormData.prototype.append as (...args: unknown[]) => void
  vi.spyOn(FormData.prototype, "append").mockImplementation(function (
    this: FormData,
    ...args: unknown[]
  ) {
    const [nome, valor] = args as [string, string | File]
    campos[nome] = typeof valor === "string" ? valor : valor.name
    return append.apply(this, args)
  } as typeof FormData.prototype.append)
  const apagadas: string[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    if (pathname === `/lojas/${LOJA}/config/estoque`) {
      return json({
        estoque: [{ sku: "IP16-128-PRETO", modelo: "iPhone 16", cor: "Preto" }],
      })
    }
    if (pathname === ROTA && req.method === "GET") return json({ fotos })
    if (pathname === ROTA && req.method === "POST") {
      posts.push(req.headers.get("content-type") ?? "")
      if (respostaPost) return respostaPost()
      const nova = foto("nova")
      fotos = [...fotos, nova]
      return json(nova, 201)
    }
    if (pathname.startsWith(`${ROTA}/`) && req.method === "DELETE") {
      const id = pathname.split("/").pop() as string
      apagadas.push(id)
      fotos = fotos.filter((f) => f.id !== id)
      return new Response(null, { status: 204 })
    }
    return json({}, 404)
  })
  render(<FotosEstoque cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} />)
  return { posts, apagadas, campos }
}

describe("rotuloDaFoto", () => {
  it("descreve SKU, modelo e cor, e só o modelo", () => {
    expect(rotuloDaFoto(foto("a"))).toBe("iPhone 16 · Black")
    expect(rotuloDaFoto(foto("a", { cor: null }))).toBe("iPhone 16 (qualquer cor)")
    expect(rotuloDaFoto(foto("a", { sku: "IP16-1" }))).toBe("SKU IP16-1 (iPhone 16)")
  })
})

describe("FotosEstoque", () => {
  afterEach(() => vi.restoreAllMocks())

  it("lista as fotos agrupadas por aparelho", async () => {
    preparar([foto("a"), foto("b", { ordem: 1 }), foto("c", { cor: null })])
    expect(await screen.findByText("iPhone 16 · Black")).toBeInTheDocument()
    expect(screen.getByText("iPhone 16 (qualquer cor)")).toBeInTheDocument()
    expect(screen.getAllByRole("img")).toHaveLength(3)
  })

  it("sem fotos mostra o estado vazio", async () => {
    preparar([])
    expect(await screen.findByText(/nenhuma foto ainda/i)).toBeInTheDocument()
  })

  it("envia a foto com modelo, cor e SKU e recarrega a lista", async () => {
    const { posts, campos } = preparar([])
    const user = userEvent.setup()
    await screen.findByText(/nenhuma foto ainda/i)

    await user.type(screen.getByLabelText("Modelo"), "iPhone 16")
    await user.type(screen.getByLabelText(/^Cor/), "Preto")
    await user.upload(
      screen.getByLabelText("Foto"),
      new File(["x"], "frente.jpg", { type: "image/jpeg" }),
    )
    await user.click(screen.getByRole("button", { name: "Enviar foto" }))

    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toMatch(/^multipart\/form-data/)
    expect(campos).toEqual({ modelo: "iPhone 16", cor: "Preto", arquivo: "frente.jpg" })
    expect(await screen.findByText("iPhone 16 · Black")).toBeInTheDocument()
  })

  it("não envia sem modelo ou sem arquivo", async () => {
    const { posts } = preparar([])
    const user = userEvent.setup()
    await screen.findByText(/nenhuma foto ainda/i)

    await user.click(screen.getByRole("button", { name: "Enviar foto" }))

    expect(await screen.findByRole("alert")).toHaveTextContent(/modelo/i)
    expect(posts).toHaveLength(0)
  })

  it("mostra o erro da API (ex.: item com 3 fotos) e mantém a lista", async () => {
    const { posts } = preparar([foto("a")], () =>
      json({ erros: [{ caminho: "arquivo", mensagem: "Este item já tem 3 fotos." }] }, 422),
    )
    const user = userEvent.setup()
    await screen.findByText("iPhone 16 · Black")

    await user.type(screen.getByLabelText("Modelo"), "iPhone 16")
    await user.upload(
      screen.getByLabelText("Foto"),
      new File(["x"], "f.jpg", { type: "image/jpeg" }),
    )
    await user.click(screen.getByRole("button", { name: "Enviar foto" }))

    expect(await screen.findByRole("alert")).toHaveTextContent("Este item já tem 3 fotos.")
    expect(posts).toHaveLength(1)
    expect(screen.getAllByRole("img")).toHaveLength(1)
  })

  it("remove uma foto e some da lista", async () => {
    const { apagadas } = preparar([foto("a"), foto("b", { cor: "Blue" })])
    const user = userEvent.setup()
    const grupo = (await screen.findByText("iPhone 16 · Blue")).closest("li") as HTMLElement

    await user.click(within(grupo).getByRole("button", { name: /remover foto 1 de iPhone 16 · Blue/i }))

    await waitFor(() => expect(apagadas).toEqual(["b"]))
    await waitFor(() => expect(screen.queryByText("iPhone 16 · Blue")).not.toBeInTheDocument())
    expect(screen.getByText("iPhone 16 · Black")).toBeInTheDocument()
  })
})
