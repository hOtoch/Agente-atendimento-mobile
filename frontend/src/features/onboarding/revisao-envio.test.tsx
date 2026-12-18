import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { frases } from "@/test/frases"

import { ESTADO, LOJA, apiFalsa, estadoFalso, type Estado } from "./api-falsa"
import { RevisaoEnvio } from "./revisao-envio"

const recarregarIdentidade = vi.fn(async () => {})
vi.mock("@/lib/sessao/sessao", () => ({ useSessao: () => ({ recarregarIdentidade }) }))

function montar(estado: Estado, rotas = {}) {
  const api = apiFalsa(rotas)
  const aoAtualizar = vi.fn()
  const aoIrParaAba = vi.fn()
  render(
    <RevisaoEnvio
      estado={estado}
      cliente={api.cliente}
      lojaId={LOJA}
      aoAtualizar={aoAtualizar}
      aoIrParaAba={aoIrParaAba}
    />,
  )
  return { ...api, aoAtualizar, aoIrParaAba }
}

const TUDO_OK = {
  negocio: { completa: true },
  loja: { completa: true },
  vendedores: { completa: true },
  preco: { completa: true },
  pagamento: { completa: true },
  taxas: { completa: true },
  troca: { completa: true },
  estoque: { completa: true },
  whatsapp: { completa: true },
} as const

beforeEach(() => recarregarIdentidade.mockClear())

