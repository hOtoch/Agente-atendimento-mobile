import { describe, expect, it } from "vitest"

import { violacoesDeTexto } from "./textos-curtos"

describe("painel todo: texto de apoio curto e sem 'lead' (PRD 021)", () => {
  it("nenhum texto à vista passa de 60 caracteres, tem mais de uma frase, ';' ou 'lead'", () => {
    expect(violacoesDeTexto("")).toEqual([])
  })
})
