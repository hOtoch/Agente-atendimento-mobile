import { describe, expect, it } from "vitest"

import { formatarNumeroWhatsapp } from "./numero"

describe("formatarNumeroWhatsapp", () => {
  it("celular com DDI: tira o 55 e formata (DD) 9XXXX-XXXX", () => {
    expect(formatarNumeroWhatsapp("5511987654321")).toBe("(11) 98765-4321")
  })

  it("fixo com DDI: (DD) XXXX-XXXX", () => {
    expect(formatarNumeroWhatsapp("551133334444")).toBe("(11) 3333-4444")
  })

  it("sem DDI também formata", () => {
    expect(formatarNumeroWhatsapp("11987654321")).toBe("(11) 98765-4321")
  })

  it("formato desconhecido volta como veio", () => {
    expect(formatarNumeroWhatsapp("12345")).toBe("12345")
    expect(formatarNumeroWhatsapp("+1 415 555 0100")).toBe("+1 415 555 0100")
  })
})
