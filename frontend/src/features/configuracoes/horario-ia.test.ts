import { describe, expect, it } from "vitest"

import {
  corpoParaForm,
  distribuirErros,
  ERRO_FIM,
  ERRO_NENHUM_DIA,
  formParaCorpo,
  respostaValida,
  temErros,
  validarForm,
  type FormHorarioIa,
} from "./horario-ia"

const aberto = { aberto: true, inicio: "09:00", fim: "18:00" }
const fechado = { aberto: false, inicio: "09:00", fim: "18:00" }
const SEMANA: FormHorarioIa["dias"] = [aberto, aberto, aberto, aberto, aberto, fechado, fechado]

describe("horario-ia", () => {
  it("converte a resposta da API para o formulário, com horário padrão nos dias fechados", () => {
    const form = corpoParaForm({
      modo: "proprio",
      dias: [
        { aberto: true, inicio: "08:30:00", fim: "12:00" },
        { aberto: false, inicio: null, fim: null },
      ],
    })
    expect(form.modo).toBe("proprio")
    expect(form.dias[0]).toEqual({ aberto: true, inicio: "08:30", fim: "12:00" })
    expect(form.dias[1]).toEqual({ aberto: false, inicio: "09:00", fim: "18:00" })
  })

  it("monta o corpo completo: dias fechados sem horário", () => {
    const corpo = formParaCorpo({ modo: "proprio", dias: SEMANA }, { modo: "24h", dias: SEMANA })
    expect(corpo.modo).toBe("proprio")
    expect(corpo.dias).toHaveLength(7)
    expect(corpo.dias?.[0]).toEqual({ aberto: true, inicio: "09:00", fim: "18:00" })
    expect(corpo.dias?.[6]).toEqual({ aberto: false, inicio: null, fim: null })
  })

  it("em 24h manda a grade do último salvo, não a edição pendente", () => {
    const pendente = [{ aberto: true, inicio: "", fim: "" }, ...SEMANA.slice(1)]
    const corpo = formParaCorpo({ modo: "24h", dias: pendente }, { modo: "24h", dias: SEMANA })
    expect(corpo.modo).toBe("24h")
    expect(corpo.dias?.[0]).toEqual({ aberto: true, inicio: "09:00", fim: "18:00" })
  })

  it("valida: fim depois do início, no dia certo", () => {
    const dias = SEMANA.map((d, i) => (i === 2 ? { aberto: true, inicio: "18:00", fim: "09:00" } : d))
    const erros = validarForm({ modo: "proprio", dias })
    expect(erros.porDia[2]?.fim).toBe(ERRO_FIM)
    expect(Object.keys(erros.porDia)).toEqual(["2"])
  })

  it("valida: fim igual ao início também é erro", () => {
    const dias = SEMANA.map((d, i) => (i === 0 ? { aberto: true, inicio: "09:00", fim: "09:00" } : d))
    expect(validarForm({ modo: "proprio", dias }).porDia[0]?.fim).toBe(ERRO_FIM)
  })

  it("valida: ao menos um dia aberto", () => {
    const dias = SEMANA.map((d) => ({ ...d, aberto: false }))
    const erros = validarForm({ modo: "proprio", dias })
    expect(erros.dias).toBe(ERRO_NENHUM_DIA)
    expect(temErros(erros)).toBe(true)
  })

  it("valida: dia fechado não é conferido e 24h não tem regra", () => {
    const dias = SEMANA.map((d, i) => (i === 6 ? { aberto: false, inicio: "18:00", fim: "09:00" } : d))
    expect(temErros(validarForm({ modo: "proprio", dias }))).toBe(false)
    expect(temErros(validarForm({ modo: "24h", dias: dias.map((d) => ({ ...d, aberto: false })) }))).toBe(false)
  })

  it("distribui os erros 422 por dia, pela grade e como mensagem geral", () => {
    const r = distribuirErros([
      { caminho: "dias[3].fim", mensagem: "deve ser depois do início" },
      { caminho: "dias[1].inicio", mensagem: "horário inválido" },
      { caminho: "dias", mensagem: "deixe ao menos um dia aberto" },
      { caminho: "outro", mensagem: "falhou" },
    ])
    expect(r.erros.porDia[3]).toEqual({ fim: "deve ser depois do início" })
    expect(r.erros.porDia[1]).toEqual({ inicio: "horário inválido" })
    expect(r.erros.dias).toBe("deixe ao menos um dia aberto")
    expect(r.gerais).toEqual(["falhou"])
  })

  it("só aceita resposta com modo e 7 dias", () => {
    expect(respostaValida({ modo: "24h", dias: SEMANA })).toBe(true)
    expect(respostaValida({ modo: "24h", dias: [] })).toBe(false)
    expect(respostaValida({ ligado: false })).toBe(false)
    expect(respostaValida(undefined)).toBe(false)
  })
})
