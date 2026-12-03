import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { BlocoLeitura } from "./bloco-leitura"

describe("BlocoLeitura", () => {
  it("mostra o texto com as quebras de linha, numa região nomeada pelo título", () => {
    render(<BlocoLeitura titulo="Texto que a IA recebe">{"linha 1\nlinha 2"}</BlocoLeitura>)
    const regiao = screen.getByRole("region", { name: "Texto que a IA recebe" })
    expect(regiao).toHaveTextContent("linha 1 linha 2")
    expect(regiao.querySelector("pre")?.textContent).toBe("linha 1\nlinha 2")
  })
})
