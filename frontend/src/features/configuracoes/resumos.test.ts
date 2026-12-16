import { describe, expect, it } from "vitest"

import { estadoDoErp } from "./erp"
import {
  resumoAcessos,
  resumoComandos,
  resumoErp,
  resumoFollowup,
  resumoHorario,
  resumoIndicacao,
  resumoRegras,
  resumoRetorno,
} from "./resumos"

describe("resumos do bloco de cada ajuste", () => {
  it("horário: 24h no padrão e Horário próprio quando a loja definiu", () => {
    expect(resumoHorario("24h")).toEqual({ estado: "24h", tom: "neutro" })
    expect(resumoHorario("proprio")).toEqual({ estado: "Horário próprio", tom: "neutro" })
  })

  it("follow-up: Ligado ou Desligado", () => {
    expect(resumoFollowup(true)).toEqual({ estado: "Ligado", tom: "ok" })
    expect(resumoFollowup(false)).toEqual({ estado: "Desligado", tom: "neutro" })
  })

  it("retorno: Volta em N min, ou Não volta sozinha quando a IA nunca volta", () => {
    expect(resumoRetorno(5, false)).toEqual({ estado: "Volta em 5 min", tom: "neutro" })
    expect(resumoRetorno(30, false).estado).toBe("Volta em 30 min")
    expect(resumoRetorno(5, true)).toEqual({ estado: "Não volta sozinha", tom: "atencao" })
  })

  it("indicação: sem texto (ou só espaços) é Desligado; com texto, Ligado", () => {
    expect(resumoIndicacao(null)).toEqual({ estado: "Desligado", tom: "neutro" })
    expect(resumoIndicacao("")).toEqual({ estado: "Desligado", tom: "neutro" })
    expect(resumoIndicacao("   ")).toEqual({ estado: "Desligado", tom: "neutro" })
    expect(resumoIndicacao("Indique e ganhe.")).toEqual({ estado: "Ligado", tom: "ok" })
  })

  it("regras: Nenhuma, 1 regra, 3 regras", () => {
    expect(resumoRegras(0)).toEqual({ estado: "Nenhuma", tom: "neutro" })
    expect(resumoRegras(1)).toEqual({ estado: "1 regra", tom: "neutro" })
    expect(resumoRegras(3)).toEqual({ estado: "3 regras", tom: "neutro" })
  })

  it("comandos de teste: Ligados pedem atenção (só para testes); Desligados, neutro", () => {
    expect(resumoComandos(true)).toEqual({ estado: "Ligados", tom: "atencao" })
    expect(resumoComandos(false)).toEqual({ estado: "Desligados", tom: "neutro" })
  })

  it("ERP: usa o rótulo do selo de hoje e traduz o tom", () => {
    expect(resumoErp(estadoDoErp({ configurada: false }, null))).toEqual({ estado: "Não conectado", tom: "neutro" })
    expect(resumoErp(estadoDoErp({ configurada: true }, { status: "ok" }))).toEqual({ estado: "Em dia", tom: "ok" })
    expect(resumoErp(estadoDoErp({ configurada: true }, { status: "parcial" }))).toEqual({
      estado: "Com avisos",
      tom: "atencao",
    })
    expect(resumoErp(estadoDoErp({ configurada: true }, { status: "erro" }))).toEqual({ estado: "Falhou", tom: "erro" })
    expect(resumoErp(estadoDoErp({ configurada: true }, { status: "chave_recusada" }))).toEqual({
      estado: "Chave recusada",
      tom: "erro",
    })
    expect(resumoErp(estadoDoErp({ configurada: true }, null))).toEqual({ estado: "Sem sincronizar", tom: "neutro" })
  })
})

describe("resumoAcessos", () => {
  it("diz quantos vendedores têm acesso e fica ok quando são todos", () => {
    expect(resumoAcessos(3, 4)).toEqual({ estado: "3 de 4 vendedores com acesso", tom: "atencao" })
    expect(resumoAcessos(4, 4)).toEqual({ estado: "4 de 4 vendedores com acesso", tom: "ok" })
    expect(resumoAcessos(1, 1)).toEqual({ estado: "1 de 1 vendedor com acesso", tom: "ok" })
  })

  it("sem vendedores ativos não há o que cobrar", () => {
    expect(resumoAcessos(0, 0)).toEqual({ estado: "Sem vendedores", tom: "neutro" })
  })
})
