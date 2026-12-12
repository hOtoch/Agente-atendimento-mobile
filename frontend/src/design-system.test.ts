import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative } from "node:path"
import { describe, expect, it } from "vitest"

const SRC = join(__dirname)

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return walk(full)
    return /\.(ts|tsx)$/.test(name) && !/\.test\.(ts|tsx)$/.test(name) ? [full] : []
  })
}

const PALETTE =
  "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose"
const UTILS =
  "bg|text|border|ring|fill|stroke|from|via|to|outline|divide|accent|caret|decoration|shadow|placeholder"

const RULES: { name: string; re: RegExp }[] = [
  { name: "classe arbitrária de cor (bg-[#...])", re: new RegExp(String.raw`\b(${UTILS})-\[#`) },
  { name: "função de cor crua (rgb/rgba/hsl/hsla)", re: /\b(rgba?|hsla?)\(/ },
  { name: "literal hexadecimal", re: /#[0-9a-fA-F]{3,8}\b/ },
  {
    name: "cor de paleta crua do Tailwind (bg-blue-500)",
    re: new RegExp(String.raw`\b(${UTILS})-(${PALETTE})-\d{2,3}\b`),
  },
  { name: "preto/branco cru (bg-white, text-black)", re: new RegExp(String.raw`\b(${UTILS})-(white|black)\b`) },
]

describe("design system: sem valores de cor hardcoded", () => {
  const files = walk(SRC)

  it("encontra arquivos para varrer", () => {
    expect(files.length).toBeGreaterThan(0)
  })

  it.each(RULES)("nenhum arquivo viola: $name", ({ re }) => {
    const violations: string[] = []
    for (const file of files) {
      readFileSync(file, "utf8")
        .split("\n")
        .forEach((line, i) => {
          if (re.test(line)) violations.push(`${relative(SRC, file)}:${i + 1}: ${line.trim()}`)
        })
    }
    expect(violations).toEqual([])
  })

  it("o detector pega exemplos ruins (sanidade)", () => {
    const bad = ['className="bg-[#fff]"', "text-blue-500", "color: rgb(0,0,0)", "bg-white"]
    for (const sample of bad) {
      expect(RULES.some((r) => r.re.test(sample)), sample).toBe(true)
    }
  })
})

// Fonte, entrelinha e espaçamento com valor à mão (text-[2rem], py-[5.5rem], -top-[2.4rem]).
// Largura e posição de layout (max-w-[70rem], basis-[25rem], w-[160%], grid-cols-[...]) ficam de fora.
const MEDIDA_A_MAO =
  /(?<![\w-])-?(text|leading|p[xytblrse]?|m[xytblrse]?|gap(-[xy])?|space-[xy]|top|bottom|left|right|inset(-[xy])?)-\[[\d.]+(rem|px|em)?\]/

describe("design system: telas sem fonte nem espaçamento à mão", () => {
  // Caso da revisão do PR #464 (2026-12-12): a landing saiu com text-[0.9375rem], text-[2rem],
  // lg:text-[3.25rem], py-[5.5rem], pb-[13.75rem] e -top-[2.4rem], fora da escala do design system
  // (CLAUDE.md §1.4). O design system (components/ui) define a escala; as telas só a usam.
  const telas = ["features", "app", "components/layout"].flatMap((pasta) => walk(join(SRC, pasta)))

  it("encontra telas para varrer", () => {
    expect(telas.length).toBeGreaterThan(0)
  })

  it("nenhuma tela usa tamanho de fonte, entrelinha ou espaçamento arbitrário", () => {
    const violations: string[] = []
    for (const file of telas) {
      readFileSync(file, "utf8")
        .split("\n")
        .forEach((line, i) => {
          if (MEDIDA_A_MAO.test(line)) violations.push(`${relative(SRC, file)}:${i + 1}: ${line.trim()}`)
        })
    }
    expect(violations).toEqual([])
  })

  it("o detector pega os casos da landing e deixa o layout passar (sanidade)", () => {
    const ruins = ["text-[0.9375rem]", "lg:text-[3.25rem]", "py-[5.5rem]", "pb-[13.75rem]", "-top-[2.4rem]", "leading-[1.1]"]
    for (const amostra of ruins) expect(MEDIDA_A_MAO.test(amostra), amostra).toBe(true)
    const bons = ["max-w-[70rem]", "basis-[25rem]", "w-[160%]", "translate-y-[62%]", "grid-cols-[1fr_20rem]", "text-3xl", "py-22"]
    for (const amostra of bons) expect(MEDIDA_A_MAO.test(amostra), amostra).toBe(false)
  })
})
