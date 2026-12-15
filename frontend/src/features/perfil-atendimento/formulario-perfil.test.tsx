import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { LOJA } from "@/features/onboarding/api-falsa"

import { FormularioPerfil } from "./formulario-perfil"
import { TEXTO_ACEITE, apiEnvio, estado, versao } from "./testes"

const ROTA = `POST /lojas/${LOJA}/perfil-atendimento/versoes`

type Rotas = Parameters<typeof apiEnvio>[0]

function montar(
  rotas: Rotas = {},
  props: Partial<React.ComponentProps<typeof FormularioPerfil>> = {},
) {
  const api = apiEnvio(rotas)
  const aoEnviado = vi.fn()
  const aoCancelar = vi.fn()
  render(
    <FormularioPerfil
      cliente={api.cliente}
      lojaId={LOJA}
      textoAceite={TEXTO_ACEITE}
      aoEnviado={aoEnviado}
      aoCancelar={aoCancelar}
      {...props}
    />,
  )
  return { ...api, aoEnviado, aoCancelar }
}

const OK = {
  [ROTA]: {
    status: 201,
    corpo: estado({ ativo: true, vigente: versao() }),
  },
}

async function responderTudo(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("radio", { name: "Formal" }))
  await user.click(screen.getByRole("radio", { name: "Nenhum" }))
  await user.click(screen.getByRole("radio", { name: "Direto ao ponto" }))
}

async function aceitar(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("checkbox", { name: TEXTO_ACEITE }))
}

