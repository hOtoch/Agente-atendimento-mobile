import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

// `__dirname` = frontend/src; o DESIGN.md e a spec ficam na raiz do repositório.
const RAIZ = join(__dirname, "..", "..")
const DESIGN = readFileSync(join(RAIZ, "DESIGN.md"), "utf8")
const VALIDACAO = readFileSync(
  join(RAIZ, "docs", "specs", "018-identidade-equatorial-axis", "validacao-paleta.md"),
  "utf8",
)

describe("DESIGN.md descreve a identidade Equatorial Axis (spec 018)", () => {
  it.each([
    "Deep Space",
    "Axis Cyan",
    "Purple",
    "Graphite",
    "Ice",
    "escopo escuro",
    "Inteligência no seu eixo.",
    "Equatorial Axis",
    "Atendimento",
    "--eixo-de",
    "--eixo-ate",
    "LinhaEixo",
    "Horizonte",
    "ArteEixo",
    "**Landing**",
    "descritor",
    "tema padrão",
  ])("cita %s", (termo) => {
    expect(DESIGN).toContain(termo)
  })

  it.each(["âmbar", "azul-petróleo", "azul petróleo", "ambar"])("não contém %s", (termo) => {
    expect(DESIGN.toLowerCase()).not.toContain(termo)
  })

  it("não proíbe mais gradiente nem tema escuro: a regra é gradiente só em marca e IA", () => {
    expect(DESIGN).not.toMatch(/sem gradiente/i)
    expect(DESIGN).toMatch(/gradiente só (na marca|em marca)/i)
  })

  it("traz a tabela de validação da paleta, linha a linha, igual à de validacao-paleta.md", () => {
    const depoisDosValores = VALIDACAO.slice(VALIDACAO.indexOf("## Tema claro"))
    const linhas = depoisDosValores
      .split("\n")
      .filter((l) => l.startsWith("| `") && !l.includes("`--"))
    // 19 contrastes + 40 separações por tema, nos dois temas
    expect(linhas.length).toBeGreaterThan(100)
    const faltando = linhas.filter((l) => !DESIGN.includes(l))
    expect(faltando).toEqual([])
    expect(DESIGN).toContain("### Tema claro")
    expect(DESIGN).toContain("### Tema escuro")
  })

  it("documenta os valores finais dos tokens de etapa e gráfico", () => {
    for (const token of ["`stage-novo-contato`", "`stage-venda-fechada`", "`chart-5`"]) {
      expect(DESIGN).toContain(token)
    }
  })
})
