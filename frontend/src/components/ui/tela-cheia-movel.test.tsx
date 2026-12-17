import { act, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it } from "vitest"

import { TelaCheiaMovel } from "./tela-cheia-movel"

function montar() {
  render(
    <TelaCheiaMovel
      aria-label="Conversa"
      cabecalho={<h2>Maria</h2>}
      rodape={<textarea aria-label="Resposta" />}
    >
      <p>mensagem</p>
    </TelaCheiaMovel>,
  )
  return screen.getByRole("region", { name: "Conversa" })
}

afterEach(() => {
  Object.defineProperty(window, "visualViewport", { value: undefined, configurable: true })
})

describe("TelaCheiaMovel", () => {
  it("renderiza cabeçalho, corpo e rodapé, nesta ordem", () => {
    const tela = montar()
    const filhos = Array.from(tela.children)
    expect(filhos).toHaveLength(3)
    expect(filhos[0]).toContainElement(screen.getByRole("heading", { name: "Maria" }))
    expect(filhos[1]).toContainElement(screen.getByText("mensagem"))
    expect(filhos[2]).toContainElement(screen.getByLabelText("Resposta"))
  })

  it("abaixo de lg cobre a tela inteira (100dvh) respeitando as áreas seguras", () => {
    const tela = montar()
    expect(tela).toHaveClass("fixed", "inset-x-0", "flex-col")
    expect(tela.className).toContain("h-[var(--tela-cheia-altura,100dvh)]")
    expect(tela.className).toContain("env(safe-area-inset-top)")
    expect(tela.className).toContain("env(safe-area-inset-bottom)")
    expect(tela.className).toContain("env(safe-area-inset-left)")
    expect(tela.className).toContain("env(safe-area-inset-right)")
  })

  it("a partir de lg volta ao fluxo normal da página", () => {
    const tela = montar()
    expect(tela).toHaveClass("lg:static", "lg:h-auto")
  })

  it("só o corpo rola, e só na vertical; o rodapé fica fora da rolagem", () => {
    const tela = montar()
    const [cabecalho, corpo, rodape] = Array.from(tela.children)
    expect(corpo).toHaveClass("flex-1", "min-h-0", "overflow-y-auto", "overflow-x-hidden")
    expect(cabecalho).toHaveClass("shrink-0")
    expect(rodape).toHaveClass("shrink-0")
    expect(tela).toHaveClass("overflow-hidden")
  })

  it("com o teclado aberto, acompanha a área visível da tela", () => {
    const ouvintes: Record<string, () => void> = {}
    const vv = {
      height: 812,
      offsetTop: 0,
      addEventListener: (nome: string, fn: () => void) => {
        ouvintes[nome] = fn
      },
      removeEventListener: () => {},
    }
    Object.defineProperty(window, "visualViewport", { value: vv, configurable: true })
    const tela = montar()
    expect(tela.style.getPropertyValue("--tela-cheia-altura")).toBe("812px")

    vv.height = 480
    vv.offsetTop = 12
    act(() => ouvintes.resize())
    expect(tela.style.getPropertyValue("--tela-cheia-altura")).toBe("480px")
    expect(tela.style.getPropertyValue("--tela-cheia-topo")).toBe("12px")
  })

  it("sem visualViewport (navegador antigo), não define nada e vale o 100dvh", () => {
    const tela = montar()
    expect(tela.style.getPropertyValue("--tela-cheia-altura")).toBe("")
  })
})
