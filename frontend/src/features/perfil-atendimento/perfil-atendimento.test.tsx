import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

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

  it("versão recusada pela equipe: mostra o motivo e o botão Refazer, que abre o questionário preenchido", async () => {
    const user = userEvent.setup()
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          recusada: versao({
            numero: 2,
            situacao: "recusado",
            motivo_recusa: "frases de exemplo pouco naturais",
          }),
        }),
      },
    })
    expect(await screen.findByText("Recusado pela equipe")).toBeInTheDocument()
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

  it("perfil em uso: mostra desde quando vale e quem enviou", async () => {
    montar({ [`GET ${BASE}`]: { corpo: estado({ ativo: true, vigente: versao() }) } })
    expect(await screen.findByText("Em uso desde 03/12/2026 · enviado por dono@loja.com")).toBeInTheDocument()
    expect(screen.getByText("Em uso", { selector: "span" })).toBeInTheDocument()
  })

  it("versão antiga, sem quem enviou: mostra só desde quando vale", async () => {
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({ ativo: true, vigente: versao({ enviado_por_email: null, aprovado_em: null }) }),
      },
    })
    expect(await screen.findByText("Em uso desde 03/12/2026")).toBeInTheDocument()
  })

  it("perfil desativado pela loja não aparece como em uso", async () => {
    montar({ [`GET ${BASE}`]: { corpo: estado({ ativo: false, vigente: versao() }) } })
    await screen.findByText(/atende no padrão da Power/)
    expect(screen.queryByText(/Em uso/)).not.toBeInTheDocument()
    expect(screen.getByText("Desativado", { selector: "span" })).toBeInTheDocument()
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

  it("recusada pela equipe e perfil anterior em uso: mostra os dois e refazer parte do vigente", async () => {
    const user = userEvent.setup()
    montar({
      [`GET ${BASE}`]: {
        corpo: estado({
          ativo: true,
          vigente: versao({ respostas: { ...versao().respostas, tom: "formal" } }),
          recusada: versao({
            numero: 2,
            situacao: "recusado",
            motivo_recusa: "algo quebrou",
            respostas: { ...versao().respostas, tom: "neutro" },
          }),
        }),
      },
    })
    expect(await screen.findByText("Recusado pela equipe")).toBeInTheDocument()
    expect(screen.getByText("Em uso", { selector: "span" })).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Refazer" }))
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

  it("o aceite vem do texto da API; sem marcar não envia, e marcando a versão vale na hora", async () => {
    const user = userEvent.setup()
    const api = montar({
      [`GET ${BASE}`]: { corpo: estado({ texto_aceite: "Texto do aceite vindo da API." }) },
      [`POST ${BASE}/versoes`]: {
        status: 201,
        corpo: estado({ ativo: true, vigente: versao() }),
      },
    })
    await user.click(await screen.findByRole("button", { name: "Montar o perfil" }))
    await user.click(screen.getByRole("radio", { name: "Formal" }))
    await user.click(screen.getByRole("radio", { name: "Nenhum" }))
    await user.click(screen.getByRole("radio", { name: "Direto ao ponto" }))
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled()
    await user.click(screen.getByRole("checkbox", { name: "Texto do aceite vindo da API." }))
    await user.click(screen.getByRole("button", { name: "Enviar" }))

    expect(await screen.findByText(/Em uso desde/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument()
    const post = api.chamadas.find((c) => c.method === "POST" && c.url.endsWith("/versoes"))
    expect(post).toBeDefined()
  })

  it("nenhuma tela do perfil fala de teste, análise ou limite diário", async () => {
    const user = userEvent.setup()
    for (const corpo of [
      estado(),
      estado({ ativo: true, vigente: versao() }),
      estado({ ativo: false, vigente: versao() }),
      estado({ recusada: versao({ numero: 2, situacao: "recusado", motivo_recusa: "frase ofensiva" }) }),
    ]) {
      const { container, unmount } = render(
        <PerfilAtendimento cliente={apiFalsa({ [`GET ${BASE}`]: { corpo } }).cliente} lojaId={LOJA} />,
      )
      await screen.findAllByRole("button")
      expect(container.textContent).not.toMatch(/teste|testand|análise|limite/i)
      unmount()
    }
    montar({ [`GET ${BASE}`]: { corpo: estado() } })
    await user.click(await screen.findByRole("button", { name: "Montar o perfil" }))
    expect(document.body.textContent).not.toMatch(/teste|testand|análise|limite/i)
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

    it("situação com perfil ligado, desligado e recusado: apoio curto", async () => {
      for (const corpo of [
        estado({ ativo: true, vigente: versao() }),
        estado({ ativo: false, vigente: versao() }),
        estado({ recusada: versao({ numero: 2, situacao: "recusado", motivo_recusa: "x" }) }),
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
