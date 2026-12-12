import { describe, expect, it } from "vitest"

import { COOKIE_SESSAO } from "./cookie"

describe("COOKIE_SESSAO", () => {
  it("é o nome do cookie que o backend grava", () => {
    expect(COOKIE_SESSAO).toBe("sessao")
  })
})
