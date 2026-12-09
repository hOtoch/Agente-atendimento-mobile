import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { act } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { LOJA, apiFalsa } from "@/features/onboarding/api-falsa"
import { frases } from "@/test/frases"

import { PerfilAtendimento } from "./perfil-atendimento"
import { estado, versao } from "./testes"

const BASE = `/lojas/${LOJA}/perfil-atendimento`

/** Texto de apoio à vista (spec 021): até 60 caracteres, uma frase, sem ";" nem "lead". Erros, "?" e texto do servidor ficam de fora. */
function apoioLongo(container: HTMLElement): string[] {
  const achados: string[] = []
  const apoio = container.querySelectorAll("p, [data-slot=card-description], span.text-muted-foreground")
  for (const el of apoio) {
    if (el.closest("[role=alert], [data-slot=ajuda-texto], .text-danger, [data-servidor]")) continue
    const texto = (el.textContent ?? "").trim()
    if (texto === "") continue
    if (texto.length > 60 || frases(texto) > 1 || texto.includes(";") || /\blead\b/i.test(texto))
      achados.push(texto)
  }
  return achados
}

function montar(rotas = {}) {
  const api = apiFalsa(rotas)
  render(<PerfilAtendimento cliente={api.cliente} lojaId={LOJA} />)
  return api
}

