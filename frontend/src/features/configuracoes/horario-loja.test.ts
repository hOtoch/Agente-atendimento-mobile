import { describe, expect, it } from "vitest"

import {
  corpoParaForm,
  distribuirErros,
  ERRO_FIM,
  ERRO_NENHUM_DIA,
  ERRO_OBSERVACAO,
  formParaCorpo,
  resumoHorarioLoja,
  respostaValida,
  temErros,
  validarForm,
  type FormHorarioLoja,
} from "./horario-loja"

const aberto = { aberto: true, inicio: "09:00", fim: "18:00" }
const sab = { aberto: true, inicio: "09:00", fim: "13:00" }
const fechado = { aberto: false, inicio: "09:00", fim: "18:00" }
const SEMANA: FormHorarioLoja["dias"] = [aberto, aberto, aberto, aberto, aberto, sab, fechado]

describe("horario-loja: conversão", () => {
  it("a resposta vira formulário (segundos cortados, horário padrão nos dias fechados)", () => {
    const form = corpoParaForm({
      cadastrado: true,
      observacao: "Feriados: fechado",
      texto_antigo: null,
      dias: [
        { aberto: true, inicio: "08:30:00", fim: "12:00" },
        { aberto: false, inicio: null, fim: null },
      ],
    })
    expect(form.observacao).toBe("Feriados: fechado")
    expect(form.dias[0]).toEqual({ aberto: true, inicio: "08:30", fim: "12:00" })
    expect(form.dias[1]).toEqual({ aberto: false, inicio: "09:00", fim: "18:00" })
  })

  it("o corpo do PUT tem os 7 dias e dia fechado sem horário", () => {
    const corpo = formParaCorpo({ dias: SEMANA, observacao: "  Feriados: fechado " })
    expect(corpo.dias).toHaveLength(7)
    expect(corpo.dias?.[0]).toEqual({ aberto: true, inicio: "09:00", fim: "18:00" })
    expect(corpo.dias?.[6]).toEqual({ aberto: false, inicio: null, fim: null })
    expect(corpo.observacao).toBe("Feriados: fechado")
  })

  it("respostaValida pede cadastrado e os 7 dias", () => {
    expect(respostaValida({ cadastrado: false, dias: SEMANA, observacao: "" })).toBe(true)
    expect(respostaValida({ cadastrado: false, dias: [], observacao: "" })).toBe(false)
    expect(respostaValida({ dias: SEMANA })).toBe(false)
    expect(respostaValida(null)).toBe(false)
  })
})

describe("horario-loja: validação (mesmas regras do backend)", () => {
  it("grade e observação certas não têm erro", () => {
    expect(temErros(validarForm({ dias: SEMANA, observacao: "ok" }))).toBe(false)
  })

  it("todos fechados: erro na grade", () => {
    const erros = validarForm({ dias: SEMANA.map(() => fechado), observacao: "" })
    expect(erros.dias).toBe(ERRO_NENHUM_DIA)
    expect(temErros(erros)).toBe(true)
  })

  it("fim igual ou antes do início: erro no fim do dia", () => {
    const dias = SEMANA.map((d, i) => (i === 3 ? { aberto: true, inicio: "18:00", fim: "18:00" } : d))
    expect(validarForm({ dias, observacao: "" }).porDia[3]).toEqual({ fim: ERRO_FIM })
  })

  it("observação acima de 200 caracteres: erro", () => {
    expect(validarForm({ dias: SEMANA, observacao: "x".repeat(201) }).observacao).toBe(ERRO_OBSERVACAO)
    expect(validarForm({ dias: SEMANA, observacao: "x".repeat(200) }).observacao).toBeUndefined()
  })
})

describe("horario-loja: erros 422 da API", () => {
  it("distribui dias[N].fim, dias e observacao", () => {
    const r = distribuirErros([
      { caminho: "dias[3].fim", mensagem: "fim" },
      { caminho: "dias", mensagem: "nenhum" },
      { caminho: "observacao", mensagem: "longa" },
      { caminho: "outro", mensagem: "geral" },
    ])
    expect(r.erros.porDia[3]).toEqual({ fim: "fim" })
    expect(r.erros.dias).toBe("nenhum")
    expect(r.erros.observacao).toBe("longa")
    expect(r.gerais).toEqual(["geral"])
  })
})

describe("horario-loja: resumo para o bloco", () => {
  it("agrupa dias seguidos com o mesmo horário", () => {
    expect(resumoHorarioLoja(true, SEMANA)).toBe("Seg–sex 9h–18h, sáb 9h–13h")
  })

  it("não cadastrado", () => {
    expect(resumoHorarioLoja(false, SEMANA)).toBe("Não cadastrado")
  })

  it("minutos aparecem quando não são zero; dois dias usam 'e'; dia solto fica sozinho", () => {
    const dias = [
      { aberto: true, inicio: "08:30", fim: "12:00" },
      { aberto: true, inicio: "08:30", fim: "12:00" },
      fechado,
      { aberto: true, inicio: "10:00", fim: "20:15" },
      fechado,
      fechado,
      { aberto: true, inicio: "10:00", fim: "14:00" },
    ]
    expect(resumoHorarioLoja(true, dias)).toBe("Seg e ter 8h30–12h, qui 10h–20h15, dom 10h–14h")
  })

  it("todos os dias iguais", () => {
    expect(resumoHorarioLoja(true, SEMANA.map(() => aberto))).toBe("Seg–dom 9h–18h")
  })
})
