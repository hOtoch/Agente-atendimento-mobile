/**
 * Varredor de textos de apoio do painel (só para testes).
 *
 * Regra (PRD 021): texto de apoio à vista com no máximo 60 caracteres, uma frase, sem ";" e sem "lead".
 * Lê o código (árvore do TypeScript), não o DOM: o que vem do servidor não é literal e fica de fora de propósito.
 * Explicação longa vai para o "?" (`AjudaCampo`, prop `ajuda`), que o varredor não conta.
 */
import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative, sep } from "node:path"

import ts from "typescript"

export const LIMITE_CARACTERES = 60

export type Motivo = "longo" | "frases" | "ponto-e-virgula" | "lead"
export type Violacao = { arquivo: string; linha: number; texto: string; motivo: Motivo[] }

/** O vitest roda na raiz do frontend. */
const RAIZ_SRC = join(process.cwd(), "src")

/** Atributos JSX (e propriedades de objetos literais) cujo valor é texto de apoio à vista. */
const ATRIBUTOS_DE_APOIO = new Set(["dica", "descricao", "description", "frase"])
/** Atributos de texto onde "lead" também é proibido (rótulos e nomes acessíveis). */
const ATRIBUTOS_COM_LEAD = new Set(["aria-label", "title", "rotulo", "label", "titulo", ...ATRIBUTOS_DE_APOIO])
/** Elementos cujo filho literal é texto de apoio. */
const TAGS_DE_APOIO = new Set(["CardDescription", "DialogDescription", "SheetDescription", "p"])
/** Elementos que são o "?": o que está dentro não conta. */
const TAGS_DE_AJUDA = new Set(["AjudaCampo", "AjudaTexto"])

const MARCA_EXCECAO = "texto-longo-ok:"
const RE_LEAD = /\bleads?\b/i
const RE_ERRO = /\btext-(?:danger|destructive)\b/

type Elemento = ts.JsxElement | ts.JsxSelfClosingElement

function abertura(el: Elemento): ts.JsxOpeningLikeElement {
  return ts.isJsxElement(el) ? el.openingElement : el
}

function nomeDaTag(el: Elemento): string {
  return abertura(el).tagName.getText()
}

/** Valor literal: string, template sem `${}` ou com cada `${}` contado como 1 caractere. `null` se não for literal. */
function literal(expr: ts.Node | undefined): string | null {
  if (!expr) return null
  if (ts.isStringLiteral(expr) || ts.isNoSubstitutionTemplateLiteral(expr)) return expr.text
  if (ts.isJsxExpression(expr)) return literal(expr.expression)
  if (ts.isParenthesizedExpression(expr)) return literal(expr.expression)
  if (ts.isTemplateExpression(expr)) {
    return expr.head.text + expr.templateSpans.map((s) => "X" + s.literal.text).join("")
  }
  return null
}

function ehErro(el: Elemento): boolean {
  return abertura(el).attributes.properties.some((p) => {
    if (!ts.isJsxAttribute(p)) return false
    const nome = p.name.getText()
    if (nome === "role") return literal(p.initializer) === "alert"
    if (nome === "className") return RE_ERRO.test(p.initializer?.getText() ?? "")
    return false
  })
}

/** O texto está dentro do "?" (AjudaCampo, prop `ajuda`) ou num elemento de erro? */
function foraDaRegra(no: ts.Node): boolean {
  for (let n: ts.Node | undefined = no; n; n = n.parent) {
    if (ts.isJsxAttribute(n) && n.name.getText() === "ajuda") return true
    if (ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n)) {
      if (TAGS_DE_AJUDA.has(nomeDaTag(n)) || ehErro(n)) return true
    }
  }
  return false
}

function dentroDeTagDeApoio(no: ts.Node): boolean {
  for (let n: ts.Node | undefined = no.parent; n; n = n.parent) {
    if (ts.isJsxElement(n) && TAGS_DE_APOIO.has(nomeDaTag(n))) return true
  }
  return false
}

function contaFrases(texto: string): number {
  // Abreviações ("vs.", "ex.") não fecham frase.
  const semAbreviacao = texto.replace(/\b(?:vs|ex|etc|obs|sr|sra|dr|dra)\./gi, (m) => m.slice(0, -1))
  return semAbreviacao.split(/[.!?…]+(?=\s|$)/).filter((s) => /\p{L}{2}/u.test(s)).length
}

function limpar(texto: string): string {
  return texto.replace(/\s+/g, " ").trim()
}

/** Texto à vista de um elemento: textos literais dos filhos (e dos elementos dentro dele, menos o "?"). */
function textoDoElemento(el: ts.JsxElement): string {
  const partes: string[] = []
  const visita = (filho: ts.JsxChild) => {
    if (ts.isJsxText(filho)) partes.push(filho.text)
    else if (ts.isJsxExpression(filho)) partes.push(literal(filho) ?? "X")
    else if (ts.isJsxElement(filho)) {
      if (!TAGS_DE_AJUDA.has(nomeDaTag(filho)) && !ehErro(filho)) filho.children.forEach(visita)
    } else if (ts.isJsxFragment(filho)) filho.children.forEach(visita)
  }
  el.children.forEach(visita)
  return limpar(partes.join(""))
}

function nomeDaPropriedade(p: ts.PropertyAssignment): string {
  return ts.isIdentifier(p.name) || ts.isStringLiteral(p.name) ? p.name.text : ""
}