describe("PerfilAtendimento", () => {
  it("loja sem perfil: padrão da Power e botão para montar o perfil", async () => {
    const user = userEvent.setup()
    montar({ [`GET ${BASE}`]: { corpo: estado() } })
    expect(await screen.findByText(/atende no padrão da Power/)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Montar o perfil" }))
    expect(
      screen.getByRole("heading", {
        name: "Como sua loja fala com o cliente?",
      }),
    ).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(screen.getByRole("button", { name: "Montar o perfil" })).toBeInTheDocument()
  })

  it("versão recusada: mostra o motivo e o botão Refazer, que abre o questionário preenchido", async () => {
    const user = userEvent.setup()
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          em_andamento: versao({
            numero: 2,
            situacao: "recusado",
            motivo_recusa: "frases de exemplo pouco naturais",
          }),
        }),
      },
    })
    expect(await screen.findByText("Não aprovado")).toBeInTheDocument()
    expect(screen.getByText(/frases de exemplo pouco naturais/)).toBeInTheDocument()
    expect(screen.getByText(/atende no padrão da Power/)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Refazer" }))
    expect(screen.getByRole("radio", { name: "Descontraído" })).toBeChecked()
  })

  it("perfil aprovado: Desativar chama a API e volta a mostrar o padrão da Power", async () => {
    const user = userEvent.setup()
    const aprovada = versao()
    const api = montar({
      [`GET ${BASE}`]: { corpo: estado({ ativo: true, vigente: aprovada }) },
      [`POST ${BASE}/desativar`]: {
        corpo: estado({ ativo: false, vigente: aprovada }),
      },
      [`POST ${BASE}/ativar`]: {
        corpo: estado({ ativo: true, vigente: aprovada }),
      },
    })
    expect(await screen.findByText(/atende com o perfil da sua loja/)).toBeInTheDocument()
    expect(screen.queryByText(/atende no padrão da Power/)).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Desativar" }))
    expect(await screen.findByText(/atende no padrão da Power/)).toBeInTheDocument()
    expect(api.chamadas.some((c) => c.method === "POST" && c.url.endsWith("/desativar"))).toBe(true)

    await user.click(screen.getByRole("button", { name: "Ativar" }))
    expect(await screen.findByText(/atende com o perfil da sua loja/)).toBeInTheDocument()
  })

  it("mostra as respostas e o texto exato que a IA recebe", async () => {
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          ativo: true,
          vigente: versao(),
        }),
      },
    })
    await screen.findByText(/atende com o perfil da sua loja/)
    expect(screen.getByText("Descontraído")).toBeInTheDocument()
    expect(screen.getByText("Entrega no mesmo dia")).toBeInTheDocument()
    expect(screen.getByText("Troca em 7 dias")).toBeInTheDocument()
    const bloco = screen.getByRole("region", { name: "Texto que a IA recebe" })
    expect(bloco.querySelector("pre")?.textContent).toBe(
      "VOZ DA LOJA\n- Tom de partida: descontraído",
    )
  })

  it("em revisão: explica que a IA segue com o perfil anterior ou o padrão", async () => {
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          em_andamento: versao({ numero: 3, situacao: "em_revisao" }),
        }),
      },
    })
    expect(await screen.findByText("Em análise pela equipe")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Ativar|Desativar/ })).not.toBeInTheDocument()
  })

  it("não pede envio de conversas, consentimento nem participante", async () => {
    const user = userEvent.setup()
    montar({ [`GET ${BASE}`]: { corpo: estado() } })
    await user.click(await screen.findByRole("button", { name: "Montar o perfil" }))
    expect(screen.queryByText(/consentimento|participante|conversas/i)).not.toBeInTheDocument()
    expect(screen.queryByLabelText("Escolher conversas (.txt)")).not.toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Sim (recomendado)" })).toBeChecked()
  })

  it("refazer com perfil aprovado abre o formulário preenchido, com os campos novos", async () => {
    const user = userEvent.setup()
    montar({ [`GET ${BASE}`]: { corpo: estado({ ativo: true, vigente: versao() }) } })
    await user.click(await screen.findByRole("button", { name: "Refazer" }))
    expect(screen.getByRole("radio", { name: "Descontraído" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: "Cumprimento 1" })).toHaveValue("Opa, tudo certo?")
    expect(screen.getByRole("textbox", { name: "Despedida 1" })).toHaveValue(
      "Qualquer coisa chama aqui",
    )
    expect(screen.getByRole("textbox", { name: "Frase 1" })).toHaveValue(
      "Esse aqui tá saindo muito",
    )
  })

  it("refazer com uma versão recusada mais nova parte do perfil vigente", async () => {
    const user = userEvent.setup()
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          ativo: true,
          vigente: versao({ respostas: { ...versao().respostas, tom: "formal" } }),
          em_andamento: versao({
            numero: 2,
            situacao: "recusado",
            motivo_recusa: "algo quebrou",
            respostas: { ...versao().respostas, tom: "neutro" },
          }),
        }),
      },
    })
    await user.click(await screen.findByRole("button", { name: "Refazer" }))
    expect(screen.getByRole("radio", { name: "Formal" })).toBeChecked()
  })

  it("mostra os exemplos da equipe e o rapport nas respostas", async () => {
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          ativo: true,
          vigente: versao({ respostas: { ...versao().respostas, rapport: false } }),
        }),
      },
    })
    await screen.findByText(/atende com o perfil da sua loja/)
    expect(screen.getByText("Opa, tudo certo?")).toBeInTheDocument()
    expect(screen.getByText("Qualquer coisa chama aqui")).toBeInTheDocument()
    expect(screen.getByText("Esse aqui tá saindo muito")).toBeInTheDocument()
    const rapport = screen.getByText("Adapta-se ao jeito do cliente").closest("div")
    expect(rapport).toHaveTextContent("Não")
  })

  it("em teste: mostra que está testando e oferece Atualizar, que busca o estado de novo", async () => {
    const user = userEvent.setup()
    let chamadas = 0
    montar({
      [`GET ${BASE}`]: () => {
        chamadas += 1
        const situacao = chamadas === 1 ? "em_teste" : "aprovado"
        return { corpo: estado({ em_andamento: versao({ situacao }) }) }
      },
    })
    expect(await screen.findByText("Testando seu perfil")).toBeInTheDocument()
    // A explicação do selo fica atrás do "?" (PRD 019: uma frase de apoio por cartão).
    expect(screen.queryByText(/leva alguns minutos/i)).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: /^Ajuda: Situação da versão/ }))
    expect(screen.getByText(/leva alguns minutos/i)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Atualizar" }))
    expect(await screen.findByText("Aprovado")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Atualizar" })).not.toBeInTheDocument()
  })

  describe("atualização a cada 15 s durante o teste", () => {
    afterEach(() => vi.useRealTimers())

    async function passar(ms: number) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(ms)
      })
    }

    it("busca de novo a cada 15 s até sair de em_teste e então para", async () => {
      vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] })
      let gets = 0
      montar({
        [`GET ${BASE}`]: () => {
          gets += 1
          const situacao = gets >= 3 ? "aprovado" : "em_teste"
          return { corpo: estado({ em_andamento: versao({ situacao }) }) }
        },
      })
      expect(await screen.findByText("Testando seu perfil")).toBeInTheDocument()
      expect(gets).toBe(1)

      await passar(14_000)
      expect(gets).toBe(1)
      await passar(1_000)
      expect(gets).toBe(2)
      expect(screen.getByText("Testando seu perfil")).toBeInTheDocument()

      await passar(15_000)
      expect(await screen.findByText("Aprovado")).toBeInTheDocument()
      expect(gets).toBe(3)

      await passar(60_000)
      expect(gets).toBe(3)
    })

    it("mostra o motivo quando o teste termina recusado", async () => {
      vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] })
      let gets = 0
      montar({
        [`GET ${BASE}`]: () => {
          gets += 1
          return {
            corpo: estado({
              em_andamento:
                gets === 1
                  ? versao({ situacao: "em_teste" })
                  : versao({
                      situacao: "recusado",
                      motivo_recusa: "a IA deixou de perguntar para quando é a compra",
                    }),
            }),
          }
        },
      })
      await screen.findByText("Testando seu perfil")
      await passar(15_000)
      expect(await screen.findByText("Não aprovado")).toBeInTheDocument()
      expect(screen.getByText(/deixou de perguntar para quando é a compra/)).toBeInTheDocument()
    })

    it("para de buscar quando a página sai da tela", async () => {
      vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] })
      let gets = 0
      const api = apiFalsa({
        [`GET ${BASE}`]: () => {
          gets += 1
          return { corpo: estado({ em_andamento: versao({ situacao: "em_teste" }) }) }
        },
      })
      const { unmount } = render(<PerfilAtendimento cliente={api.cliente} lojaId={LOJA} />)
      await screen.findByText("Testando seu perfil")
      unmount()
      await passar(60_000)
      expect(gets).toBe(1)
    })
  })

  it("depois de enviar mostra a versão em teste", async () => {
    const user = userEvent.setup()
    montar({
      [`GET ${BASE}`]: { corpo: estado() },
      [`POST ${BASE}/versoes`]: {
        status: 201,
        corpo: estado({ em_andamento: versao({ situacao: "em_teste" }) }),
      },
    })
    await user.click(await screen.findByRole("button", { name: "Montar o perfil" }))
    await user.click(screen.getByRole("radio", { name: "Formal" }))
    await user.click(screen.getByRole("radio", { name: "Nenhum" }))
    await user.click(screen.getByRole("radio", { name: "Direto ao ponto" }))
    await user.click(screen.getByRole("button", { name: "Enviar e testar" }))

    expect(await screen.findByText("Testando seu perfil")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Enviar e testar" })).not.toBeInTheDocument()
  })

  it("falha ao carregar: mostra o erro e deixa tentar de novo", async () => {
    const user = userEvent.setup()
    let n = 0
    montar({
      [`GET ${BASE}`]: () => {
        n += 1
        return n === 1 ? { status: 500, corpo: { erros: [] } } : { corpo: estado() }
      },
    })
    expect(await screen.findByRole("alert")).toHaveTextContent(/Não foi possível carregar/)
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }))
    await waitFor(() => expect(screen.getByText(/atende no padrão da Power/)).toBeInTheDocument())
    expect(within(document.body).queryByRole("alert")).not.toBeInTheDocument()
  })

  describe("textos curtos (spec 021)", () => {
    it("estado vazio e formulário: todo apoio à vista cabe em 60 caracteres e uma frase", async () => {
      const user = userEvent.setup()
      const { container } = render(
        <PerfilAtendimento cliente={apiFalsa({ [`GET ${BASE}`]: { corpo: estado() } }).cliente} lojaId={LOJA} />,
      )
      await screen.findByText(/atende no padrão da Power/)
      expect(apoioLongo(container)).toEqual([])
      await user.click(screen.getByRole("button", { name: "Montar o perfil" }))
      await user.click(screen.getByRole("radio", { name: "Não" }))
      expect(apoioLongo(container)).toEqual([])
    })

    it("situação com perfil ligado, desligado e em teste: apoio curto", async () => {
      for (const corpo of [
        estado({ ativo: true, vigente: versao() }),
        estado({ ativo: false, vigente: versao() }),
        estado({ em_andamento: versao({ numero: 2, situacao: "em_teste" }) }),
      ]) {
        const { container, unmount } = render(
          <PerfilAtendimento cliente={apiFalsa({ [`GET ${BASE}`]: { corpo } }).cliente} lojaId={LOJA} />,
        )
        await screen.findAllByRole("heading", { name: /situação|versão/i })
        expect(apoioLongo(container)).toEqual([])
        unmount()
      }
    })

    it("o que saiu da vista está no ? do questionário", async () => {
      const user = userEvent.setup()
      montar({ [`GET ${BASE}`]: { corpo: estado() } })
      await user.click(await screen.findByRole("button", { name: "Montar o perfil" }))
      await user.click(screen.getByRole("button", { name: "Ajuda: Expressões que sua equipe usa" }))
      expect(screen.getByText(/"tamo junto"/)).toBeInTheDocument()
      await user.click(screen.getByRole("button", { name: "Ajuda: Como sua equipe cumprimenta o cliente" }))
      expect(screen.getByText(/do jeito que a equipe fala de verdade/i)).toBeInTheDocument()
      await user.click(screen.getByRole("button", { name: "Ajuda: A IA deve se adaptar ao jeito de cada cliente?" }))
      expect(screen.getByText(/mesmo com um cliente que escreve diferente/i)).toBeInTheDocument()
    })
  })
})
