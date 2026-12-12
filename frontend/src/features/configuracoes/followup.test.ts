import { describe, expect, it } from "vitest"

import { formParaCorpo, corpoParaForm, validarForm, type FormFollowup } from "./followup"

const CORPO = {
  ligado: true,
  horas_por_etapa: { interesse_qualificado: 2, interesse_identificado: 24 },
  max_tentativas: 3,
  intervalo_horas: 12,
  hora_inicio: "09:00",
  hora_fim: "18:00",
  max_dias_parado: 7,
  textos_etapas: null,
  recontato_antecedencia_dias: 2,
  retorno_ia_minutos: 5,
  retorno_apos_fala_vendedor: true,
  retorno_cliente_calado: true,
  retorno_calado_minutos: 15,
}

describe("follow-up: conversão API <-> formulário", () => {
  it("converte o corpo da API em campos de texto, com etapa vazia quando não configurada", () => {
    const f = corpoParaForm(CORPO)
    expect(f.ligado).toBe("sim")
    expect(f.horas.interesse_qualificado).toBe("2")
    expect(f.horas.interesse_identificado).toBe("24")
    expect(f.horas.novo_contato).toBe("")
    expect(f.max_tentativas).toBe("3")
    expect(f.hora_inicio).toBe("09:00")
  })

  it("ida e volta preserva os valores e descarta etapas vazias", () => {
    expect(formParaCorpo(corpoParaForm(CORPO))).toEqual(CORPO)
  })

  it("traz os textos da sequência e a antecedência do recontato para o formulário", () => {
    const f = corpoParaForm({
      ...CORPO,
      textos_etapas: { encerramento: "Fico à disposição." },
      recontato_antecedencia_dias: 5,
    })
    expect(f.textos).toEqual({ reabordagem: "", preocupacao: "", encerramento: "Fico à disposição." })
    expect(f.recontato_antecedencia_dias).toBe("5")
  })

  it("ida e volta dos textos descarta etapas em branco e vira null sem nenhuma", () => {
    const comTexto = { ...CORPO, textos_etapas: { reabordagem: "Oi!", encerramento: "Tchau." } }
    expect(formParaCorpo(corpoParaForm(comTexto))).toEqual(comTexto)
    const f = corpoParaForm(comTexto)
    f.textos.reabordagem = "   "
    expect(formParaCorpo(f).textos_etapas).toEqual({ encerramento: "Tchau." })
    f.textos.encerramento = ""
    expect(formParaCorpo(f).textos_etapas).toBeNull()
  })

  it("converte o prazo de retorno da IA, com null = nunca volta sozinha", () => {
    const f = corpoParaForm({ ...CORPO, retorno_ia_minutos: 10 })
    expect([f.retorno_ia_minutos, f.ia_nunca_volta]).toEqual(["10", false])
    const nunca = corpoParaForm({ ...CORPO, retorno_ia_minutos: null })
    expect(nunca.ia_nunca_volta).toBe(true)
    expect(nunca.retorno_ia_minutos).toBe("5")
  })

  it("formParaCorpo manda o número, ou null quando a IA nunca volta sozinha", () => {
    expect(formParaCorpo(form({ retorno_ia_minutos: "15" })).retorno_ia_minutos).toBe(15)
    expect(formParaCorpo(form({ ia_nunca_volta: true })).retorno_ia_minutos).toBeNull()
    expect(formParaCorpo(corpoParaForm({ ...CORPO, retorno_ia_minutos: null }))).toEqual({
      ...CORPO,
      retorno_ia_minutos: null,
    })
  })

  it("converte as opções do retorno (A, B e o prazo de B) nos dois sentidos", () => {
    const f = corpoParaForm({
      ...CORPO,
      retorno_apos_fala_vendedor: false,
      retorno_cliente_calado: false,
      retorno_calado_minutos: 30,
    })
    expect([f.retorno_apos_fala_vendedor, f.retorno_cliente_calado, f.retorno_calado_minutos]).toEqual([
      false,
      false,
      "30",
    ])
    expect(formParaCorpo(f)).toMatchObject({
      retorno_apos_fala_vendedor: false,
      retorno_cliente_calado: false,
      retorno_calado_minutos: 30,
    })
  })

  it("com a opção B desligada e o prazo ilegível, o corpo leva o padrão de 15 minutos", () => {
    const corpo = formParaCorpo(form({ retorno_cliente_calado: false, retorno_calado_minutos: "abc" }))
    expect(corpo.retorno_calado_minutos).toBe(15)
  })

  it("normaliza horário com segundos vindo da API", () => {
    const f = corpoParaForm({ ...CORPO, hora_inicio: "09:00:00", hora_fim: "18:30:00" })
    expect([f.hora_inicio, f.hora_fim]).toEqual(["09:00", "18:30"])
  })
})

