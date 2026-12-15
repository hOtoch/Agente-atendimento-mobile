import { describe, expect, it } from "vitest"

import {
  CAPITULOS,
  abaAoEscolherCapitulo,
  capituloDaAba,
  estadoDosCapitulos,
  itensDaTrilha,
  posicaoNaTrilha,
  proximaQueFalta,
  vizinhas,
} from "./capitulos"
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

const TODAS_OBRIGATORIAS: IdPasso[] = [
  "negocio",
  "loja",
  "vendedores",
  "preco",
  "pagamento",
  "taxas",
  "troca",
  "estoque",
  "whatsapp",
]

describe("itensDaTrilha", () => {
  it("Negócio e Loja completas, atual Vendedores: feita, feita, agora e o resto falta, em 3 grupos", () => {
    const grupos = itensDaTrilha(estadoFalso({ abas: completas("negocio", "loja") }), "vendedores")
    expect(grupos.map((g) => g.titulo)).toEqual(["Sua loja", "Suas regras", "Conectar"])
    expect(grupos.map((g) => g.itens.length)).toEqual([4, 5, 2])
    expect(grupos[0].itens.map((i) => [i.id, i.estado])).toEqual([
      ["negocio", "feita"],
      ["loja", "feita"],
      ["vendedores", "agora"],
      ["atendimento", "falta"],
    ])
    expect(grupos[1].itens.every((i) => i.estado === "falta")).toBe(true)
    expect(grupos[2].itens.every((i) => i.estado === "falta")).toBe(true)
  })

  it("usa os rótulos de PASSOS e marca a opcional", () => {
    const itens = itensDaTrilha(estadoFalso(), "negocio").flatMap((g) => g.itens)
    for (const item of itens) {
      const passo = PASSOS.find((p) => p.id === item.id)!
      expect(item.rotulo).toBe(passo.rotulo)
      expect(!!item.opcional).toBe(!!passo.opcional)
    }
    expect(itens.find((i) => i.id === "atendimento")?.opcional).toBe(true)
  })

  it("Taxas adiada: o item Taxas é adiada", () => {
    const grupos = itensDaTrilha(estadoFalso({ abas: { taxas: { adiada: true } } }), "negocio")
    expect(grupos[1].itens.find((i) => i.id === "taxas")?.estado).toBe("adiada")
  })

  it("adiada vale mesmo com completa=true (como o servidor manda); a atual prevalece sobre tudo", () => {
    const estado = estadoFalso({
      abas: {
        taxas: { completa: true, adiada: true },
        preco: { completa: true },
      },
    })
    const itens = itensDaTrilha(estado, "preco").flatMap((g) => g.itens)
    expect(itens.find((i) => i.id === "taxas")?.estado).toBe("adiada")
    expect(itens.find((i) => i.id === "preco")?.estado).toBe("agora")
  })
})

describe("proximaQueFalta", () => {
  it("atual Preço, Pagamento completa e Taxas falta: Taxas", () => {
    const estado = estadoFalso({
      abas: completas("negocio", "loja", "vendedores", "pagamento"),
    })
    expect(proximaQueFalta(estado, "preco")).toBe("taxas")
  })

  it("pula a que já está resolvida logo depois da atual", () => {
    const estado = estadoFalso({
      abas: completas("negocio", "loja", "vendedores", "pagamento", "taxas"),
    })
    expect(proximaQueFalta(estado, "preco")).toBe("troca")
  })

  it("tudo completo ou adiado: revisão", () => {
    const estado = estadoFalso({
      abas: {
        ...completas(...TODAS_OBRIGATORIAS.filter((a) => a !== "taxas")),
        taxas: { adiada: true },
      },
    })
    expect(proximaQueFalta(estado, "preco")).toBe("revisao")
    expect(proximaQueFalta(estado, "revisao")).toBe("revisao")
  })

  it("só Negócio faltando e atual Estoque: volta para Negócio", () => {
    const estado = estadoFalso({
      abas: completas(...TODAS_OBRIGATORIAS.filter((a) => a !== "negocio")),
    })
    expect(proximaQueFalta(estado, "estoque")).toBe("negocio")
  })

  it("Atendimento (opcional) sem resposta nunca é escolhida", () => {
    const estado = estadoFalso({
      abas: completas("negocio", "loja", "vendedores"),
    })
    expect(proximaQueFalta(estado, "vendedores")).toBe("preco")
    const tudo = estadoFalso({ abas: completas(...TODAS_OBRIGATORIAS) })
    expect(proximaQueFalta(tudo, "vendedores")).toBe("revisao")
  })

  it("nunca devolve a atual, mesmo que o estado ainda a mostre pendente", () => {
    const estado = estadoFalso({
      abas: completas(...TODAS_OBRIGATORIAS.filter((a) => a !== "troca")),
    })
    expect(proximaQueFalta(estado, "troca")).toBe("revisao")
    const so = estadoFalso({
      abas: completas(...TODAS_OBRIGATORIAS.filter((a) => a !== "negocio")),
    })
    expect(proximaQueFalta(so, "negocio")).toBe("revisao")
  })
})

describe("posicaoNaTrilha", () => {
  it("Vendedores é a 3ª de 11", () => {
    expect(posicaoNaTrilha("vendedores")).toEqual({ n: 3, total: 11 })
  })

  it("segue a ordem dos capítulos: Atendimento é a 4ª, Revisão a 11ª", () => {
    expect(posicaoNaTrilha("atendimento")).toEqual({ n: 4, total: 11 })
    expect(posicaoNaTrilha("negocio")).toEqual({ n: 1, total: 11 })
    expect(posicaoNaTrilha("revisao")).toEqual({ n: 11, total: 11 })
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
