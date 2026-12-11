import { act, render, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { VerificacaoHumana, type VerificacaoHumanaRef } from "./verificacao-humana"

type Params = { callback: (t: string) => void; "expired-callback": () => void; "error-callback": () => void }

function instalarFalso() {
  let params: Params | null = null
  const reset = vi.fn()
  const remove = vi.fn()
  const renderizar = vi.fn((_el: HTMLElement, p: Params) => {
    params = p
    return "w1"
  })
  ;(window as unknown as { turnstile: unknown }).turnstile = { render: renderizar, reset, remove }
  return { reset, remove, renderizar, params: () => params as Params }
}

afterEach(() => {
  delete (window as unknown as { turnstile?: unknown }).turnstile
  document.getElementById("script-turnstile")?.remove()
})

describe("VerificacaoHumana", () => {
  it("sem siteKey não renderiza nada nem carrega o script", () => {
    const { container } = render(<VerificacaoHumana onToken={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
    expect(document.getElementById("script-turnstile")).toBeNull()
  })

  it("repassa o token, e null quando expira ou dá erro", () => {
    const f = instalarFalso()
    const onToken = vi.fn()
    render(<VerificacaoHumana siteKey="k" onToken={onToken} tema="dark" />)
    act(() => f.params().callback("tok"))
    act(() => f.params()["expired-callback"]())
    act(() => f.params()["error-callback"]())
    expect(onToken.mock.calls).toEqual([["tok"], [null], [null]])
  })

  it("reiniciar() limpa o token e reseta o widget", () => {
    const f = instalarFalso()
    const onToken = vi.fn()
    const ref = { current: null as VerificacaoHumanaRef | null }
    render(<VerificacaoHumana siteKey="k" onToken={onToken} ref={ref} />)
    act(() => ref.current?.reiniciar())
    expect(onToken).toHaveBeenCalledWith(null)
    expect(f.reset).toHaveBeenCalledWith("w1")
  })

  it("remove o widget ao desmontar", () => {
    const f = instalarFalso()
    const { unmount } = render(<VerificacaoHumana siteKey="k" onToken={vi.fn()} />)
    unmount()
    expect(f.remove).toHaveBeenCalledWith("w1")
  })

  it("sem window.turnstile injeta o script uma vez e renderiza quando ele carrega", async () => {
    const onToken = vi.fn()
    const a = render(<VerificacaoHumana siteKey="k" onToken={onToken} />)
    const b = render(<VerificacaoHumana siteKey="k" onToken={onToken} />)
    const scripts = document.querySelectorAll("script#script-turnstile")
    expect(scripts).toHaveLength(1)
    expect(scripts[0]).toHaveAttribute(
      "src",
      "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit",
    )
    const f = instalarFalso()
    act(() => (scripts[0] as HTMLScriptElement).onload?.(new Event("load")))
    await waitFor(() => expect(f.renderizar).toHaveBeenCalledTimes(2))
    a.unmount()
    b.unmount()
  })
})
