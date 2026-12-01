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
  it("sem escolha salva, segue o sistema", () => {
    expect(temaInicial(null, false)).toBe("claro")
    expect(temaInicial(null, true)).toBe("escuro")
  })

  it("a escolha salva vale mais que o sistema", () => {
    expect(temaInicial("escuro", false)).toBe("escuro")
    expect(temaInicial("claro", true)).toBe("claro")
  })

  it("valor salvo inválido é ignorado e segue o sistema", () => {
    expect(temaInicial("roxo", true)).toBe("escuro")
    expect(temaInicial("", false)).toBe("claro")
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
  it("sem nada salvo e com o aparelho escuro, abre escuro", () => {
    sistemaEscuro(true)
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("escuro")
    expect(document.documentElement).toHaveClass("dark")
  })

  it("alternar troca na hora, aplica a classe e grava a escolha", () => {
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")

    act(() => result.current.alternar())

    expect(result.current.tema).toBe("escuro")
    expect(document.documentElement).toHaveClass("dark")
    expect(localStorage.getItem(CHAVE_TEMA)).toBe("escuro")

    act(() => result.current.alternar())
    expect(result.current.tema).toBe("claro")
    expect(localStorage.getItem(CHAVE_TEMA)).toBe("claro")
  })

  it("usa a escolha salva no lugar do sistema", () => {
    sistemaEscuro(true)
    localStorage.setItem(CHAVE_TEMA, "claro")
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")
    expect(document.documentElement).not.toHaveClass("dark")
  })

  it("com o storage bloqueado segue o sistema e alterna sem erro", () => {
    sistemaEscuro(true)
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
    expect(b.result.current.tema).toBe("escuro")
  })
})

describe("SCRIPT_TEMA", () => {
  function rodar() {
    new Function(SCRIPT_TEMA)()
  }

  it("aplica o tema salvo antes da pintura", () => {
    localStorage.setItem(CHAVE_TEMA, "escuro")
    rodar()
    expect(document.documentElement).toHaveClass("dark")
  })

  it("sem escolha salva segue o sistema", () => {
    sistemaEscuro(true)
    rodar()
    expect(document.documentElement).toHaveClass("dark")
  })

  it("a escolha clara vence o sistema escuro", () => {
    sistemaEscuro(true)
    localStorage.setItem(CHAVE_TEMA, "claro")
    rodar()
    expect(document.documentElement).not.toHaveClass("dark")
  })

  it("com o storage bloqueado não lança e segue o sistema", () => {
    sistemaEscuro(true)
    bloquearStorage()
    expect(rodar).not.toThrow()
    expect(document.documentElement).toHaveClass("dark")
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
