import { act, renderHook } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { aplicarTema, CHAVE_TEMA, SCRIPT_TEMA, temaInicial, useTema } from "./tema"

function sistemaEscuro(escuro: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((consulta: string) => ({
      matches: escuro && consulta.includes("dark"),
      media: consulta,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  )
}

function bloquearStorage() {
  const erro = () => {
    throw new DOMException("bloqueado", "SecurityError")
  }
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(erro)
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(erro)
}

beforeEach(() => {
  localStorage.clear()
  sistemaEscuro(false)
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  document.documentElement.classList.remove("dark")
  document.documentElement.removeAttribute("data-tema")
})

describe("temaInicial", () => {
  it("sem escolha salva, abre escuro", () => {
    expect(temaInicial(null)).toBe("escuro")
  })

  it("a escolha salva vale", () => {
    expect(temaInicial("escuro")).toBe("escuro")
    expect(temaInicial("claro")).toBe("claro")
  })

  it("valor salvo inválido é ignorado e abre escuro", () => {
    expect(temaInicial("roxo")).toBe("escuro")
    expect(temaInicial("")).toBe("escuro")
  })
})

describe("aplicarTema", () => {
  it("escuro põe a classe dark no <html>; claro tira", () => {
    aplicarTema("escuro")
    expect(document.documentElement).toHaveClass("dark")
    aplicarTema("claro")
    expect(document.documentElement).not.toHaveClass("dark")
  })
})

describe("useTema", () => {
  it("sem nada salvo abre escuro, mesmo com o aparelho claro", () => {
    sistemaEscuro(false)
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("escuro")
    expect(document.documentElement).toHaveClass("dark")
  })

  it("alternar troca na hora, aplica a classe e grava a escolha", () => {
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("escuro")

    act(() => result.current.alternar())

    expect(result.current.tema).toBe("claro")
    expect(document.documentElement).not.toHaveClass("dark")
    expect(localStorage.getItem(CHAVE_TEMA)).toBe("claro")

    act(() => result.current.alternar())
    expect(result.current.tema).toBe("escuro")
    expect(localStorage.getItem(CHAVE_TEMA)).toBe("escuro")
  })

  it("quem escolheu claro continua no claro, mesmo com o aparelho escuro", () => {
    sistemaEscuro(true)
    localStorage.setItem(CHAVE_TEMA, "claro")
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")
    expect(document.documentElement).not.toHaveClass("dark")
  })

  it("com o storage bloqueado abre escuro e alterna sem erro", () => {
    bloquearStorage()
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("escuro")

    act(() => result.current.alternar())
    expect(result.current.tema).toBe("claro")
    expect(document.documentElement).not.toHaveClass("dark")
  })

  it("dois consumidores ficam em sincronia", () => {
    const a = renderHook(() => useTema())
    const b = renderHook(() => useTema())
    act(() => a.result.current.alternar())
    expect(b.result.current.tema).toBe("claro")
  })
})

describe("SCRIPT_TEMA", () => {
  function rodar() {
    new Function(SCRIPT_TEMA)()
  }

  it("aplica o tema escuro salvo antes da pintura", () => {
    localStorage.setItem(CHAVE_TEMA, "escuro")
    rodar()
    expect(document.documentElement).toHaveClass("dark")
    expect(document.documentElement.dataset.tema).toBe("escuro")
  })

  it("sem escolha salva abre escuro, mesmo com o aparelho claro", () => {
    sistemaEscuro(false)
    rodar()
    expect(document.documentElement).toHaveClass("dark")
    expect(document.documentElement.style.colorScheme).toBe("dark")
  })

  it("com a escolha clara salva fica claro, mesmo com o aparelho escuro", () => {
    sistemaEscuro(true)
    localStorage.setItem(CHAVE_TEMA, "claro")
    rodar()
    expect(document.documentElement).not.toHaveClass("dark")
    expect(document.documentElement.dataset.tema).toBe("claro")
  })

  it("valor salvo inválido abre escuro", () => {
    localStorage.setItem(CHAVE_TEMA, "roxo")
    rodar()
    expect(document.documentElement).toHaveClass("dark")
  })

  it("com o storage bloqueado não lança e abre escuro", () => {
    bloquearStorage()
    expect(rodar).not.toThrow()
    expect(document.documentElement).toHaveClass("dark")
  })

  it("não depende de matchMedia", () => {
    expect(SCRIPT_TEMA).not.toContain("matchMedia")
  })
})

describe("tema-base (importado pelo layout raiz, Server Component)", () => {
  it("não importa React nem usa hooks, para o build do servidor aceitar", async () => {
    const { readFileSync } = await import("node:fs")
    const { join } = await import("node:path")
    const fonte = readFileSync(join(__dirname, "tema-base.ts"), "utf8")
    expect(fonte).not.toMatch(/from\s+"react"/)
    expect(fonte).not.toMatch(/\buse[A-Z]\w*\(/)
    const layout = readFileSync(join(__dirname, "..", "app", "layout.tsx"), "utf8")
    expect(layout).toMatch(/from "@\/lib\/tema-base"/)
  })
})
