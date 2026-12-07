import { describe, expect, it } from "vitest"

import { itensDoMenu, NAV_ITEMS } from "./nav-items"

describe("itensDoMenu", () => {
  it("login de loja não vê 'Qualidade da IA'", () => {
    const itens = itensDoMenu(false)
    expect(itens).toEqual(NAV_ITEMS)
    expect(itens.map((i) => i.label)).not.toContain("Qualidade da IA")
  })

  it("login de admin vê 'Qualidade da IA' apontando para /qualidade, antes de Configurações", () => {
    const itens = itensDoMenu(true)
    const rotulos = itens.map((i) => i.label)
    expect(itens.find((i) => i.label === "Qualidade da IA")?.href).toBe("/qualidade")
    expect(rotulos.indexOf("Qualidade da IA")).toBe(rotulos.indexOf("Configurações") - 1)
    expect(itens).toHaveLength(NAV_ITEMS.length + 1)
  })
})
