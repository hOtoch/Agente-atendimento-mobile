import { describe, expect, it } from "vitest"

import { serieDiaria } from "./fixtures"
import { totalDaSerie } from "./destaques"

describe("totalDaSerie", () => {
  it("soma as conversas novas de 3 dias (4, 6 e 2)", () => {
    const series = serieDiaria("2026-11-01", 3).map((p, i) => ({ ...p, conversas_novas: [4, 6, 2][i] }))
    expect(totalDaSerie(series, "conversas_novas")).toBe(12)
  })

  it("soma as mensagens recebidas", () => {
    const series = serieDiaria("2026-11-01", 3).map((p, i) => ({ ...p, mensagens_recebidas: [10, 20, 5][i] }))
    expect(totalDaSerie(series, "mensagens_recebidas")).toBe(35)
  })

  it("série vazia soma zero", () => {
    expect(totalDaSerie([], "conversas_novas")).toBe(0)
  })
})