/** Opções de `toast.*(...)`: a descrição é resposta a uma ação, não explicação. */
function dentroDeToast(no: ts.Node): boolean {
  for (let n: ts.Node | undefined = no.parent; n; n = n.parent) {
    if (ts.isCallExpression(n)) {
      const f = n.expression
      return ts.isPropertyAccessExpression(f) && ts.isIdentifier(f.expression) && f.expression.text === "toast"
    }
  }
  return false
}

export function violacoesDeFonte(arquivo: string, fonte: string): Violacao[] {
  const caminho = arquivo.split(sep).join("/")
  if (caminho.startsWith("app/design/")) return []

  const sf = ts.createSourceFile(arquivo, fonte, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const linhasDoArquivo = fonte.split("\n")
  const saida: Violacao[] = []

  const linhaDe = (pos: number) => sf.getLineAndCharacterOfPosition(pos).line + 1

  const comExcecao = (linha: number) => (linhasDoArquivo[linha - 2] ?? "").includes(MARCA_EXCECAO)

  /** `texto-longo-ok:` antes de um objeto ou lista literal vale para o que está dentro (ex.: dicas do StatTile). */
  const objetoComExcecao = (no: ts.Node): boolean => {
    for (let n: ts.Node | undefined = no.parent; n; n = n.parent) {
      if (ts.isObjectLiteralExpression(n) || ts.isArrayLiteralExpression(n)) {
        const declaracao = ts.isVariableDeclaration(n.parent) ? n.parent.parent.parent : n
        if (comExcecao(linhaDe(declaracao.getStart(sf)))) return true
      }
    }
    return false
  }

  function registrar(no: ts.Node, textoBruto: string, apoio: boolean, lead: boolean, pos = no.getStart(sf)) {
    const texto = limpar(textoBruto)
    if (!texto) return
    const linha = linhaDe(pos)
    const motivo: Motivo[] = []
    if (apoio && !comExcecao(linha)) {
      if (texto.length > LIMITE_CARACTERES) motivo.push("longo")
      if (contaFrases(texto) > 1) motivo.push("frases")
      if (texto.includes(";")) motivo.push("ponto-e-virgula")
    }
    if (lead && RE_LEAD.test(texto)) motivo.push("lead")
    if (motivo.length) saida.push({ arquivo: caminho, linha, texto, motivo })
  }

  function visita(n: ts.Node) {
    if (ts.isJsxAttribute(n)) {
      const nome = n.name.getText()
      if (ATRIBUTOS_COM_LEAD.has(nome)) {
        const texto = literal(n.initializer)
        if (texto !== null) {
          const elemento = n.parent.parent
          const eStatTileDica = nome === "dica" && abertura(elemento as Elemento).tagName.getText() === "StatTile"
          const apoio = ATRIBUTOS_DE_APOIO.has(nome) && !eStatTileDica && !foraDaRegra(n)
          registrar(n, texto, apoio, true)
        }
      }
    } else if (ts.isPropertyAssignment(n) && ATRIBUTOS_COM_LEAD.has(nomeDaPropriedade(n))) {
      // Texto definido em objeto (grades, passos, perguntas) e repassado por variável à tela.
      const texto = literal(n.initializer)
      if (texto !== null) {
        const apoio = ATRIBUTOS_DE_APOIO.has(nomeDaPropriedade(n)) && !dentroDeToast(n) && !objetoComExcecao(n)
        registrar(n.initializer, texto, apoio, true)
      }
    } else if (ts.isJsxElement(n) && TAGS_DE_APOIO.has(nomeDaTag(n))) {
      registrar(n, textoDoElemento(n), !foraDaRegra(n), true)
    } else if (ts.isJsxText(n)) {
      if (!dentroDeTagDeApoio(n)) {
        const espaco = n.text.length - n.text.trimStart().length
        registrar(n, n.text, false, true, n.pos + espaco)
      }
    } else if (ts.isJsxExpression(n) && n.parent && (ts.isJsxElement(n.parent) || ts.isJsxFragment(n.parent))) {
      const texto = literal(n)
      if (texto !== null && !dentroDeTagDeApoio(n)) registrar(n, texto, false, true)
    } else if (ts.isCallExpression(n)) {
      const f = n.expression
      if (ts.isIdentifier(f) && f.text === "numero") {
        const texto = literal(n.arguments[2])
        if (texto !== null) registrar(n.arguments[2], texto, !foraDaRegra(n), true)
      } else if (ts.isPropertyAccessExpression(f) && ts.isIdentifier(f.expression) && f.expression.text === "toast") {
        for (const a of n.arguments) {
          const texto = literal(a)
          if (texto !== null) registrar(a, texto, false, true)
        }
      }
    }
    ts.forEachChild(n, visita)
  }

  visita(sf)
  return saida
}

function arquivosDoPainel(pasta: string): string[] {
  const achados: string[] = []
  for (const nome of readdirSync(pasta)) {
    const caminho = join(pasta, nome)
    if (statSync(caminho).isDirectory()) achados.push(...arquivosDoPainel(caminho))
    else if (/\.tsx?$/.test(nome) && !/\.test\.|\.d\.ts$/.test(nome)) achados.push(caminho)
  }
  return achados.sort()
}

/** Varre os .tsx e .ts (sem testes nem .d.ts) da pasta, relativa a `src/` (ou a `raiz`, para testes do próprio varredor). */
export function violacoesDeTexto(pasta: string, raiz: string = RAIZ_SRC): Violacao[] {
  return arquivosDoPainel(join(raiz, pasta)).flatMap((arq) =>
    violacoesDeFonte(relative(raiz, arq), readFileSync(arq, "utf8")),
  )
}
