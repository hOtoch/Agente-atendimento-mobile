import { describe, expect, it } from "vitest"

import { violacoesDeTexto } from "@/test/textos-curtos"

/** Só os arquivos desta tela: a pasta é dividida com o follow-up, que tem o próprio teste. */
const ARQUIVOS = ["erp-config.tsx", "configuracoes.tsx"]

describe("textos curtos em Ajustes (ERP, comandos e atalhos)", () => {
  it("nenhum texto à vista passa de 60 caracteres, tem duas frases, ';' ou 'lead'", () => {
    const violacoes = violacoesDeTexto("features/configuracoes").filter((v) =>
      ARQUIVOS.some((a) => v.arquivo.endsWith(`/${a}`)),
    )
    expect(violacoes).toEqual([])
  })

  it("o cabeçalho da página de Ajustes respeita a regra", () => {
    const violacoes = violacoesDeTexto("app/configuracoes").filter((v) => v.arquivo.endsWith("/page.tsx"))
    expect(violacoes).toEqual([])
  })
})
