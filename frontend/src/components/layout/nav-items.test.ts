import { describe, expect, it } from "vitest"

import { itensDoMenu, NAV_ITEMS } from "./nav-items"

const menu = (admin: boolean, temLoja: boolean, aguardandoOnboarding = false) =>
  itensDoMenu({ admin, temLoja, aguardandoOnboarding })
const rotulos = (admin: boolean, temLoja: boolean, aguardandoOnboarding = false) =>
  menu(admin, temLoja, aguardandoOnboarding).map((i) => i.label)

describe("itensDoMenu", () => {
  it("lojista liberado: Hoje, Conversas, Desempenho e Ajustes, nessa ordem", () => {
    expect(menu(false, true)).toEqual(NAV_ITEMS)
    expect(menu(false, false)).toEqual(NAV_ITEMS)
    expect(menu(false, true).map((i) => [i.label, i.href])).toEqual([
      ["Hoje", "/hoje"],
      ["Conversas", "/conversas"],
      ["Desempenho", "/desempenho"],
      ["Ajustes", "/configuracoes"],
    ])
  })

  it("lojista aguardando o onboarding: Minha loja (/onboarding) aparece primeiro", () => {
    expect(menu(false, true, true).map((i) => [i.label, i.href])).toEqual([
      ["Minha loja", "/onboarding"],
      ["Hoje", "/hoje"],
      ["Conversas", "/conversas"],
      ["Desempenho", "/desempenho"],
      ["Ajustes", "/configuracoes"],
    ])
  })

  it("admin sem loja: só Lojas e Qualidade da IA", () => {
    expect(menu(true, false).map((i) => [i.label, i.href])).toEqual([
      ["Lojas", "/lojas"],
      ["Qualidade da IA", "/qualidade"],
    ])
  })

  it("admin com loja: Lojas, Qualidade, Hoje, Conversas, Desempenho e Ajustes, sem Minha loja", () => {
    const esperado = ["Lojas", "Qualidade da IA", "Hoje", "Conversas", "Desempenho", "Ajustes"]
    expect(rotulos(true, true)).toEqual(esperado)
    expect(rotulos(true, true, true)).toEqual(esperado)
  })
})
