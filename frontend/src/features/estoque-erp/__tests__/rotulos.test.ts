import { describe, expect, it } from "vitest"

import {
  CODIGOS_ALERTA,
  CODIGOS_MOTIVO,
  CODIGOS_SITUACAO,
  ROTULO_ALERTA,
  ROTULO_MOTIVO,
  ROTULO_SITUACAO,
} from "../rotulos"

describe("rótulos do cadastro do ERP", () => {
  it("todo código de motivo tem rótulo", () => {
    expect([...CODIGOS_MOTIVO].sort()).toEqual(
      [
        "tipo_nao_classificado",
        "disponibilidade_nao_classificada",
        "modelo_incerto",
        "marca_incerta",
        "capacidade_incerta",
        "estado_incerto",
        "modelo_com_imei",
      ].sort(),
    )
    for (const codigo of CODIGOS_MOTIVO) expect(ROTULO_MOTIVO[codigo].trim()).not.toBe("")
    expect(ROTULO_MOTIVO.modelo_incerto).toBe("Não sabemos o modelo")
    expect(ROTULO_MOTIVO.modelo_com_imei).toBe("O nome tem IMEI ou número de série")
  })

  it("todo código de alerta tem rótulo", () => {
    expect([...CODIGOS_ALERTA].sort()).toEqual(["nada_importado", "pendentes_antigos", "queda_forte"])
    for (const codigo of CODIGOS_ALERTA) expect(ROTULO_ALERTA[codigo].trim()).not.toBe("")
    expect(ROTULO_ALERTA.nada_importado).toBe("Nenhum aparelho entrou na última sincronização")
    expect(ROTULO_ALERTA.pendentes_antigos).toBe("Aparelhos esperando revisão há mais de 1 dia")
  })

  it("toda situação tem rótulo", () => {
    expect([...CODIGOS_SITUACAO].sort()).toEqual(
      ["a_venda", "celular", "fora", "fora_de_venda", "nao_classificado"].sort(),
    )
    for (const codigo of CODIGOS_SITUACAO) expect(ROTULO_SITUACAO[codigo].trim()).not.toBe("")
  })

  it("rótulos são curtos, de uma frase e sem ponto e vírgula", () => {
    const todos = [
      ...Object.values(ROTULO_MOTIVO),
      ...Object.values(ROTULO_ALERTA),
      ...Object.values(ROTULO_SITUACAO),
    ]
    for (const texto of todos) {
      expect(texto.length).toBeLessThanOrEqual(60)
      expect(texto).not.toContain(";")
    }
  })
})
