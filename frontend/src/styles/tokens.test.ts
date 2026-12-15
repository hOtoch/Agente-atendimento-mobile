import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const css = readFileSync(join(__dirname, "tokens.css"), "utf8")

function block(selector: string): string {
  const start = css.indexOf(`${selector} {`)
  if (start < 0) return ""
  const end = css.indexOf("\n}", start)
  return css.slice(start, end)
}

function vars(body: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const m of body.matchAll(/(--[\w-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim()
  return out
}

const root = vars(block(":root"))
const dark = vars(block(".dark"))

const SEMANTIC = [
  "--background",
  "--foreground",
  "--primary",
  "--primary-foreground",
  "--muted",
  "--muted-foreground",
  "--border",
  "--success",
  "--warning",
  "--danger",
  "--stage-novo-contato",
  "--stage-interesse-identificado",
  "--stage-interesse-qualificado",
  "--stage-com-vendedor",
  "--stage-venda-fechada",
  "--radius",
  "--space-unit",
  "--font-size-base",
]

describe("tokens de design", () => {
  it.each(SEMANTIC)("define %s no tema claro", (name) => {
    expect(root[name], name).toBeTruthy()
  })

  it("tema escuro (classe .dark) troca as variáveis de cor", () => {
    for (const name of [
      "--background",
      "--foreground",
      "--muted",
      "--border",
      "--success",
      "--warning",
      "--danger",
    ]) {
      expect(dark[name], name).toBeTruthy()
      expect(dark[name], `${name} igual nos dois temas`).not.toBe(root[name])
    }
  })

  it("aplica a classe dark ao documento sem quebrar a lista de classes", () => {
    document.documentElement.classList.add("dark")
    expect(document.documentElement.matches(".dark")).toBe(true)
    document.documentElement.classList.remove("dark")
    expect(document.documentElement.matches(".dark")).toBe(false)
  })

  it("a ação principal segue a marca nos dois temas", () => {
    expect(root["--primary"]).toBe("var(--brand)")
    expect(dark["--primary"]).toBe("var(--brand)")
    expect(root["--primary-foreground"]).toBe("var(--brand-foreground)")
    expect(dark["--primary-foreground"]).toBe("var(--brand-foreground)")
    // A barra lateral vive no escuro nos dois temas: a ação dela é sempre a marca do escuro (ciano).
    expect(root["--sidebar-primary"]).toBe(dark["--brand"])
    expect(dark["--sidebar-primary"]).toBe(dark["--brand"])
  })
})

const MARCA = ["--brand", "--brand-foreground", "--ia", "--ia-foreground", "--ia-muted"]

describe("tokens da marca EquAItor", () => {
  it.each(MARCA)("define %s nos dois temas", (name) => {
    expect(root[name], `${name} claro`).toBeTruthy()
    expect(dark[name], `${name} escuro`).toBeTruthy()
  })

  it.each(["--brand", "--brand-foreground", "--ia", "--ia-foreground", "--ia-muted"])(
    "%s tem valor diferente em cada tema",
    (name) => {
      expect(dark[name], name).not.toBe(root[name])
    },
  )

  it("a largura da barra recolhida é 3.5rem", () => {
    expect(root["--sidebar-width-recolhida"]).toBe("3.5rem")
  })

  it("o foco (ring) segue o matiz da marca, não o azul antigo", () => {
    expect(root["--ring"]).not.toContain("255")
    expect(dark["--ring"]).not.toContain("255")
  })
})

// ---------------------------------------------------------------------------------------------
// Identidade Equatorial Axis (spec 018): paleta oficial, contraste e separação das cores.
// Mesmo método da spec 002 (`validate_palette` da skill dataviz): oklch -> sRGB -> contraste WCAG
// e ΔE em OKLab (×100), em visão normal e sob protanopia/deuteranopia (Machado 2009, severidade 1).
// ---------------------------------------------------------------------------------------------

type Rgb = [number, number, number] // sRGB linear

const MACHADO: Record<"protan" | "deutan", number[][]> = {
  protan: [
    [0.152286, 1.052583, -0.204868],
    [0.114503, 0.786281, 0.099216],
    [-0.003882, -0.048116, 1.051998],
  ],
  deutan: [
    [0.367322, 0.860646, -0.227968],
    [0.280085, 0.672501, 0.047413],
    [-0.01182, 0.04294, 0.968881],
  ],
}

const recorta = (x: number) => Math.min(1, Math.max(0, x))

function oklchParaLinear(valor: string): Rgb {
  const m = valor.match(/^oklch\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\)$/)
  if (!m) throw new Error(`valor oklch opaco esperado, veio: ${valor}`)
  const L = Number(m[1])
  const C = Number(m[2])
  const h = (Number(m[3]) * Math.PI) / 180
  const a = C * Math.cos(h)
  const b = C * Math.sin(h)
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
  const mm = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  return [
    recorta(4.0767416621 * l - 3.3077115913 * mm + 0.2309699292 * s),
    recorta(-1.2684380046 * l + 2.6097574011 * mm - 0.3413193965 * s),
    recorta(-0.0041960863 * l - 0.7034186147 * mm + 1.707614701 * s),
  ]
}

function resolve(nome: string, tema: Record<string, string>): string {
  let valor = tema[nome] ?? root[nome]
  if (valor === undefined) throw new Error(`token ausente: ${nome}`)
  for (let i = 0; i < 5; i++) {
    const ref = valor.match(/^var\((--[\w-]+)\)$/)
    if (!ref) return valor
    valor = tema[ref[1]] ?? root[ref[1]]
  }
  return valor
}

function cor(nome: string, tema: Record<string, string>): Rgb {
  return oklchParaLinear(resolve(nome, tema))
}

const luminancia = (c: Rgb) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

function contraste(a: Rgb, b: Rgb): number {
  const x = luminancia(a)
  const y = luminancia(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

function oklab(c: Rgb): [number, number, number] {
  const l = Math.cbrt(0.4122214708 * c[0] + 0.5363325363 * c[1] + 0.0514459929 * c[2])
  const m = Math.cbrt(0.2119034982 * c[0] + 0.6806995451 * c[1] + 0.1073969566 * c[2])
  const s = Math.cbrt(0.0883024619 * c[0] + 0.2817188376 * c[1] + 0.6299787005 * c[2])
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

function deltaE(a: Rgb, b: Rgb): number {
  const p = oklab(a)
  const q = oklab(b)
  return 100 * Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2])
}

function simula(c: Rgb, tipo: "protan" | "deutan"): Rgb {
  const M = MACHADO[tipo]
  return [0, 1, 2].map((i) => recorta(M[i][0] * c[0] + M[i][1] * c[1] + M[i][2] * c[2])) as Rgb
}

const deltaECvd = (a: Rgb, b: Rgb) =>
  Math.min(deltaE(simula(a, "protan"), simula(b, "protan")), deltaE(simula(a, "deutan"), simula(b, "deutan")))

const TEMAS: [string, Record<string, string>][] = [
  ["claro", root],
  ["escuro", dark],
]

const ETAPAS = [
  "--stage-novo-contato",
  "--stage-interesse-identificado",
  "--stage-interesse-qualificado",
  "--stage-com-vendedor",
  "--stage-venda-fechada",
]
const GRAFICOS = ["--chart-1", "--chart-2", "--chart-3", "--chart-4"]
const MARCA_VIVA = ["--eixo-de", "--eixo-ate", "--ia"]

function hexParaLinear(hex: string): Rgb {
  const canal = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return [canal(1), canal(3), canal(5)];
}

const croma = (c: Rgb) => Math.hypot(oklab(c)[1], oklab(c)[2]);

describe("identidade revisada (spec 040): paleta do designer", () => {
  it("o escuro tem o fundo Preto #0C0C0C (ΔE < 1)", () => {
    expect(
      deltaE(cor("--background", dark), hexParaLinear("#0C0C0C")),
    ).toBeLessThan(1);
  });

  it("o claro tem o fundo Claro #EBEEF2 (ΔE < 1)", () => {
    expect(
      deltaE(cor("--background", root), hexParaLinear("#EBEEF2")),
    ).toBeLessThan(1);
  });

  it("o texto de cada tema é o fundo do outro (Preto e Claro)", () => {
    expect(
      deltaE(cor("--foreground", root), hexParaLinear("#0C0C0C")),
    ).toBeLessThan(1);
    expect(
      deltaE(cor("--foreground", dark), hexParaLinear("#EBEEF2")),
    ).toBeLessThan(1);
  });

  it("o Axis Cyan é #00DAFF (--eixo-ate e o --brand do escuro, ΔE < 1)", () => {
    const ciano = hexParaLinear("#00DAFF");
    expect(deltaE(cor("--eixo-ate", root), ciano)).toBeLessThan(1);
    expect(deltaE(cor("--eixo-ate", dark), ciano)).toBeLessThan(1);
    expect(deltaE(cor("--brand", dark), ciano)).toBeLessThan(1);
  });

  it("o Purple #7C3AED segue como --eixo-de e --brand do claro", () => {
    const roxo = hexParaLinear("#7C3AED");
    expect(deltaE(cor("--eixo-de", root), roxo)).toBeLessThan(1);
    expect(deltaE(cor("--brand", root), roxo)).toBeLessThan(1);
  });

  it("as superfícies do escuro são neutras (croma OKLab < 0,01)", () => {
    for (const nome of [
      "--background",
      "--card",
      "--popover",
      "--muted",
      "--secondary",
      "--accent",
      "--border",
      "--input",
    ]) {
      expect(croma(cor(nome, dark)), `${nome} escuro`).toBeLessThan(0.01);
    }
  });

  it("o fundo da barra lateral é o Preto #0C0C0C e as superfícies dela são neutras", () => {
    expect(
      deltaE(cor("--sidebar", root), hexParaLinear("#0C0C0C")),
    ).toBeLessThan(1);
    for (const nome of ["--sidebar", "--sidebar-accent", "--sidebar-border"]) {
      expect(croma(cor(nome, root)), nome).toBeLessThan(0.01);
    }
  });

  it("o claro não tem matiz azul forte nas superfícies (croma OKLab < 0,015)", () => {
    for (const nome of [
      "--background",
      "--muted",
      "--secondary",
      "--accent",
      "--border",
    ]) {
      expect(croma(cor(nome, root)), `${nome} claro`).toBeLessThan(0.015);
    }
  });
});

describe("identidade Equatorial Axis: tokens novos", () => {
  it("cria --eixo-de e --eixo-ate iguais nos dois temas e os liga em globals.css", () => {
    for (const nome of ["--eixo-de", "--eixo-ate"]) {
      expect(root[nome], nome).toBeTruthy()
      expect(dark[nome] ?? root[nome], nome).toBe(root[nome])
    }
    const globals = readFileSync(join(__dirname, "..", "app", "globals.css"), "utf8")
    expect(globals).toContain("--color-eixo-de: var(--eixo-de)")
    expect(globals).toContain("--color-eixo-ate: var(--eixo-ate)")
  })

  it("--ia está na faixa do roxo (matiz 270 a 320), não do âmbar", () => {
    for (const [nome, tema] of TEMAS) {
      const m = resolve("--ia", tema).match(/oklch\(\s*[\d.]+\s+[\d.]+\s+([\d.]+)/)
      const matiz = Number(m?.[1])
      expect(matiz, `ia ${nome}`).toBeGreaterThanOrEqual(270)
      expect(matiz, `ia ${nome}`).toBeLessThanOrEqual(320)
    }
  })

  it("a barra lateral vive no escuro: valores de :root iguais aos de .dark", () => {
    for (const nome of [
      "--sidebar",
      "--sidebar-foreground",
      "--sidebar-primary",
      "--sidebar-primary-foreground",
      "--sidebar-accent",
      "--sidebar-accent-foreground",
      "--sidebar-border",
      "--sidebar-ring",
    ]) {
      expect(resolve(nome, root), nome).toBe(resolve(nome, dark))
    }
  })

  it("o escopo .dark redeclara os tokens que em :root são var(...) (escopo escuro local dentro do tema claro)", () => {
    for (const [nome, valor] of Object.entries(root)) {
      if (/^var\(--[\w-]+\)$/.test(valor) && !nome.startsWith("--sidebar")) {
        expect(dark[nome], `${nome} precisa ser redeclarado em .dark`).toBeTruthy()
      }
    }
  })

  it("o escuro tem o fundo preto (luminosidade OKLab abaixo de 0,2)", () => {
    expect(oklab(cor("--background", dark))[0]).toBeLessThan(0.2)
  })
})

describe.each(TEMAS)("contraste WCAG no tema %s", (_nome, tema) => {
  const pares: [string, string, number][] = [
    ["--brand", "--brand-foreground", 4.5],
    ["--foreground", "--background", 4.5],
    ["--foreground", "--card", 4.5],
    ["--muted-foreground", "--card", 4.5],
    ["--muted-foreground", "--muted", 4.5],
    ["--ia", "--card", 4.5],
    ["--ia", "--ia-muted", 4.5],
    ["--ia-foreground", "--ia-muted", 4.5],
    ["--primary-foreground", "--primary", 4.5],
    ["--card-foreground", "--card", 4.5],
    ["--ring", "--background", 3],
    ...[...ETAPAS, ...GRAFICOS, "--chart-5"].map((c): [string, string, number] => [c, "--card", 3]),
  ]
  it.each(pares)("%s × %s ≥ %s:1", (a, b, minimo) => {
    expect(contraste(cor(a, tema), cor(b, tema))).toBeGreaterThanOrEqual(minimo)
  })
})

describe.each(TEMAS)("separação das cores no tema %s", (_nome, tema) => {
  const separados = (a: string, b: string, normal: number, cvd: number) => {
    const x = cor(a, tema)
    const y = cor(b, tema)
    expect(deltaE(x, y), `${a} × ${b} (visão normal)`).toBeGreaterThanOrEqual(normal)
    expect(deltaECvd(x, y), `${a} × ${b} (protanopia/deuteranopia)`).toBeGreaterThanOrEqual(cvd)
  }

  it("eixo-de, eixo-ate e ia × cada etapa e chart-1..4: ΔE ≥ 15 (normal) e ≥ 8 (daltônico)", () => {
    for (const marca of MARCA_VIVA) for (const outra of [...ETAPAS, ...GRAFICOS]) separados(marca, outra, 15, 8)
  })

  it("etapas vizinhas e séries vizinhas se distinguem", () => {
    for (let i = 0; i < ETAPAS.length - 1; i++) separados(ETAPAS[i], ETAPAS[i + 1], 15, 8)
    for (let i = 0; i < GRAFICOS.length - 1; i++) separados(GRAFICOS[i], GRAFICOS[i + 1], 15, 8)
  })

  it("warning segue separado da IA e das etapas (ΔE ≥ 15)", () => {
    for (const outra of ["--ia", ...ETAPAS]) separados("--warning", outra, 15, 0)
  })
})
