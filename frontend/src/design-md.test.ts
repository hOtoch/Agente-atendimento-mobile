import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

// `__dirname` = frontend/src; o DESIGN.md e a spec ficam na raiz do repositório.
const RAIZ = join(__dirname, "..", "..")
const DESIGN = readFileSync(join(RAIZ, "DESIGN.md"), "utf8")
const VALIDACAO = readFileSync(
  join(RAIZ, "docs", "specs", "040-identidade-revisada", "validacao-paleta.md"),
  "utf8",
)

describe("DESIGN.md descreve a identidade Equatorial Axis revisada (spec 040)", () => {
  it.each([
    "Axis Cyan",
    "Purple",
    "Preto",
    "Claro",
    "Axiforma",
    "#0C0C0C",
    "#EBEEF2",
    "#00DAFF",
    "escopo escuro",
    "Inteligência de negócio através de IA.",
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

  it("não cita a frase antiga, Sora, Inter nem a paleta anterior como vigentes (só no histórico)", () => {
    const vigente = DESIGN.split("## Histórico")[0]
    expect(DESIGN).toContain("## Histórico")
    expect(vigente).not.toContain("Inteligência no seu eixo")
    expect(vigente).not.toMatch(/\bSora\b/)
    expect(vigente).not.toMatch(/\bInter\b/)
    for (const antigo of ["Deep Space", "Graphite", "#F6FAFC", "#080D17", "#00D4FF"]) {
      expect(vigente).not.toContain(antigo)
    }
    expect(vigente).not.toMatch(/\bIce\b/)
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
