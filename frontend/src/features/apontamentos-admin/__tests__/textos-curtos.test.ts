import { describe, expect, it } from "vitest"

import { violacoesDeTexto } from "@/test/textos-curtos"

describe("Erros apontados (admin): textos curtos (PRD 021)", () => {
  it("todo texto de apoio tem até 60 caracteres, uma frase, sem ';' e sem 'lead'", () => {
    expect(violacoesDeTexto("features/apontamentos-admin")).toEqual([])
  })
})
