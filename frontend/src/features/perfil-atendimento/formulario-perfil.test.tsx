import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { LOJA } from "@/features/onboarding/api-falsa"

import { FormularioPerfil } from "./formulario-perfil"
import { apiEnvio, estado, versao } from "./testes"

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
    corpo: estado({ em_andamento: versao({ situacao: "em_teste" }) }),
  },
}

async function responderTudo(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("radio", { name: "Formal" }))
  await user.click(screen.getByRole("radio", { name: "Nenhum" }))
  await user.click(screen.getByRole("radio", { name: "Direto ao ponto" }))
}

describe("FormularioPerfil", () => {
  it("mostra as 5 perguntas do questionário, sem envio de conversas", () => {
    montar()
    const titulos = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)
    expect(titulos).toEqual([
      "Como sua loja fala com o cliente?",
      "Emojis nas mensagens?",
      "Até chegar na oferta, como você prefere conversar?",
      "O que diferencia sua loja?",
      "Expressões que sua equipe usa",
    ])
    expect(screen.queryByLabelText("Escolher conversas (.txt)")).not.toBeInTheDocument()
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
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))

    await waitFor(() => expect(aoEnviado).toHaveBeenCalledTimes(1))
    expect(aoEnviado.mock.calls[0][0].em_andamento.situacao).toBe("em_teste")
    expect(corpos).toEqual([
      {
        tom: "formal",
        emoji: "nenhum",
        ritmo: "direto",
        diferenciais: ["entrega_mesmo_dia"],
        diferenciais_extras: ["Troca em 7 dias"],
        expressoes: ["show"],
        cumprimentos: [],
        despedidas: [],
        frases: [],
        rapport: true,
      },
    ])
  })

  it("não envia sem responder as três perguntas de escolha", async () => {
    const user = userEvent.setup()
    const { chamadas, aoEnviado } = montar(OK)
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))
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
          ],
        },
      },
    })
    await responderTudo(user)
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))

    expect(
      await screen.findByText("Não use números, valores nem palavras de promoção"),
    ).toBeInTheDocument()
    expect(screen.getByText("Use no máximo 3 itens")).toBeInTheDocument()
    expect(screen.getByText("Não use palavrão nem ofensa")).toBeInTheDocument()
  })

  it("mostra a mensagem do limite diário (429)", async () => {
    const user = userEvent.setup()
    const { aoEnviado } = montar({
      [ROTA]: {
        status: 429,
        corpo: {
          erros: [
            {
              caminho: "limite",
              mensagem: "Você já enviou 3 perfis hoje. Pode reenviar amanhã.",
            },
          ],
        },
      },
    })
    await responderTudo(user)
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Você já enviou 3 perfis hoje.")
    expect(aoEnviado).not.toHaveBeenCalled()
  })

  it("ao refazer repassa o que já foi enviado nos campos sem tela (exemplos e rapport)", async () => {
    const user = userEvent.setup()
    const { corpos } = montar(OK, {
      inicial: {
        ...versao().respostas,
        rapport: false,
        frases: ["Já separo o seu aqui"],
      },
    })
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))
    await waitFor(() => expect(corpos).toHaveLength(1))
    expect(corpos[0]).toMatchObject({
      rapport: false,
      frases: ["Já separo o seu aqui"],
    })
  })

  it("o botão Cancelar avisa quem chamou", async () => {
    const user = userEvent.setup()
    const { aoCancelar } = montar()
    await user.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(aoCancelar).toHaveBeenCalled()
  })
})
