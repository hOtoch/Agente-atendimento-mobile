import { describe, expect, it } from "vitest"

import { formatarCustoResumo, formatarRodadas, formatarTokensResumo } from "./resumo-depuracao"

const resumo = { custo_usd: "0.012345", custo_parcial: false, rodadas: 3, tokens_entrada: 12000, tokens_saida: 850 }

describe("resumo da depuração", () => {
  it("formata o custo em dólar", () => {
    expect(formatarCustoResumo(resumo).replace(/\s/g, " ")).toBe("US$ 0,0123")
  })

  it("avisa quando o custo é parcial", () => {
    expect(formatarCustoResumo({ ...resumo, custo_parcial: true })).toMatch(/custo parcial/)
  })

  it("custo zerado (sem lead) vira US$ 0,00", () => {
    expect(formatarCustoResumo({ ...resumo, custo_usd: "0.000000" }).replace(/\s/g, " ")).toBe("US$ 0,00")
  })

  it("custo ilegível não quebra", () => {
    expect(formatarCustoResumo({ ...resumo, custo_usd: "" })).toBe("—")
  })

  it("formata tokens de entrada e saída com milhar", () => {
    expect(formatarTokensResumo(resumo)).toBe("12.000 entrada · 850 saída")
  })

  it("pluraliza as rodadas", () => {
    expect(formatarRodadas(0)).toBe("0 rodadas")
    expect(formatarRodadas(1)).toBe("1 rodada")
    expect(formatarRodadas(3)).toBe("3 rodadas")
  })
})
