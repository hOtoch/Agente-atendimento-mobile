import { describe, expect, it } from "vitest"

import { mensagem } from "@/features/inbox/fixtures"

import { casarMensagensDaIa } from "./casar-mensagens"

const item = (id: string, lado: "cliente" | "atendente", texto: string | null, tipo = "texto") => ({ id, lado, tipo, texto })

describe("casarMensagensDaIa", () => {
  const gravadas = [
    mensagem({ id: "g1", autor: "cliente", texto: "Oi" }),
    mensagem({ id: "g2", autor: "ia", texto: "Olá!" }),
    mensagem({ id: "g3", autor: "vendedor", texto: "Sou o Pedro" }),
    mensagem({ id: "g4", autor: "ia", texto: "Posso ajudar?" }),
  ]

  it("liga a n-ésima resposta do chat à n-ésima mensagem que não é do cliente", () => {
    const mapa = casarMensagensDaIa(
      [item("a", "cliente", "Oi"), item("b", "atendente", "Olá!"), item("c", "atendente", "Sou o Pedro"), item("d", "atendente", "Posso ajudar?")],
      gravadas,
    )
    expect([...mapa.entries()].map(([k, v]) => [k, v.id])).toEqual([["b", "g2"], ["d", "g4"]])
  })

  it("sem as mensagens gravadas, não liga nada", () => {
    expect(casarMensagensDaIa([item("b", "atendente", "Olá!")], undefined).size).toBe(0)
  })

  it("texto diferente não liga (evita apontar a mensagem errada)", () => {
    expect(casarMensagensDaIa([item("b", "atendente", "Outra coisa")], gravadas).size).toBe(0)
  })

  it("resposta do chat ainda não gravada fica sem ligação", () => {
    const mapa = casarMensagensDaIa([item("b", "atendente", "Olá!"), item("x", "atendente", "Nova")], gravadas.slice(0, 2))
    expect([...mapa.keys()]).toEqual(["b"])
  })

  it("áudio liga pelo tipo, sem comparar texto", () => {
    const audio = [mensagem({ id: "g9", autor: "ia", tipo: "audio", texto: "texto falado" })]
    expect(casarMensagensDaIa([item("b", "atendente", null, "audio")], audio).get("b")?.id).toBe("g9")
  })
})
