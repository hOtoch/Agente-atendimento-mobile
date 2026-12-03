import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { LOJA } from "@/features/onboarding/api-falsa"

import { FormularioPerfil } from "./formulario-perfil"
import { apiEnvio, estado, exportFicticio, versao } from "./testes"

const ROTA = `POST /lojas/${LOJA}/perfil-atendimento/versoes`

type Rotas = Parameters<typeof apiEnvio>[0]

function montar(rotas: Rotas = {}, props: Partial<React.ComponentProps<typeof FormularioPerfil>> = {}) {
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
    corpo: { ...estado({ em_andamento: versao({ situacao: "em_revisao" }) }), aviso: null },
  },
}

async function responderTudo(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("radio", { name: "Formal" }))
  await user.click(screen.getByRole("radio", { name: "Nenhum" }))
  await user.click(screen.getByRole("radio", { name: "Direto ao ponto" }))
}

describe("FormularioPerfil", () => {
  it("mostra as 5 perguntas do questionário e o cartão das conversas", () => {
    montar()
    const titulos = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)
    expect(titulos).toEqual([
      "Como sua loja fala com o cliente?",
      "Emojis nas mensagens?",
      "Até chegar na oferta, como você prefere conversar?",
      "O que diferencia sua loja?",
      "Expressões que sua equipe usa",
      "Conversas de vendas da sua loja",
    ])
    expect(screen.getByRole("radio", { name: "Descontraído" })).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: "Conversa mais sobre o uso" })).toBeInTheDocument()
    expect(screen.getByRole("checkbox", { name: "Assistência técnica própria" })).toBeInTheDocument()
  })

  it("envia só o questionário (sem arquivos) em multipart e entrega o resultado", async () => {
    const user = userEvent.setup()
    const { campo, aoEnviado } = montar(OK)
    await responderTudo(user)
    await user.click(screen.getByRole("checkbox", { name: "Entrega no mesmo dia" }))
    await user.click(screen.getByRole("button", { name: "Adicionar diferencial" }))
    await user.type(screen.getByRole("textbox", { name: "Diferencial 1" }), "  Troca em 7 dias ")
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" }))
    await user.type(screen.getByRole("textbox", { name: "Expressão 1" }), "show")
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" })) // fica em branco: não vai
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))

    await waitFor(() => expect(aoEnviado).toHaveBeenCalledTimes(1))
    expect(aoEnviado.mock.calls[0][0].aviso).toBeNull()
    expect(JSON.parse(String(campo("respostas")[0]))).toEqual({
      tom: "formal",
      emoji: "nenhum",
      ritmo: "direto",
      diferenciais: ["entrega_mesmo_dia"],
      diferenciais_extras: ["Troca em 7 dias"],
      expressoes: ["show"],
    })
    expect(campo("arquivos")).toHaveLength(0)
    expect(campo("consentimento")).toEqual(["false"])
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

  it("ao escolher o arquivo lista os participantes e só envia com a loja marcada e o consentimento", async () => {
    const user = userEvent.setup()
    const { chamadas, campo, aoEnviado } = montar(OK)
    await responderTudo(user)
    await user.upload(screen.getByLabelText("Escolher conversas (.txt)"), exportFicticio())

    const grupo = await screen.findByRole("radiogroup", { name: /Quem é a loja em conversa\.txt/ })
    expect(within(grupo).getByRole("radio", { name: "Cliente Um" })).toBeInTheDocument()
    expect(within(grupo).getByRole("radio", { name: "Loja Centro" })).toBeInTheDocument()
    expect(chamadas).toHaveLength(0) // nada sai antes do clique em enviar

    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))
    expect(await screen.findByText("Marque quem é a loja nesta conversa.")).toBeInTheDocument()
    expect(screen.getByText("Confirme que você pode compartilhar estas conversas.")).toBeInTheDocument()
    expect(chamadas).toHaveLength(0)

    await user.click(within(grupo).getByRole("radio", { name: "Loja Centro" }))
    await user.click(screen.getByRole("checkbox", { name: /Tenho autorização para compartilhar/ }))
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))

    await waitFor(() => expect(aoEnviado).toHaveBeenCalledTimes(1))
    const arquivos = campo("arquivos")
    expect(arquivos).toHaveLength(1)
    expect((arquivos[0] as File).name).toBe("conversa.txt")
    expect(campo("participantes")).toEqual(["Loja Centro"])
    expect(campo("consentimento")).toEqual(["true"])
  })

  it("avisa quando o arquivo não parece uma exportação do WhatsApp", async () => {
    const user = userEvent.setup()
    montar()
    const arquivo = new File(["nada de conversa aqui"], "notas.txt", { type: "text/plain" })
    await user.upload(screen.getByLabelText("Escolher conversas (.txt)"), arquivo)
    expect(await screen.findByText(/notas\.txt.*exportação do WhatsApp/)).toBeInTheDocument()
    expect(screen.queryByRole("radiogroup", { name: /Quem é a loja/ })).not.toBeInTheDocument()
  })

  it("recusa arquivo maior que 1 MB e passa de 5 arquivos, com mensagem clara", async () => {
    const user = userEvent.setup()
    montar()
    const entrada = screen.getByLabelText("Escolher conversas (.txt)")
    const grande = new File(["a".repeat(1024 * 1024 + 1)], "grande.txt", { type: "text/plain" })
    await user.upload(entrada, grande)
    expect(await screen.findByText(/grande\.txt.*maior que 1 MB/)).toBeInTheDocument()

    const seis = Array.from({ length: 6 }, (_, i) => exportFicticio(`c${i}.txt`))
    await user.upload(entrada, seis)
    expect(await screen.findByText(/no máximo 5 conversas/)).toBeInTheDocument()
    expect(screen.getAllByRole("radiogroup", { name: /Quem é a loja/ })).toHaveLength(5)
  })

  it("remove uma conversa da lista", async () => {
    const user = userEvent.setup()
    montar()
    await user.upload(screen.getByLabelText("Escolher conversas (.txt)"), exportFicticio())
    await screen.findByRole("radiogroup", { name: /Quem é a loja/ })
    await user.click(screen.getByRole("button", { name: "Remover conversa.txt" }))
    expect(screen.queryByRole("radiogroup", { name: /Quem é a loja/ })).not.toBeInTheDocument()
  })

  it("mostra os erros 422 da API em cada campo", async () => {
    const user = userEvent.setup()
    montar({
      [ROTA]: {
        status: 422,
        corpo: {
          erros: [
            { caminho: "expressoes", mensagem: "Não use números, valores nem palavras de promoção" },
            { caminho: "diferenciais_extras", mensagem: "Use no máximo 3 itens" },
            { caminho: "arquivos[0]", mensagem: "Arquivo maior que 1 MB" },
          ],
        },
      },
    })
    await responderTudo(user)
    await user.upload(screen.getByLabelText("Escolher conversas (.txt)"), exportFicticio())
    const grupo = await screen.findByRole("radiogroup", { name: /Quem é a loja/ })
    await user.click(within(grupo).getByRole("radio", { name: "Loja Centro" }))
    await user.click(screen.getByRole("checkbox", { name: /Tenho autorização/ }))
    await user.click(screen.getByRole("button", { name: "Enviar para revisão" }))

    expect(await screen.findByText("Não use números, valores nem palavras de promoção")).toBeInTheDocument()
    expect(screen.getByText("Use no máximo 3 itens")).toBeInTheDocument()
    expect(screen.getByText("Arquivo maior que 1 MB")).toBeInTheDocument()
  })

  it("o botão Cancelar avisa quem chamou", async () => {
    const user = userEvent.setup()
    const { aoCancelar } = montar()
    await user.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(aoCancelar).toHaveBeenCalled()
  })
})
