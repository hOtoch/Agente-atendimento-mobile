import { describe, expect, it } from "vitest"

import { formatarPercentualQualidade, formatarPontos, ROTULO_METRICA, variacaoEmPontos } from "./formatar"

describe("formatar (Qualidade da IA)", () => {
  it("percentual já vem de 0 a 100, com vírgula decimal; null vira traço", () => {
    expect(formatarPercentualQualidade(87.5)).toBe("87,5%")
    expect(formatarPercentualQualidade(100)).toBe("100%")
    expect(formatarPercentualQualidade(null)).toBe("—")
  })

  it("variação em pontos percentuais", () => {
    expect(formatarPontos(2.1)).toBe("+2,1 pp")
    expect(formatarPontos(-0.5)).toBe("-0,5 pp")
    expect(formatarPontos(0)).toBe("0 pp")
  })

  it("variacaoEmPontos: subir é sempre bom; null quando não há comparação", () => {
    expect(variacaoEmPontos(null)).toBeNull()
    expect(variacaoEmPontos(2.1)).toMatchObject({ texto: "+2,1 pp", tom: "bom", direcao: "alta" })
    expect(variacaoEmPontos(-3)).toMatchObject({ texto: "-3 pp", tom: "ruim", direcao: "baixa" })
    expect(variacaoEmPontos(0)).toMatchObject({ texto: "0 pp", tom: "neutro", direcao: "estavel" })
    expect(variacaoEmPontos(2.1)?.descricao).toBe("aumento de 2,1 pontos percentuais em relação ao período anterior")
  })

  it("rótulos das quatro métricas", () => {
    expect(ROTULO_METRICA).toEqual({
      regras: "Regras respeitadas",
      ferramenta: "Ferramenta certa",
      fala_fiel: "Fala fiel",
      eficiencia: "Eficiência",
    })
  })
})
