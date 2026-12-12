import { NextRequest } from "next/server"
import { describe, expect, it } from "vitest"

import { config, proxy } from "./proxy"

function pedido(cookie?: string) {
  return new NextRequest("http://localhost:3000/", cookie ? { headers: { cookie } } : undefined)
}

describe("proxy da raiz", () => {
  it("sem o cookie de sessão a landing segue", () => {
    const resposta = proxy(pedido())
    expect(resposta.headers.get("location")).toBeNull()
    expect(resposta.headers.get("x-middleware-next")).toBe("1")
  })

  it("com outro cookie qualquer a landing segue", () => {
    const resposta = proxy(pedido("tema=dark"))
    expect(resposta.headers.get("location")).toBeNull()
  })

  it("com o cookie de sessão redireciona para /inicio (mesma origem)", () => {
    const resposta = proxy(pedido("sessao=abc"))
    expect(resposta.status).toBe(307)
    expect(resposta.headers.get("location")).toBe("http://localhost:3000/inicio")
  })

  it("só roda na raiz", () => {
    expect(config.matcher).toBe("/")
  })
})
