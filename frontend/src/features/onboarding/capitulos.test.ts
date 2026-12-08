import { describe, expect, it } from "vitest"

import { CAPITULOS, abaAoEscolherCapitulo, capituloDaAba, estadoDosCapitulos, vizinhas } from "./capitulos"
import { estadoFalso } from "./api-falsa"
import { PASSOS, type IdPasso } from "./passos"

const LOJA_COMPLETA: IdPasso[] = ["negocio", "loja", "vendedores"]

function completas(...abas: IdPasso[]) {
  return Object.fromEntries(abas.map((a) => [a, { completa: true }])) as Partial<
    Record<IdPasso, { completa: boolean }>
  >
}

describe("CAPITULOS", () => {
  it("agrupa as 11 abas, cada uma uma só vez", () => {
    expect(CAPITULOS.map((c) => c.id)).toEqual(["loja", "regras", "conectar"])
    expect(CAPITULOS.map((c) => c.titulo)).toEqual(["Sua loja", "Suas regras", "Conectar"])
    expect(CAPITULOS.flatMap((c) => c.abas).sort()).toEqual(PASSOS.map((p) => p.id).sort())
  })

  it("capituloDaAba devolve o capítulo de cada aba", () => {
    expect(capituloDaAba("negocio")).toBe("loja")
    expect(capituloDaAba("atendimento")).toBe("loja")
    expect(capituloDaAba("taxas")).toBe("regras")
    expect(capituloDaAba("estoque")).toBe("regras")
    expect(capituloDaAba("whatsapp")).toBe("conectar")
    expect(capituloDaAba("revisao")).toBe("conectar")
  })
})

describe("estadoDosCapitulos", () => {
  it("aba loja aberta: Sua loja = agora (2 de 4); os outros = a seguir", () => {
    const itens = estadoDosCapitulos(estadoFalso(), "loja")
    expect(itens).toEqual([
      { id: "loja", titulo: "Sua loja", estado: "agora", detalhe: "2 de 4" },
      { id: "regras", titulo: "Suas regras", estado: "a-seguir" },
      { id: "conectar", titulo: "Conectar", estado: "a-seguir" },
    ])
  })

  it("Sua loja fica pronto com negócio, loja e vendedores completos e atendimento vazio", () => {
    const itens = estadoDosCapitulos(estadoFalso({ abas: completas(...LOJA_COMPLETA) }), "preco")
    expect(itens[0].estado).toBe("pronto")
    expect(itens[0].detalhe).toBeUndefined()
    expect(itens[1]).toMatchObject({ estado: "agora", detalhe: "1 de 5" })
  })

  it("o capítulo atual prevalece sobre pronto", () => {
    const itens = estadoDosCapitulos(estadoFalso({ abas: completas(...LOJA_COMPLETA) }), "atendimento")
    expect(itens[0]).toMatchObject({ estado: "agora", detalhe: "4 de 4" })
  })

  it("taxas adiada para a reunião conta como completa", () => {
    const abas = {
      ...completas("preco", "pagamento", "troca", "estoque"),
      taxas: { adiada: true },
    }
    const itens = estadoDosCapitulos(estadoFalso({ abas }), "whatsapp")
    expect(itens[1].estado).toBe("pronto")
  })

  it("adiada conta como completa mesmo se o servidor mandar completa=false", () => {
    const estado = estadoFalso({ abas: completas("preco", "pagamento", "troca", "estoque") })
    const taxas = estado.abas.find((a) => a.aba === "taxas")!
    taxas.completa = false
    taxas.adiada = true
    expect(estadoDosCapitulos(estado, "whatsapp")[1].estado).toBe("pronto")
  })

  it("uma aba obrigatória pendente mantém o capítulo a seguir", () => {
    const itens = estadoDosCapitulos(estadoFalso({ abas: completas("preco", "pagamento", "troca") }), "loja")
    expect(itens[1].estado).toBe("a-seguir")
  })
})

describe("abaAoEscolherCapitulo", () => {
  it("abre a primeira pendente: preço completo e pagamento pendente → pagamento", () => {
    const estado = estadoFalso({ abas: completas("preco") })
    expect(abaAoEscolherCapitulo(estado, "regras")).toBe("pagamento")
  })

  it("tudo completo → a primeira aba do capítulo", () => {
    const estado = estadoFalso({ abas: completas("preco", "pagamento", "troca", "estoque", "taxas") })
    expect(abaAoEscolherCapitulo(estado, "regras")).toBe("preco")
  })

  it("ignora a opcional: atendimento vazio não é pendência", () => {
    const estado = estadoFalso({ abas: completas(...LOJA_COMPLETA) })
    expect(abaAoEscolherCapitulo(estado, "loja")).toBe("negocio")
  })

  it("pula as adiadas", () => {
    const estado = estadoFalso({ abas: { ...completas("preco", "pagamento"), taxas: { adiada: true } } })
    expect(abaAoEscolherCapitulo(estado, "regras")).toBe("troca")
  })
})

describe("vizinhas", () => {
  it("atendimento: anterior vendedores, próxima preco", () => {
    expect(vizinhas("atendimento")).toEqual({ anterior: "vendedores", proxima: "preco" })
  })

  it("pontas: negocio sem anterior, revisao sem próxima", () => {
    expect(vizinhas("negocio").anterior).toBeNull()
    expect(vizinhas("revisao")).toEqual({ anterior: "whatsapp", proxima: null })
  })
})

describe("descrições das etapas", () => {
  it("nenhuma tem mais de uma frase", () => {
    for (const p of PASSOS) {
      const texto = p.descricao.trim()
      expect(texto.length, p.id).toBeGreaterThan(0)
      expect(texto.replace(/[.!?]$/, ""), p.id).not.toMatch(/[.!?]\s/)
      expect(texto.length, p.id).toBeLessThanOrEqual(80)
    }
  })
})
