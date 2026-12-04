import { describe, expect, it } from "vitest"

import { participantesDoTxt } from "./participantes"

describe("participantesDoTxt", () => {
  it("lê o formato Android, na ordem em que cada um fala", () => {
    const txt = [
      "12/03/2025 14:05 - As mensagens são protegidas com a criptografia de ponta a ponta.",
      "12/03/2025 14:06 - Cliente Um: oi, tem iPhone?",
      "12/03/2025 14:07 - Loja Centro: tem sim",
      "mensagem continuada na linha de baixo",
      "12/03/2025 14:08 - Cliente Um: quanto?",
    ].join("\n")
    expect(participantesDoTxt(txt)).toEqual(["Cliente Um", "Loja Centro"])
  })

  it("lê o formato iOS, com marca invisível e prefixo ~", () => {
    const txt = [
      "‎[12/03/2025, 14:06:10] ~ Maria Souza: oi",
      "[12/03/2025, 14:07:30] Loja Centro: olá, tudo bem?",
    ].join("\n")
    expect(participantesDoTxt(txt)).toEqual(["Maria Souza", "Loja Centro"])
  })

  it("aceita hora com AM/PM e espaço estreito antes dela", () => {
    const txt = "3/12/25, 2:06 PM - Loja Centro: oi"
    expect(participantesDoTxt(txt)).toEqual(["Loja Centro"])
  })

  it("devolve vazio quando não parece exportação do WhatsApp", () => {
    expect(participantesDoTxt("só um texto qualquer\nsem datas")).toEqual([])
  })

  it("aceita data com ponto como separador, como a API (ex.: 03.12.26)", () => {
    const txt = [
      "03.12.26, 14:06 - Cliente Um: oi",
      "03.12.26, 14:07 - Loja Centro: tem sim",
      "[03.12.2026, 14:08:10] Gerente: ola",
    ].join("\n")
    expect(participantesDoTxt(txt)).toEqual(["Cliente Um", "Loja Centro", "Gerente"])
  })

  it("limita o nome a 80 caracteres, como a API", () => {
    const longo = "A".repeat(81)
    const limite = "B".repeat(80)
    const txt = [`12/03/2025 14:06 - ${longo}: oi`, `12/03/2025 14:07 - ${limite}: oi`].join("\n")
    expect(participantesDoTxt(txt)).toEqual([limite])
  })
})