describe("FormularioPerfil", () => {
  it("mostra as 9 perguntas do questionário, sem envio de conversas nem consentimento", () => {
    montar()
    const titulos = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)
    expect(titulos).toEqual([
      "Como sua loja fala com o cliente?",
      "Emojis nas mensagens?",
      "Até chegar na oferta, como você prefere conversar?",
      "O que diferencia sua loja?",
      "Expressões que sua equipe usa",
      "Como sua equipe cumprimenta o cliente",
      "Como sua equipe se despede",
      "Frases típicas da sua equipe",
      "A IA deve se adaptar ao jeito de cada cliente?",
    ])
    expect(screen.queryByLabelText("Escolher conversas (.txt)")).not.toBeInTheDocument()
    expect(screen.queryByText(/consentimento|participante|conversas/i)).not.toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Descontraído" })).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Conversa mais sobre o uso" })).toBeInTheDocument()
    expect(
      screen.getByRole("checkbox", { name: "Assistência técnica própria" }),
    ).toBeInTheDocument()
  })

  it("envia o questionário em JSON e entrega o resultado", async () => {
    const user = userEvent.setup()
    const { corpos, aoEnviado } = montar(OK)
    await responderTudo(user)
    await user.click(screen.getByRole("checkbox", { name: "Entrega no mesmo dia" }))
    await user.click(screen.getByRole("button", { name: "Adicionar diferencial" }))
    await user.type(screen.getByRole("textbox", { name: "Diferencial 1" }), "  Troca em 7 dias ")
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" }))
    await user.type(screen.getByRole("textbox", { name: "Expressão 1" }), "show")
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" })) // fica em branco: não vai
    await user.click(screen.getByRole("button", { name: "Adicionar cumprimento" }))
    await user.type(screen.getByRole("textbox", { name: "Cumprimento 1" }), " Opa, tudo certo? ")
    await user.click(screen.getByRole("button", { name: "Adicionar despedida" }))
    await user.type(screen.getByRole("textbox", { name: "Despedida 1" }), "Qualquer coisa chama aqui")
    await user.click(screen.getByRole("button", { name: "Adicionar frase" }))
    await user.type(screen.getByRole("textbox", { name: "Frase 1" }), "Esse aqui tá saindo muito")
    await user.click(screen.getByRole("radio", { name: "Não" }))
    await aceitar(user)
    await user.click(screen.getByRole("button", { name: "Enviar" }))

    await waitFor(() => expect(aoEnviado).toHaveBeenCalledTimes(1))
    expect(aoEnviado.mock.calls[0][0].vigente.situacao).toBe("aprovado")
    expect(corpos).toEqual([
      {
        tom: "formal",
        emoji: "nenhum",
        ritmo: "direto",
        diferenciais: ["entrega_mesmo_dia"],
        diferenciais_extras: ["Troca em 7 dias"],
        expressoes: ["show"],
        cumprimentos: ["Opa, tudo certo?"],
        despedidas: ["Qualquer coisa chama aqui"],
        frases: ["Esse aqui tá saindo muito"],
        rapport: false,
        aceite: true,
      },
    ])
  }, 15_000)

  it("o rapport começa em Sim (recomendado) e vai assim no envio", async () => {
    const user = userEvent.setup()
    const { corpos } = montar(OK)
    expect(screen.getByRole("radio", { name: "Sim (recomendado)" })).toBeChecked()
    await responderTudo(user)
    await aceitar(user)
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(corpos).toHaveLength(1))
    expect(corpos[0]).toMatchObject({ rapport: true, cumprimentos: [], despedidas: [], frases: [] })
  })

  it("avisa que a IA fala sempre no tom da loja quando o rapport é Não", async () => {
    const user = userEvent.setup()
    montar()
    const aviso = "A IA fala sempre no tom da sua loja."
    expect(screen.queryByText(aviso)).not.toBeInTheDocument()
    await user.click(screen.getByRole("radio", { name: "Não" }))
    expect(screen.getByText(aviso)).toBeInTheDocument()
    await user.click(screen.getByRole("radio", { name: "Sim (recomendado)" }))
    expect(screen.queryByText(aviso)).not.toBeInTheDocument()
  })

  it("respeita os limites de quantidade dos exemplos (3, 3 e 5)", async () => {
    const user = userEvent.setup()
    montar()
    for (const [botao, max] of [
      ["Adicionar cumprimento", 3],
      ["Adicionar despedida", 3],
      ["Adicionar frase", 5],
    ] as const) {
      for (let i = 0; i < max; i++) await user.click(screen.getByRole("button", { name: botao }))
      expect(screen.queryByRole("button", { name: botao })).not.toBeInTheDocument()
    }
  })

  it("não envia sem responder as três perguntas de escolha", async () => {
    const user = userEvent.setup()
    const { chamadas, aoEnviado } = montar(OK)
    await aceitar(user)
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    expect(screen.getAllByText("Escolha uma opção.")).toHaveLength(3)
    expect(chamadas).toHaveLength(0)
    expect(aoEnviado).not.toHaveBeenCalled()
  })

  it("vem preenchido com as respostas anteriores ao refazer", () => {
    montar({}, { inicial: versao().respostas })
    expect(screen.getByRole("radio", { name: "Descontraído" })).toBeChecked()
    expect(screen.getByRole("radio", { name: "Poucos" })).toBeChecked()
    expect(screen.getByRole("checkbox", { name: "Entrega no mesmo dia" })).toBeChecked()
    expect(screen.getByRole("textbox", { name: "Expressão 1" })).toHaveValue("show")
    expect(screen.getByRole("textbox", { name: "Cumprimento 1" })).toHaveValue("Opa, tudo certo?")
    expect(screen.getByRole("textbox", { name: "Despedida 1" })).toHaveValue(
      "Qualquer coisa chama aqui",
    )
    expect(screen.getByRole("textbox", { name: "Frase 1" })).toHaveValue(
      "Esse aqui tá saindo muito",
    )
    expect(screen.getByRole("radio", { name: "Sim (recomendado)" })).toBeChecked()
  })

  it("abre com o rapport Não e o aviso quando o perfil anterior desligou", () => {
    montar({}, { inicial: { ...versao().respostas, rapport: false } })
    expect(screen.getByRole("radio", { name: "Não" })).toBeChecked()
    expect(screen.getByText(/A IA fala sempre no tom da sua loja/)).toBeInTheDocument()
  })

  it("mostra os erros 422 da API em cada campo", async () => {
    const user = userEvent.setup()
    montar({
      [ROTA]: {
        status: 422,
        corpo: {
          erros: [
            {
              caminho: "expressoes",
              mensagem: "Não use números, valores nem palavras de promoção",
            },
            {
              caminho: "diferenciais_extras",
              mensagem: "Use no máximo 3 itens",
            },
            { caminho: "frases.1", mensagem: "Não use palavrão nem ofensa" },
            { caminho: "cumprimentos.0", mensagem: "Não use números nem valores" },
          ],
        },
      },
    })
    await responderTudo(user)
    await aceitar(user)
    await user.click(screen.getByRole("button", { name: "Enviar" }))

    expect(
      await screen.findByText("Não use números, valores nem palavras de promoção"),
    ).toBeInTheDocument()
    expect(screen.getByText("Use no máximo 3 itens")).toBeInTheDocument()
    // O erro do item aparece no cartão do campo certo (frases), não como aviso geral.
    const frases = screen.getByRole("group", { name: "Frases típicas da sua equipe" })
    expect(within(frases).getByText("Não use palavrão nem ofensa")).toBeInTheDocument()
    const cumprimentos = screen.getByRole("group", { name: "Como sua equipe cumprimenta o cliente" })
    expect(within(cumprimentos).getByText("Não use números nem valores")).toBeInTheDocument()
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  it("mostra o aceite desmarcado e o botão Enviar bloqueado até marcar", async () => {
    const user = userEvent.setup()
    const { chamadas, aoEnviado } = montar(OK)
    const caixa = screen.getByRole("checkbox", { name: TEXTO_ACEITE })
    expect(caixa).not.toBeChecked()
    const enviar = screen.getByRole("button", { name: "Enviar" })
    expect(enviar).toBeDisabled()
    await responderTudo(user)
    await user.click(enviar)
    expect(chamadas).toHaveLength(0)
    expect(aoEnviado).not.toHaveBeenCalled()

    await user.click(caixa)
    expect(enviar).toBeEnabled()
    await user.click(caixa)
    expect(enviar).toBeDisabled()
  })

  it("mostra no campo do aceite o 422 da API", async () => {
    const user = userEvent.setup()
    const { aoEnviado } = montar({
      [ROTA]: {
        status: 422,
        corpo: { erros: [{ caminho: "aceite", mensagem: "Marque o aceite para enviar." }] },
      },
    })
    await responderTudo(user)
    await aceitar(user)
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    expect(await screen.findByText("Marque o aceite para enviar.")).toBeInTheDocument()
    expect(screen.getByRole("checkbox", { name: TEXTO_ACEITE })).toHaveAccessibleDescription(
      "Marque o aceite para enviar.",
    )
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(aoEnviado).not.toHaveBeenCalled()
  })

  it("não fala de teste, análise nem limite diário", () => {
    montar()
    expect(screen.queryByText(/teste|testar|análise|limite|por dia/i)).not.toBeInTheDocument()
  })

  it("o botão Cancelar avisa quem chamou", async () => {
    const user = userEvent.setup()
    const { aoCancelar } = montar()
    await user.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(aoCancelar).toHaveBeenCalled()
  })
})
