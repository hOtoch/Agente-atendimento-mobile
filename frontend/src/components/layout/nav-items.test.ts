import { describe, expect, it } from "vitest"

import { itensDoMenu, NAV_ITEMS } from "./nav-items"

const menu = (admin: boolean, temLoja: boolean, aguardandoOnboarding = false, papel: "gerente" | "vendedor" | null = null) =>
  itensDoMenu({ admin, temLoja, aguardandoOnboarding, papel })
const rotulos = (admin: boolean, temLoja: boolean, aguardandoOnboarding = false) =>
  menu(admin, temLoja, aguardandoOnboarding).map((i) => i.label)

describe("itensDoMenu por papel", () => {
  it("vendedor: só Hoje e Conversas, mesmo aguardando o onboarding", () => {
    for (const aguardando of [false, true]) {
      expect(menu(false, true, aguardando, "vendedor").map((i) => [i.label, i.href])).toEqual([
        ["Hoje", "/hoje"],
        ["Conversas", "/conversas"],
      ])
    }
  })

  it("gerente: o menu completo de hoje", () => {
    expect(menu(false, true, false, "gerente")).toEqual(NAV_ITEMS)
    expect(menu(false, true, true, "gerente")[0].label).toBe("Minha loja")
  })

  it("admin não é afetado pelo papel", () => {
    expect(rotulos(true, true)).toContain("Lojas")
  })
})

describe("itensDoMenu", () => {
  it("lojista liberado: Hoje, Conversas, Desempenho, Estoque do ERP, Erros apontados e Ajustes, nessa ordem", () => {
    expect(menu(false, true)).toEqual(NAV_ITEMS)
    expect(menu(false, false)).toEqual(NAV_ITEMS)
    expect(menu(false, true).map((i) => [i.label, i.href])).toEqual([
      ["Hoje", "/hoje"],
      ["Conversas", "/conversas"],
      ["Desempenho", "/desempenho"],
      ["Estoque do ERP", "/estoque-erp"],
      ["Erros apontados", "/erros-apontados"],
      ["Ajustes", "/configuracoes"],
    ])
  })

  it("lojista aguardando o onboarding: Minha loja (/onboarding) aparece primeiro", () => {
    expect(menu(false, true, true).map((i) => [i.label, i.href])).toEqual([
      ["Minha loja", "/onboarding"],
      ["Hoje", "/hoje"],
      ["Conversas", "/conversas"],
      ["Desempenho", "/desempenho"],
      ["Estoque do ERP", "/estoque-erp"],
      ["Erros apontados", "/erros-apontados"],
      ["Ajustes", "/configuracoes"],
    ])
  })

  it("admin sem loja: Lojas, Qualidade da IA, Eval da IA e a fila de Erros apontados", () => {
    expect(menu(true, false).map((i) => [i.label, i.href])).toEqual([
      ["Lojas", "/lojas"],
      ["Qualidade da IA", "/qualidade"],
      ["Eval da IA", "/eval"],
      ["Erros apontados", "/apontamentos"],
    ])
  })

  it("admin com loja: Lojas, Qualidade, Eval, a fila, Hoje, Conversas, Desempenho e Ajustes, sem Minha loja", () => {
    const esperado = ["Lojas", "Qualidade da IA", "Eval da IA", "Erros apontados", "Hoje", "Conversas", "Desempenho", "Estoque do ERP", "Ajustes"]
    expect(rotulos(true, true)).toEqual(esperado)
    expect(rotulos(true, true, true)).toEqual(esperado)
  })

  it("o Estoque do ERP aparece só para quem tem loja (o admin sem loja não vê)", () => {
    expect(menu(true, false).some((i) => i.href === "/estoque-erp")).toBe(false)
    expect(menu(true, true).some((i) => i.href === "/estoque-erp")).toBe(true)
    expect(menu(false, true).some((i) => i.href === "/estoque-erp")).toBe(true)
  })

  it("quem não é admin não vê o item Eval da IA", () => {
    for (const temLoja of [true, false]) {
      expect(rotulos(false, temLoja)).not.toContain("Eval da IA")
      expect(menu(false, temLoja).some((i) => i.href === "/eval")).toBe(false)
    }
  })

  it("o admin não vê o item da loja: só a fila dele, e só ela leva o contador de pendentes", () => {
    const itens = menu(true, true)
    expect(itens.filter((i) => i.label === "Erros apontados").map((i) => i.href)).toEqual(["/apontamentos"])
    expect(itens.filter((i) => i.contador).map((i) => i.href)).toEqual(["/apontamentos"])
    expect(menu(false, true).some((i) => i.contador)).toBe(false)
  })
})
