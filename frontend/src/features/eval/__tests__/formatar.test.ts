import { describe, expect, it } from "vitest"

import { alvosDaTentativa, historicoComoEventos, tentativaInicial, type TentativaLida } from "../formatar"

function tentativa(numero: number, sobre: Partial<TentativaLida> = {}): TentativaLida {
  return { numero, passou: true, erro: null, naoExecutado: null, checagens: [], juiz: null, eventos: [], ...sobre }
}

describe("tentativaInicial", () => {
  it("abre na primeira tentativa reprovada", () => {
    expect(tentativaInicial([tentativa(1), tentativa(2, { passou: false }), tentativa(3, { passou: false })])).toBe(2)
  })

  it("com todas aprovadas abre a primeira", () => {
    expect(tentativaInicial([tentativa(1), tentativa(2), tentativa(3)])).toBe(1)
  })

  it("tentativa que não contou não é reprovada", () => {
    expect(tentativaInicial([tentativa(1, { passou: null }), tentativa(2)])).toBe(1)
  })

  it("usa o número da tentativa, não a posição", () => {
    expect(tentativaInicial([tentativa(4), tentativa(7, { passou: false })])).toBe(7)
  })

  it("sem tentativas devolve 1", () => {
    expect(tentativaInicial([])).toBe(1)
  })
})

describe("alvosDaTentativa", () => {
  const checagens = [
    { nome: "passou", passou: true, aplicavel: true, motivo: "" },
    { nome: "reprovou", passou: false, aplicavel: true, motivo: "citou preço" },
    { nome: "nao_se_aplica", passou: false, aplicavel: false, motivo: "" },
  ]

  it("juiz rodou: critérios mais as checagens aplicáveis que reprovaram", () => {
    const juiz = { indisponivel: false, erro: null, criterios: [{ id: "k1", aprovado: true, motivo: "" }] }
    expect(alvosDaTentativa(tentativa(1, { checagens, juiz }))).toEqual([
      { alvo: "criterio", alvo_id: "k1" },
      { alvo: "checagem", alvo_id: "reprovou" },
    ])
  })

  it("juiz rodou: checagem que passou ou não se aplica não entra", () => {
    const juiz = { indisponivel: false, erro: null, criterios: [{ id: "k1", aprovado: true, motivo: "" }] }
    const semReprovada = checagens.filter((c) => c.nome !== "reprovou")
    expect(alvosDaTentativa(tentativa(1, { checagens: semReprovada, juiz }))).toEqual([{ alvo: "criterio", alvo_id: "k1" }])
  })

  // Spec 039 (2026-12-15, visto na tela local): caso sem rubrica com tudo passando não tinha nada para marcar.
  it("sem critério do juiz e nada reprovado: as checagens aplicáveis", () => {
    const semReprovada = checagens.filter((c) => c.nome !== "reprovou")
    expect(alvosDaTentativa(tentativa(1, { checagens: semReprovada }))).toEqual([{ alvo: "checagem", alvo_id: "passou" }])
  })

  it("juiz indisponível: só a checagem reprovada", () => {
    const juiz = { indisponivel: true, erro: null, criterios: [] }
    expect(alvosDaTentativa(tentativa(1, { checagens, juiz }))).toEqual([{ alvo: "checagem", alvo_id: "reprovou" }])
  })
})

describe("historicoComoEventos", () => {
  it("vira falas e ferramentas, juntando o pedido ao resultado e ignorando o sistema", () => {
    const caso = {
      historico: [
        { papel: "user", blocos: [{ tipo: "texto", texto: "oi" }] },
        { papel: "system", blocos: [{ tipo: "texto", texto: "ESTADO" }] },
        {
          papel: "assistant",
          blocos: [
            { tipo: "texto", texto: "vou ver" },
            { tipo: "chamada_ferramenta", id: "t1", nome: "buscar", entrada: { q: 1 } },
          ],
        },
        { papel: "user", blocos: [{ tipo: "resultado_ferramenta", id_chamada: "t1", conteudo: "{\"a\":1}", erro: true }] },
        { papel: "assistant", blocos: [{ tipo: "texto", texto: "achei" }] },
      ],
    }
    expect(historicoComoEventos(caso)).toEqual([
      { tipo: "cliente", texto: "oi" },
      { tipo: "agente", texto: "vou ver" },
      { tipo: "ferramenta", nome: "buscar", entrada: { q: 1 }, resultado: "{\"a\":1}", erro: true },
      { tipo: "agente", texto: "achei" },
    ])
  })

  it("sem histórico devolve lista vazia", () => {
    expect(historicoComoEventos({})).toEqual([])
  })
})
