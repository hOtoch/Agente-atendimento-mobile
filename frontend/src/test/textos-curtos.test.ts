import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

import { afterAll, describe, expect, it } from "vitest"

import { LIMITE_CARACTERES, violacoesDeTexto, violacoesDeFonte } from "./textos-curtos"

const longo = "x".repeat(LIMITE_CARACTERES + 1)

function motivos(fonte: string, arquivo = "tela.tsx") {
  return violacoesDeFonte(arquivo, fonte).map((v) => v.motivo)
}

describe("varredor de textos curtos", () => {
  it("o limite é 60 caracteres", () => {
    expect(LIMITE_CARACTERES).toBe(60)
    expect(longo).toHaveLength(61)
  })

  it("aponta 'longo' em description com 61 caracteres e aceita 60", () => {
    expect(motivos(`export const A = () => <Cabecalho description="${longo}" />`)).toEqual([["longo"]])
    expect(motivos(`export const A = () => <Cabecalho description="${"x".repeat(60)}" />`)).toEqual([])
  })

  it("lê dica, descricao, p e CardDescription", () => {
    expect(motivos(`const A = () => <Campo dica="${longo}" />`)).toEqual([["longo"]])
    expect(motivos(`const A = () => <Campo descricao="${longo}" />`)).toEqual([["longo"]])
    expect(motivos(`const A = () => <p>${longo}</p>`)).toEqual([["longo"]])
    expect(motivos(`const A = () => <CardDescription>${longo}</CardDescription>`)).toEqual([["longo"]])
    expect(motivos(`const A = () => <DialogDescription>${longo}</DialogDescription>`)).toEqual([["longo"]])
  })

  it("aponta 'frases' com mais de uma frase", () => {
    expect(motivos(`const A = () => <p>Primeira frase. Segunda frase.</p>`)).toEqual([["frases"]])
    expect(motivos(`const A = () => <p>Só uma frase.</p>`)).toEqual([])
    expect(motivos(`const A = () => <p>12 vs. anterior</p>`)).toEqual([])
  })

  it("aponta 'ponto-e-virgula'", () => {
    expect(motivos(`const A = () => <p>Isto; aquilo</p>`)).toEqual([["ponto-e-virgula"]])
  })

  it("aponta 'lead' em texto, atributos de texto e toast, não em className nem em nomes", () => {
    expect(motivos(`const A = () => <span>Novo lead</span>`)).toEqual([["lead"]])
    expect(motivos(`const A = () => <Botao aria-label="Abrir leads" />`)).toEqual([["lead"]])
    expect(motivos(`const A = () => { toast.sucesso("Lead salvo") }`)).toEqual([["lead"]])
    expect(motivos(`const A = () => <a href="/lead" className="lead" id="lead" data-x="lead" key="lead" />`)).toEqual([])
    expect(motivos(`const lead = 1; const A = () => <span>{lead}</span>`)).toEqual([])
    expect(motivos(`const A = () => <span>Cliente</span>`)).toEqual([])
  })

  it("junta vários motivos no mesmo texto", () => {
    expect(motivos(`const A = () => <p>${longo}. Outra frase; fim</p>`)).toEqual([["longo", "frases", "ponto-e-virgula"]])
  })

  it("conta ${} como 1 caractere e ignora o que não é literal", () => {
    expect(motivos("const A = ({ n }: { n: number }) => <Campo dica={`${n} dias`} />")).toEqual([])
    expect(motivos(`const A = ({ t }: { t: string }) => <Campo dica={t} />`)).toEqual([])
    expect(motivos(`const A = ({ t }: { t: string }) => <p>{t}</p>`)).toEqual([])
  })

  it("não conta a linha e o arquivo errados", () => {
    const [v] = violacoesDeFonte("a/b.tsx", `\n\nconst A = () => <p>${longo}</p>`)
    expect(v.arquivo).toBe("a/b.tsx")
    expect(v.linha).toBe(3)
    expect(v.texto).toBe(longo)
  })

  describe("exceções", () => {
    it("texto dentro de AjudaCampo e da prop ajuda", () => {
      expect(motivos(`const A = () => <AjudaCampo rotulo="x"><p>${longo}</p></AjudaCampo>`)).toEqual([])
      expect(motivos(`const A = () => <AjudaCampo rotulo="x">${longo}. Outra.</AjudaCampo>`)).toEqual([])
      expect(motivos(`const A = () => <Campo ajuda={<p>${longo}</p>} />`)).toEqual([])
      expect(motivos(`const A = () => <Campo ajuda="${longo}" />`)).toEqual([])
      expect(motivos(`const A = () => <CartaoGrafico ajuda={<>${longo}</>} />`)).toEqual([])
    })

    it("erro: role=alert, text-danger e text-destructive", () => {
      expect(motivos(`const A = () => <p role="alert">${longo}</p>`)).toEqual([])
      expect(motivos(`const A = () => <p className="text-sm text-danger">${longo}</p>`)).toEqual([])
      expect(motivos(`const A = () => <p className="text-destructive">${longo}</p>`)).toEqual([])
      expect(motivos(`const A = () => <div role="alert"><p>${longo}</p></div>`)).toEqual([])
    })

    it("StatTile dica (dica de passar o mouse)", () => {
      expect(motivos(`const A = () => <StatTile rotulo="x" dica="${longo}" />`)).toEqual([])
    })

    it("placeholder", () => {
      expect(motivos(`const A = () => <Input placeholder="${longo}" />`)).toEqual([])
    })

    it("pasta app/design/ (vitrine)", () => {
      expect(motivos(`const A = () => <p>${longo}</p>`, "app/design/vitrine.tsx")).toEqual([])
    })

    it("comentário // texto-longo-ok: na linha anterior", () => {
      const fonte = `const A = () => (\n  <div>\n    {/* texto-longo-ok: pedido do dono */}\n    <p>${longo}</p>\n  </div>\n)`
      expect(motivos(fonte)).toEqual([])
      const comLinha = `const A = () => {\n  // texto-longo-ok: motivo\n  return <p>${longo}</p>\n}`
      expect(motivos(comLinha)).toEqual([])
      const longe = `// texto-longo-ok: motivo\n\nconst A = () => <p>${longo}</p>`
      expect(motivos(longe)).toEqual([["longo"]])
    })
  })

  it("lê descricao, dica e frase em objetos literais e a prop frase (revisão do PR #376)", () => {
    // Caso da revisão (2026-12-09): GRADE_TROCA.descricao (69 caracteres) em grades.ts e a dica "Opcional. Até N caracteres."
    // de PERGUNTAS em aba-negocio.tsx chegavam à tela por variável e passavam sem ser medidos.
    expect(motivos(`export const GRADE = { titulo: "Troca", descricao: "${longo}" }`, "grades.ts")).toEqual([["longo"]])
    expect(motivos("const PERGUNTAS = [{ dica: `Opcional. Até ${MAX} caracteres.` }]")).toEqual([["frases"]])
    expect(motivos(`const A = () => <Atalho frase="${longo}" />`)).toEqual([["longo"]])
    expect(motivos(`const ATALHOS = [{ frase: "Curta e boa." }]`)).toEqual([])
    expect(motivos(`const P = { rotulo: "Novo lead", ajuda: "${longo}. Outra; frase." }`, "passos.ts")).toEqual([["lead"]])
  })

  it("descricao de toast é resposta a uma ação, fora da regra", () => {
    expect(motivos(`const A = () => { toast.erro("Falhou", { descricao: "${longo}" }) }`)).toEqual([])
  })

  it("texto-longo-ok antes do objeto ou da lista vale para o que está dentro", () => {
    const fonte = `// texto-longo-ok: dicas de passar o mouse do StatTile\nexport const I = [\n  { dica: "${longo}" },\n]`
    expect(motivos(fonte, "indicadores.ts")).toEqual([])
    const funcao = `// texto-longo-ok: motivo\nfunction A() {\n  return <p>${longo}</p>\n}`
    expect(motivos(funcao)).toEqual([["longo"]])
  })

  it("3º argumento de numero(campo, rotulo, dica)", () => {
    expect(motivos(`const A = () => numero("a", "Prazo", "${longo}")`)).toEqual([["longo"]])
    expect(motivos(`const A = () => numero("a", "Prazo", "Curto")`)).toEqual([])
  })

  describe("varredura de pastas", () => {
    const base = mkdtempSync(join(tmpdir(), "textos-"))
    afterAll(() => rmSync(base, { recursive: true, force: true }))

    it("varre .tsx e .ts sem testes nem .d.ts e devolve o caminho relativo a src/", () => {
      const pasta = join(base, "src", "features", "x")
      mkdirSync(pasta, { recursive: true })
      writeFileSync(join(pasta, "tela.tsx"), `export const A = () => <p>${longo}</p>`)
      writeFileSync(join(pasta, "tela.test.tsx"), `export const A = () => <p>${longo}</p>`)
      writeFileSync(join(pasta, "util.ts"), `export const t = "${longo}"`)
      writeFileSync(join(pasta, "passos.ts"), `export const P = { descricao: "${longo}" }`)
      writeFileSync(join(pasta, "passos.test.ts"), `export const P = { descricao: "${longo}" }`)
      writeFileSync(join(pasta, "schema.d.ts"), `export const P = { descricao: "${longo}" }`)
      const v = violacoesDeTexto("features/x", join(base, "src"))
      expect(v.map((x) => x.arquivo)).toEqual(["features/x/passos.ts", "features/x/tela.tsx"])
    })
  })

  it("components/ui está limpo", () => {
    expect(violacoesDeTexto("components/ui")).toEqual([])
  })
})
