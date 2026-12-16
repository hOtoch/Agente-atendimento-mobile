import { describe, expect, it } from "vitest"

import { ehRotaDeLoja, ehRotaPublica, rotaDoVendedor, ROTA_ENTRADA, ROTA_DO_VENDEDOR, sanitizarVolta, urlLogin } from "./volta"

describe("sanitizarVolta", () => {
  it("aceita caminhos internos, com query", () => {
    expect(sanitizarVolta("/kanban")).toBe("/kanban")
    expect(sanitizarVolta("/conversas?lead=1")).toBe("/conversas?lead=1")
  })

  it("ignora destinos externos ou ambíguos e cai no Hoje", () => {
    for (const ruim of [
      "https://evil.com",
      "http://evil.com/x",
      "//evil.com",
      "/\\evil.com",
      "\\\\evil.com",
      "javascript:alert(1)",
      "kanban",
      "",
      null,
      undefined,
    ]) {
      expect(sanitizarVolta(ruim)).toBe("/hoje")
    }
  })

  it("não volta para o próprio login", () => {
    expect(sanitizarVolta("/login")).toBe("/hoje")
    expect(sanitizarVolta("/login?volta=/x")).toBe("/hoje")
  })
})

describe("urlLogin", () => {
  it("monta /login?volta=<rota> mantendo as barras legíveis", () => {
    expect(urlLogin("/kanban")).toBe("/login?volta=/kanban")
    expect(urlLogin("/conversas?lead=1&x=2")).toBe("/login?volta=/conversas%3Flead%3D1%26x%3D2")
  })

  it("o Hoje é o destino padrão: /hoje mantém a volta e rota inválida cai no login", () => {
    expect(urlLogin("/hoje")).toBe("/login?volta=/hoje")
  })

  it("sem rota válida não leva volta", () => {
    expect(urlLogin("/login")).toBe("/login")
    expect(urlLogin("https://evil.com")).toBe("/login")
  })
})

describe("ehRotaPublica", () => {
  it("a raiz (landing) e o login são públicos", () => {
    expect(ehRotaPublica("/")).toBe(true)
    expect(ehRotaPublica("/login")).toBe(true)
  })

  it("/inicio (a entrada do painel) não é pública", () => {
    expect(ehRotaPublica("/inicio")).toBe(false)
  })

  it("o chat deixou de ser público (a rota /chat não existe mais)", () => {
    expect(ehRotaPublica("/chat")).toBe(false)
    expect(ehRotaPublica("/chat/abc")).toBe(false)
  })

  it("o resto do painel não é", () => {
    expect(ehRotaPublica("/kanban")).toBe(false)
    expect(ehRotaPublica("/chatx")).toBe(false)
    expect(ehRotaPublica("/loginx")).toBe(false)
    expect(ehRotaPublica("/conta/senha")).toBe(false)
  })
})

describe("ehRotaDeLoja", () => {
  it("/hoje é tela de loja (o admin precisa ter escolhido uma)", () => {
    expect(ehRotaDeLoja("/hoje")).toBe(true)
    expect(ehRotaDeLoja("/conversas")).toBe(true)
    expect(ehRotaDeLoja("/lojas")).toBe(false)
  })
})

describe("ROTA_ENTRADA", () => {
  it("é a antiga raiz do painel", () => {
    expect(ROTA_ENTRADA).toBe("/inicio")
  })
})

describe("rotaDoVendedor", () => {
  it("o vendedor abre Hoje, Conversas, a troca de senha e a entrada", () => {
    for (const ok of ["/hoje", "/conversas", "/conversas/x", "/kanban", "/conta/senha", ROTA_ENTRADA]) {
      expect(rotaDoVendedor(ok)).toBe(true)
    }
  })

  it("o resto do painel é do gerente", () => {
    for (const nao of ["/configuracoes", "/configuracoes/atendimento", "/desempenho", "/onboarding", "/simulador", "/erros-apontados", "/lojas", "/hojex"]) {
      expect(rotaDoVendedor(nao)).toBe(false)
    }
  })

  it("o destino do vendedor é Conversas", () => {
    expect(ROTA_DO_VENDEDOR).toBe("/conversas")
  })
})