describe("RevisaoEnvio", () => {
  it("resume completas e pendentes, sem grupo 'Para a reunião'", () => {
    montar(
      estadoFalso({
        abas: { ...TUDO_OK, whatsapp: { completa: false }, vendedores: { completa: false } },
      }),
    )
    const completas = screen.getByRole("region", { name: /completas/i })
    expect(within(completas).getAllByRole("listitem")).toHaveLength(7)
    expect(within(completas).getByText("Sobre o seu negócio")).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: /para a reunião/i })).not.toBeInTheDocument()
    const pendentes = screen.getByRole("region", { name: /pendentes/i })
    expect(within(pendentes).getAllByRole("listitem")).toHaveLength(2)
  })

  it("as etapas vazias aparecem como pendentes (nada fica 'para a reunião')", () => {
    montar(estadoFalso())
    const pendentes = screen.getByRole("region", { name: /pendentes/i })
    expect(within(pendentes).getAllByRole("listitem")).toHaveLength(9)
    expect(screen.queryByRole("region", { name: /para a reunião/i })).not.toBeInTheDocument()
    expect(screen.queryByText(/o que ficou para a reunião/i)).not.toBeInTheDocument()
  })

  it("a etapa de estoque aparece como 'Estoque e fotos' na Revisão", () => {
    montar(estadoFalso({ abas: { ...TUDO_OK, estoque: { completa: false } } }))
    const pendentes = screen.getByRole("region", { name: /pendentes/i })
    expect(within(pendentes).getByRole("button", { name: /Estoque e fotos/ })).toBeInTheDocument()
    expect(screen.queryByText("Estoque e SKU")).not.toBeInTheDocument()
  })

  it("clicar numa pendente leva para a aba", async () => {
    const { aoIrParaAba } = montar(estadoFalso({ abas: { ...TUDO_OK, whatsapp: { completa: false } } }))
    const pendentes = screen.getByRole("region", { name: /pendentes/i })
    await userEvent.click(within(pendentes).getByRole("button", { name: /whatsapp/i }))
    expect(aoIrParaAba).toHaveBeenCalledWith("whatsapp")
  })

  it("desabilitado_lista_pendencias: Enviar fica desabilitado e lista o que falta", () => {
    montar(
      estadoFalso({
        abas: { ...TUDO_OK, whatsapp: { completa: false } },
        pendencias_envio: ["WhatsApp: conecte o número da loja"],
      }),
    )
    expect(screen.getByRole("button", { name: "Enviar onboarding" })).toBeDisabled()
    const lista = screen.getByRole("list", { name: /o que falta/i })
    expect(within(lista).getByText("WhatsApp: conecte o número da loja")).toBeInTheDocument()
  })

  it("oferece o atalho para testar a IA no Simulador", () => {
    montar(estadoFalso())
    expect(screen.getByRole("link", { name: /simulador/i })).toHaveAttribute("href", "/simulador")
  })

  it("enviado: habilitado quando pode_enviar; depois do envio mostra 'Recebemos suas respostas'", async () => {
    const enviado = estadoFalso({
      abas: { ...TUDO_OK, revisao: { completa: true } },
      situacao: "aguardando_liberacao",
      enviado_em: "2026-12-02T12:00:00Z",
    })
    const { aoAtualizar, chamadas } = montar(estadoFalso({ abas: TUDO_OK }), {
      [`POST ${ESTADO}/enviar`]: { corpo: enviado },
    })
    const botao = screen.getByRole("button", { name: "Enviar onboarding" })
    expect(botao).toBeEnabled()
    expect(screen.queryByRole("list", { name: /o que falta/i })).not.toBeInTheDocument()

    await userEvent.click(botao)
    await waitFor(() => expect(aoAtualizar).toHaveBeenCalledWith(enviado))
    expect(recarregarIdentidade).toHaveBeenCalledTimes(1)
    expect(chamadas.some((c) => c.method === "POST" && c.url.endsWith("/onboarding/enviar"))).toBe(true)
  })

  it("já enviado: mostra 'Recebemos suas respostas' e a IA começa depois da reunião", async () => {
    montar(estadoFalso({ abas: TUDO_OK, situacao: "aguardando_liberacao", enviado_em: "2026-12-02T12:00:00Z" }))
    expect(screen.getByRole("heading", { name: "Recebemos suas respostas" })).toBeInTheDocument()
    expect(screen.getByText(/a equaitor entra em contato para marcar a reunião/i)).toBeInTheDocument()
    // A explicação da liberação fica atrás do "?" do cartão.
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Recebemos suas respostas" }))
    expect(screen.getByText(/a ia começa a atender depois da reunião/i)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Enviar onboarding" })).not.toBeInTheDocument()
  })

  it("loja liberada: avisa que o atendimento já está liberado", () => {
    montar(estadoFalso({ abas: TUDO_OK, situacao: "liberado", enviado_em: "2026-12-02T12:00:00Z" }))
    expect(screen.getByRole("heading", { name: /atendimento da ia está liberado/i })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Enviar onboarding" })).not.toBeInTheDocument()
  })

  it("a API recusou o envio: mostra os motivos e não troca de tela", async () => {
    const { aoAtualizar } = montar(estadoFalso({ abas: TUDO_OK }), {
      [`POST ${ESTADO}/enviar`]: {
        status: 409,
        corpo: { erros: [{ caminho: "onboarding", mensagem: "WhatsApp: conecte o número da loja" }] },
      },
    })
    await userEvent.click(screen.getByRole("button", { name: "Enviar onboarding" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("WhatsApp: conecte o número")
    expect(aoAtualizar).not.toHaveBeenCalled()
    expect(recarregarIdentidade).not.toHaveBeenCalled()
    expect(screen.getByRole("button", { name: "Enviar onboarding" })).toBeEnabled()
  })

  describe("textos curtos (spec 021)", () => {
    function apoioLongo(container: HTMLElement): string[] {
      const achados: string[] = []
      for (const el of container.querySelectorAll("p, [data-slot=card-description], span.text-muted-foreground")) {
        if (el.closest("[role=alert], [data-slot=ajuda-texto], .text-danger, [data-servidor]")) continue
        const texto = (el.textContent ?? "").trim()
        if (texto === "") continue
        if (texto.length > 60 || frases(texto) > 1 || texto.includes(";") || /\blead\b/i.test(texto))
          achados.push(texto)
      }
      return achados
    }

    it.each(["aguardando_onboarding", "aguardando_liberacao", "liberado", "suspenso"] as const)(
      "situação %s: todo apoio à vista cabe em 60 caracteres e uma frase",
      (situacao) => {
        const api = apiFalsa({})
        const { container } = render(
          <RevisaoEnvio
            estado={estadoFalso({ situacao, abas: { ...TUDO_OK, whatsapp: { completa: false } } })}
            cliente={api.cliente}
            lojaId={LOJA}
            aoAtualizar={vi.fn()}
            aoIrParaAba={vi.fn()}
          />,
        )
        expect(apoioLongo(container)).toEqual([])
      },
    )

    it("o que saiu da vista está no ? de 'Teste a IA antes de enviar'", async () => {
      montar(estadoFalso({ abas: TUDO_OK }))
      await userEvent.click(screen.getByRole("button", { name: "Ajuda: Teste a IA antes de enviar" }))
      expect(screen.getByText(/regras que você preencheu/i)).toBeInTheDocument()
    })

    it("liberado e pausado: o que foi recebido e como retomar está no ?", async () => {
      montar(estadoFalso({ abas: TUDO_OK, situacao: "suspenso", enviado_em: "2026-12-02T12:00:00Z" }))
      await userEvent.click(screen.getByRole("button", { name: /^Ajuda: O atendimento da IA está pausado/ }))
      expect(screen.getByText(/as respostas foram recebidas/i)).toBeInTheDocument()
    })
  })
})
