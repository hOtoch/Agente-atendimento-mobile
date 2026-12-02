import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it, vi } from "vitest"

import { GrupoOpcoes, type OpcaoGrupo } from "./grupo-opcoes"

const OPCOES: OpcaoGrupo[] = [
  { valor: "a", rotulo: "Pix" },
  { valor: "b", rotulo: "Cartão" },
  { valor: "c", rotulo: "Boleto" },
]

function Unica({ onChange = vi.fn(), ...resto }: Partial<React.ComponentProps<typeof GrupoOpcoes>> & { onChange?: (v: string) => void }) {
  const [v, setV] = useState<string | null>(null)
  return (
    <GrupoOpcoes
      modo="unica"
      rotulo="Forma"
      opcoes={OPCOES}
      valor={v}
      onChange={(n) => {
        setV(n)
        onChange(n)
      }}
      {...(resto as object)}
    />
  )
}

function Varias({ onChange = vi.fn() }: { onChange?: (v: string[]) => void }) {
  const [v, setV] = useState<string[]>([])
  return (
    <GrupoOpcoes
      modo="varias"
      rotulo="Formas"
      opcoes={OPCOES}
      valor={v}
      onChange={(n) => {
        setV(n)
        onChange(n)
      }}
    />
  )
}

describe("GrupoOpcoes", () => {
  it("escolha única: clicar marca só a opção e chama onChange com o valor", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Unica onChange={onChange} />)
    expect(screen.getByRole("radiogroup", { name: "Forma" })).toBeInTheDocument()
    await user.click(screen.getByRole("radio", { name: "Cartão" }))
    expect(onChange).toHaveBeenCalledWith("b")
    expect(screen.getByRole("radio", { name: "Cartão" })).toHaveAttribute("aria-checked", "true")
    expect(screen.getByRole("radio", { name: "Pix" })).toHaveAttribute("aria-checked", "false")
    await user.click(screen.getByRole("radio", { name: "Boleto" }))
    expect(screen.getByRole("radio", { name: "Cartão" })).toHaveAttribute("aria-checked", "false")
    expect(screen.getByRole("radio", { name: "Boleto" })).toHaveAttribute("aria-checked", "true")
  })

  it("escolha única: setas movem o foco e a marcação; Tab entra uma vez só", async () => {
    const user = userEvent.setup()
    render(<Unica />)
    await user.tab()
    expect(screen.getByRole("radio", { name: "Pix" })).toHaveFocus()
    await user.keyboard("{ArrowDown}")
    expect(screen.getByRole("radio", { name: "Cartão" })).toHaveFocus()
    expect(screen.getByRole("radio", { name: "Cartão" })).toHaveAttribute("aria-checked", "true")
    await user.keyboard("{ArrowRight}")
    expect(screen.getByRole("radio", { name: "Boleto" })).toHaveFocus()
    await user.keyboard("{ArrowRight}")
    expect(screen.getByRole("radio", { name: "Pix" })).toHaveFocus()
    await user.keyboard("{ArrowUp}")
    expect(screen.getByRole("radio", { name: "Boleto" })).toHaveFocus()
  })

  it("escolha única: espaço marca a opção focada", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Unica onChange={onChange} />)
    await user.tab()
    await user.keyboard(" ")
    expect(onChange).toHaveBeenCalledWith("a")
  })

  it("várias: duas clicadas ficam marcadas e clicar de novo desmarca", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Varias onChange={onChange} />)
    expect(screen.getByRole("group", { name: "Formas" })).toBeInTheDocument()
    await user.click(screen.getByRole("checkbox", { name: "Pix" }))
    await user.click(screen.getByRole("checkbox", { name: "Boleto" }))
    expect(screen.getByRole("checkbox", { name: "Pix" })).toHaveAttribute("aria-checked", "true")
    expect(screen.getByRole("checkbox", { name: "Boleto" })).toHaveAttribute("aria-checked", "true")
    expect(screen.getByRole("checkbox", { name: "Cartão" })).toHaveAttribute("aria-checked", "false")
    expect(onChange).toHaveBeenLastCalledWith(["a", "c"])
    await user.click(screen.getByRole("checkbox", { name: "Pix" }))
    expect(onChange).toHaveBeenLastCalledWith(["c"])
  })

  it("somenteLeitura: clicar não muda nada", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<GrupoOpcoes modo="unica" rotulo="Forma" opcoes={OPCOES} valor="a" onChange={onChange} somenteLeitura />)
    await user.click(screen.getByRole("radio", { name: "Cartão" }))
    expect(onChange).not.toHaveBeenCalled()
    expect(screen.getByRole("radio", { name: "Pix" })).toHaveAttribute("aria-checked", "true")
    expect(screen.getByRole("radio", { name: "Cartão" })).toHaveAttribute("aria-checked", "false")
  })

  it("somenteLeitura: setas movem o foco mas não a marcação", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<GrupoOpcoes modo="unica" rotulo="Forma" opcoes={OPCOES} valor="a" onChange={onChange} somenteLeitura />)
    await user.tab()
    await user.keyboard("{ArrowDown}")
    expect(screen.getByRole("radio", { name: "Cartão" })).toHaveFocus()
    expect(onChange).not.toHaveBeenCalled()
  })

  it("desabilitado: opções desabilitadas e sem onChange", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<GrupoOpcoes modo="varias" rotulo="Formas" opcoes={OPCOES} valor={[]} onChange={onChange} desabilitado />)
    const caixa = screen.getByRole("checkbox", { name: "Pix" })
    expect(caixa).toBeDisabled()
    await user.click(caixa)
    expect(onChange).not.toHaveBeenCalled()
  })

  it("opção individual desabilitada não é marcada", async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <GrupoOpcoes
        modo="unica"
        rotulo="Forma"
        opcoes={[{ valor: "a", rotulo: "Pix", desabilitada: true }, ...OPCOES.slice(1)]}
        valor={null}
        onChange={onChange}
      />,
    )
    await user.click(screen.getByRole("radio", { name: "Pix" }))
    expect(onChange).not.toHaveBeenCalled()
  })

  it("mostra a mensagem de erro ligada ao grupo", () => {
    render(<Unica erro="Escolha uma opção." />)
    const grupo = screen.getByRole("radiogroup", { name: "Forma" })
    expect(grupo).toHaveAttribute("aria-invalid", "true")
    expect(grupo).toHaveAccessibleDescription("Escolha uma opção.")
    expect(screen.getByText("Escolha uma opção.")).toBeInTheDocument()
  })

  it("opção com campo de texto extra: aparece quando marcada e envia o texto", async () => {
    const user = userEvent.setup()
    const onTextoChange = vi.fn()
    const opcoes: OpcaoGrupo[] = [
      { valor: "a", rotulo: "Pix" },
      { valor: "outro", rotulo: "Outro", campoTexto: { rotulo: "Qual?" } },
    ]
    function Exemplo() {
      const [v, setV] = useState<string[]>([])
      const [t, setT] = useState<Record<string, string>>({})
      return (
        <GrupoOpcoes
          modo="varias"
          rotulo="Formas"
          opcoes={opcoes}
          valor={v}
          onChange={setV}
          textos={t}
          onTextoChange={(valor, texto) => {
            setT((x) => ({ ...x, [valor]: texto }))
            onTextoChange(valor, texto)
          }}
        />
      )
    }
    render(<Exemplo />)
    expect(screen.queryByLabelText("Qual?")).not.toBeInTheDocument()
    await user.click(screen.getByRole("checkbox", { name: "Outro" }))
    await user.type(screen.getByLabelText("Qual?"), "ab")
    expect(onTextoChange).toHaveBeenLastCalledWith("outro", "ab")
    expect(screen.getByLabelText("Qual?")).toHaveValue("ab")
  })

  it("campo de texto extra fica só leitura em somenteLeitura", () => {
    render(
      <GrupoOpcoes
        modo="unica"
        rotulo="Forma"
        opcoes={[{ valor: "outro", rotulo: "Outro", campoTexto: { rotulo: "Qual?" } }]}
        valor="outro"
        onChange={() => {}}
        textos={{ outro: "Dinheiro" }}
        somenteLeitura
      />,
    )
    expect(screen.getByLabelText("Qual?")).toHaveAttribute("readonly")
  })
})
