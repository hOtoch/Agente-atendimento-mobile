import { describe, expect, it } from "vitest"

import { itensDoMenu, NAV_ITEMS } from "./nav-items"

const rotulos = (admin: boolean, temLoja: boolean) => itensDoMenu({ admin, temLoja }).map((i) => i.label)

describe("itensDoMenu", () => {
  it("lojista: o menu da loja, sem Lojas nem Qualidade da IA (com ou sem loja)", () => {
    expect(itensDoMenu({ admin: false, temLoja: true })).toEqual(NAV_ITEMS)
    expect(itensDoMenu({ admin: false, temLoja: false })).toEqual(NAV_ITEMS)
    expect(rotulos(false, true)).toEqual([
      "Kanban",
      "Conversas",
      "Onboarding",
      "Simulador",
      "Desempenho",
      "Configurações",
    ])
  })

  it("admin sem loja: só Lojas e Qualidade da IA", () => {
    const itens = itensDoMenu({ admin: true, temLoja: false })
    expect(itens.map((i) => [i.label, i.href])).toEqual([
      ["Lojas", "/lojas"],
      ["Qualidade da IA", "/qualidade"],
    ])
  })

  it("admin com loja: Lojas, Qualidade e o menu da loja, sem Onboarding", () => {
    expect(rotulos(true, true)).toEqual([
      "Lojas",
      "Qualidade da IA",
      "Kanban",
      "Conversas",
      "Simulador",
      "Desempenho",
      "Configurações",
    ])
  })
})
