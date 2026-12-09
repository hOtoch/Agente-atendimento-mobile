import { describe, expect, it } from "vitest"

import { metricasCompletas, metricasVazias } from "./fixtures"
import { INDICADORES_PRINCIPAIS, INDICADORES_TECNICOS, semDados, tomDaVariacao } from "./indicadores"

describe("tomDaVariacao", () => {
  it("maior-melhor: alta é boa, queda é ruim", () => {
    expect(tomDaVariacao("maior-melhor", 10)).toBe("bom")
    expect(tomDaVariacao("maior-melhor", -10)).toBe("ruim")
  })

  it("menor-melhor: custo subindo não é bom", () => {
    expect(tomDaVariacao("menor-melhor", 10)).toBe("ruim")
    expect(tomDaVariacao("menor-melhor", -10)).toBe("bom")
  })

  it("neutro, estável ou sem comparação nunca ganham cor de bom/ruim", () => {
    expect(tomDaVariacao("neutro", 50)).toBe("neutro")
    expect(tomDaVariacao("maior-melhor", 0)).toBe("neutro")
    expect(tomDaVariacao("menor-melhor", null)).toBe("neutro")
  })
})

describe("indicadores principais", () => {
  it("são 5, na ordem", () => {
    expect(INDICADORES_PRINCIPAIS.map((i) => i.chave)).toEqual([
      "conversas_ativas",
      "acordos_fechados",
      "taxa_conversao",
      "tempo_resposta_media_ms",
      "taxa_handoff",
    ])
    expect(INDICADORES_PRINCIPAIS.map((i) => i.rotulo)).toEqual([
      "Conversas atendidas",
      "Acordos fechados",
      "Taxa de conversão",
      "Tempo médio de resposta",
      "Passadas ao vendedor",
    ])
  })

  it("os técnicos são gasto, custo por conversa e erros", () => {
    expect(INDICADORES_TECNICOS.map((i) => i.rotulo)).toEqual(["Gasto com a IA", "Custo por conversa", "Erros"])
  })

  it("todas as chaves existem nos KPIs da API", () => {
    const { kpis } = metricasCompletas()
    for (const i of [...INDICADORES_PRINCIPAIS, ...INDICADORES_TECNICOS]) expect(kpis[i.chave]).toBeDefined()
  })
})

describe("semDados", () => {
  it("é verdadeiro sem conversas, mensagens nem chamadas à IA", () => {
    expect(semDados(metricasVazias())).toBe(true)
  })

  it("é falso havendo atividade no período", () => {
    expect(semDados(metricasCompletas())).toBe(false)
  })
})