function form(parcial: Partial<FormFollowup> = {}): FormFollowup {
  return { ...corpoParaForm(CORPO), ...parcial }
}

describe("follow-up: validação no cliente", () => {
  it("formulário correto não tem erros", () => {
    expect(validarForm(form())).toEqual({})
  })

  it.each([
    ["max_tentativas", { max_tentativas: "0" }],
    ["max_tentativas", { max_tentativas: "6" }],
    ["max_tentativas", { max_tentativas: "" }],
    ["intervalo_horas", { intervalo_horas: "0" }],
    ["max_dias_parado", { max_dias_parado: "-1" }],
    ["hora_inicio", { hora_inicio: "19:00" }],
    ["hora_inicio", { hora_inicio: "" }],
  ] as const)("recusa %s inválido", (campo, parcial) => {
    expect(validarForm(form(parcial))[campo]).toBeTruthy()
  })

  it("exige ao menos uma etapa com horas quando ligado", () => {
    const vazio = form({ horas: { novo_contato: "", interesse_identificado: "", interesse_qualificado: "" } })
    expect(validarForm(vazio).horas_por_etapa).toBeTruthy()
    expect(validarForm({ ...vazio, ligado: "nao" }).horas_por_etapa).toBeUndefined()
  })

  it.each(["-1", "31", "1.5", "", "abc"])("recusa antecedência do recontato %j", (valor) => {
    expect(validarForm(form({ recontato_antecedencia_dias: valor })).recontato_antecedencia_dias).toBeTruthy()
  })

  it.each(["0", "2", "30"])("aceita antecedência do recontato %j", (valor) => {
    expect(validarForm(form({ recontato_antecedencia_dias: valor })).recontato_antecedencia_dias).toBeUndefined()
  })

  it.each(["1", "61", "70", "2.5", "", "abc"])("recusa prazo de retorno da IA %j", (valor) => {
    expect(validarForm(form({ retorno_ia_minutos: valor })).retorno_ia_minutos).toBeTruthy()
  })

  it.each(["2", "5", "60"])("aceita prazo de retorno da IA %j", (valor) => {
    expect(validarForm(form({ retorno_ia_minutos: valor })).retorno_ia_minutos).toBeUndefined()
  })

  it("com 'a IA nunca volta sozinha' marcada, o prazo digitado não é validado", () => {
    expect(
      validarForm(form({ ia_nunca_volta: true, retorno_ia_minutos: "999" })).retorno_ia_minutos,
    ).toBeUndefined()
  })

  it.each(["4", "121", "2.5", "", "abc"])("recusa prazo da opção B %j", (valor) => {
    expect(validarForm(form({ retorno_calado_minutos: valor })).retorno_calado_minutos).toBeTruthy()
  })

  it.each(["5", "15", "120"])("aceita prazo da opção B %j", (valor) => {
    expect(validarForm(form({ retorno_calado_minutos: valor })).retorno_calado_minutos).toBeUndefined()
  })

  it("não valida o prazo da opção B com a opção desligada ou com 'a IA nunca volta'", () => {
    expect(
      validarForm(form({ retorno_cliente_calado: false, retorno_calado_minutos: "999" })).retorno_calado_minutos,
    ).toBeUndefined()
    expect(
      validarForm(form({ ia_nunca_volta: true, retorno_calado_minutos: "999" })).retorno_calado_minutos,
    ).toBeUndefined()
  })

  it("recusa texto de etapa acima de 500 caracteres", () => {
    const longo = form({ textos: { ...form().textos, preocupacao: "x".repeat(501) } })
    expect(validarForm(longo)["textos_etapas.preocupacao"]).toBeTruthy()
    const ok = form({ textos: { ...form().textos, preocupacao: "x".repeat(500) } })
    expect(validarForm(ok)["textos_etapas.preocupacao"]).toBeUndefined()
  })

  it("recusa horas fracionadas ou menores que 1", () => {
    expect(validarForm(form({ horas: { ...form().horas, interesse_qualificado: "0" } })).horas_por_etapa).toBeTruthy()
    expect(validarForm(form({ horas: { ...form().horas, interesse_qualificado: "1.5" } })).horas_por_etapa).toBeTruthy()
  })
})
