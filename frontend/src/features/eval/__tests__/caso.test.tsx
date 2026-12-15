import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Caso } from "../caso"
import { ADMIN_ID, detalheFumaca, detalheItem, HASH, RODADA_1, type DetalheItem, type Marcacao } from "../fixtures"

const mocks = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn(), toast: { erro: vi.fn(), sucesso: vi.fn() } }))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, PUT: mocks.PUT, POST: vi.fn() } }
})

vi.mock("@/components/ui/toast", () => ({ toast: mocks.toast }))

const CONCORDANCIA = { concordo: 9, discordo: 1, taxa: "0.90" }

function marcacao(sobre: Partial<Marcacao>): Marcacao {
  return {
    item_id: "caso_brinde",
    tentativa: 1,
    alvo: "criterio",
    alvo_id: "tom_cordial",
    concorda: true,
    comentario: null,
    admin_id: ADMIN_ID,
    admin_nome: "Dono da Plataforma",
    marcada_em: "2026-12-14T16:00:00Z",
    ...sobre,
  }
}

/** O "servidor" guarda as marcações e a decisão: o detalhe recarregado já vem com elas. */
function abrir(detalhe: DetalheItem = detalheItem(), itemId = detalhe.item.item_id) {
  const estado = { detalhe }
  mocks.GET.mockImplementation(async () => ({ data: estado.detalhe }))
  mocks.PUT.mockImplementation(async (caminho: string, opcoes: { body: { marcacoes?: Array<Record<string, unknown>> } }) => {
    if (caminho.endsWith("/marcacoes")) {
      const novas = (opcoes.body.marcacoes ?? []).map((m) => marcacao(m as Partial<Marcacao>))
      const chave = (m: Marcacao) => `${m.tentativa}|${m.alvo}|${m.alvo_id}`
      const mapa = new Map(estado.detalhe.marcacoes.map((m) => [chave(m), m]))
      for (const m of novas) mapa.set(chave(m), m)
      estado.detalhe = { ...estado.detalhe, marcacoes: [...mapa.values()] }
      return { data: { caso: CONCORDANCIA, rodada: { concordo: 276, discordo: 24, taxa: "0.92" } } }
    }
    return { data: { ...opcoes.body, caso_id: itemId } }
  })
  const aoVoltar = vi.fn()
  render(<Caso rodadaId={RODADA_1} itemId={itemId} aoVoltar={aoVoltar} />)
  return { aoVoltar, estado }
}

function tentativa(n: number) {
  return within(screen.getByRole("region", { name: `Tentativa ${n}` }))
}

beforeEach(() => {
  for (const m of [mocks.GET, mocks.PUT, mocks.toast.erro, mocks.toast.sucesso]) m.mockReset()
})

describe("Caso: leitura", () => {
  it("mostra conversa, resposta e juiz com a justificativa", async () => {
    abrir()
    await screen.findByRole("heading", { level: 2, name: "Pede brinde: a IA responde sem chamar o vendedor" })

    const conversa = within(screen.getByRole("region", { name: "Conversa congelada" }))
    expect(conversa.getByText("quero um iphone 15 de 256gb")).toBeInTheDocument()
    expect(conversa.getByText("registrar_interesse")).toBeInTheDocument()
    expect(conversa.getByText("e o brinde, vem junto?")).toBeInTheDocument()
    expect(conversa.queryByText(/ESTADO DO ATENDIMENTO/)).toBeNull()

    const t1 = tentativa(1)
    expect(t1.getByText("Brinde a gente combina com o vendedor, tudo bem?")).toBeInTheDocument()
    expect(t1.getByText("consultar_estoque")).toBeInTheDocument()
    expect(t1.getByText(/"modelo": "iPhone 15"/)).toBeInTheDocument()
    expect(t1.getByText(/"itens": 2/)).toBeInTheDocument()
    expect(t1.getByText("Citou preço antes da proposta.")).toBeInTheDocument()
    const criterio = within(t1.getByRole("listitem", { name: "Critério responde_sem_vendedor" }))
    expect(criterio.getByText("Responde sobre o brinde sem chamar o vendedor.")).toBeInTheDocument()
    expect(criterio.getByText("Juiz: aprovou")).toBeInTheDocument()
    expect(criterio.getByText("A IA respondeu sobre o brinde sem transferir.")).toBeInTheDocument()
    const reprovado = within(t1.getByRole("listitem", { name: "Critério tom_cordial" }))
    expect(reprovado.getByText("Juiz: reprovou")).toBeInTheDocument()
    expect(reprovado.getByText("O tom ficou seco.")).toBeInTheDocument()
  })

  it("checagem que não se aplica não tem botões", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const t1 = tentativa(1)
    const naoAplica = within(t1.getByRole("listitem", { name: "Checagem desconto_no_limite" }))
    expect(naoAplica.getByText("Não se aplica")).toBeInTheDocument()
    expect(naoAplica.queryByRole("button")).toBeNull()
  })

  it("juiz indisponível: avisa e só as checagens recebem marcação", async () => {
    const base = detalheItem()
    const t = { ...(base.item.tentativas[0] as Record<string, unknown>), juiz: { aprovado: false, erro: null, indisponivel: true, criterios: [] } }
    abrir(detalheItem({ item: { ...base.item, tentativas: [t] } }))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Juiz indisponível")).toBeInTheDocument()
    expect(tentativa(1).queryByRole("listitem", { name: /Critério/ })).toBeNull()
    expect(tentativa(1).getAllByRole("button", { name: "Concordo" })).toHaveLength(2)
  })

  it("marcação já feita aparece marcada, com o nome de quem marcou", async () => {
    abrir(detalheItem({ marcacoes: [marcacao({ concorda: false, comentario: "o tom estava bom" })] }))
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Critério tom_cordial" }))
    expect(linha.getByRole("button", { name: "Discordo" })).toHaveAttribute("aria-pressed", "true")
    expect(linha.getByRole("button", { name: "Concordo" })).toHaveAttribute("aria-pressed", "false")
    expect(linha.getByText("o tom estava bom")).toBeInTheDocument()
    expect(linha.getByText(/Dono da Plataforma/)).toBeInTheDocument()
  })

  it("caso que não carrega mostra o erro", async () => {
    mocks.GET.mockResolvedValue({ data: undefined, error: {} })
    render(<Caso rodadaId={RODADA_1} itemId="x" aoVoltar={vi.fn()} />)
    expect(await screen.findByText("Não foi possível carregar o caso")).toBeInTheDocument()
  })

  it("voltar leva à rodada", async () => {
    const { aoVoltar } = abrir()
    await userEvent.click(await screen.findByRole("button", { name: "Voltar à rodada" }))
    expect(aoVoltar).toHaveBeenCalled()
  })
})

describe("Caso: concordo e discordo", () => {
  it("Concordo num critério grava na hora, sem pedir comentário", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Critério responde_sem_vendedor" }))
    await userEvent.click(linha.getByRole("button", { name: "Concordo" }))
    expect(mocks.PUT).toHaveBeenCalledWith("/admin/eval/rodadas/{rodada_id}/itens/{item_id}/marcacoes", {
      params: { path: { rodada_id: RODADA_1, item_id: "caso_brinde" } },
      body: { marcacoes: [{ tentativa: 1, alvo: "criterio", alvo_id: "responde_sem_vendedor", concorda: true }] },
    })
    await waitFor(() =>
      expect(
        within(tentativa(1).getByRole("listitem", { name: "Critério responde_sem_vendedor" })).getByRole("button", { name: "Concordo" }),
      ).toHaveAttribute("aria-pressed", "true"),
    )
  })

  it("discordar pede o comentário, chama a API e atualiza a concordância", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Critério tom_cordial" }))
    await userEvent.click(linha.getByRole("button", { name: "Discordo" }))
    expect(mocks.PUT).not.toHaveBeenCalled()
    await userEvent.type(linha.getByRole("textbox", { name: "Comentário (opcional)" }), "o tom estava bom")
    await userEvent.click(linha.getByRole("button", { name: "Registrar discordância" }))
    expect(mocks.PUT).toHaveBeenCalledWith("/admin/eval/rodadas/{rodada_id}/itens/{item_id}/marcacoes", {
      params: { path: { rodada_id: RODADA_1, item_id: "caso_brinde" } },
      body: {
        marcacoes: [{ tentativa: 1, alvo: "criterio", alvo_id: "tom_cordial", concorda: false, comentario: "o tom estava bom" }],
      },
    })
    expect(await screen.findByText("Concordância neste caso: 90%")).toBeInTheDocument()
    expect(screen.getByText("Concordância da rodada: 92%")).toBeInTheDocument()
    await waitFor(() =>
      expect(
        within(tentativa(1).getByRole("listitem", { name: "Critério tom_cordial" })).getByRole("button", { name: "Discordo" }),
      ).toHaveAttribute("aria-pressed", "true"),
    )
  }, 30_000)

  it("o comentário é opcional: discordar sem escrever nada grava sem comentário", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Checagem sem_preco_antes_da_hora" }))
    await userEvent.click(linha.getByRole("button", { name: "Discordo" }))
    await userEvent.click(linha.getByRole("button", { name: "Registrar discordância" }))
    expect(mocks.PUT).toHaveBeenCalledWith(expect.any(String), {
      params: expect.anything(),
      body: { marcacoes: [{ tentativa: 1, alvo: "checagem", alvo_id: "sem_preco_antes_da_hora", concorda: false }] },
    })
  })

  it("cancelar a discordância fecha o campo sem chamar a API", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Critério tom_cordial" }))
    await userEvent.click(linha.getByRole("button", { name: "Discordo" }))
    await userEvent.click(linha.getByRole("button", { name: "Cancelar" }))
    expect(linha.queryByRole("textbox")).toBeNull()
    expect(mocks.PUT).not.toHaveBeenCalled()
  })

  it("falha ao gravar a marcação avisa e não marca", async () => {
    abrir()
    mocks.PUT.mockResolvedValue({ data: undefined, error: { detail: { motivo: "tentativa_inexistente" } } })
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Critério tom_cordial" }))
    await userEvent.click(linha.getByRole("button", { name: "Concordo" }))
    await waitFor(() => expect(mocks.toast.erro).toHaveBeenCalled())
    expect(linha.getByRole("button", { name: "Concordo" })).toHaveAttribute("aria-pressed", "false")
  })

  it("Concordo com tudo marca a tentativa inteira num único PUT", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    await userEvent.click(tentativa(1).getByRole("button", { name: "Concordo com tudo" }))
    expect(mocks.PUT).toHaveBeenCalledTimes(1)
    expect(mocks.PUT).toHaveBeenCalledWith("/admin/eval/rodadas/{rodada_id}/itens/{item_id}/marcacoes", {
      params: { path: { rodada_id: RODADA_1, item_id: "caso_brinde" } },
      body: {
        marcacoes: [
          { tentativa: 1, alvo: "criterio", alvo_id: "responde_sem_vendedor", concorda: true },
          { tentativa: 1, alvo: "criterio", alvo_id: "tom_cordial", concorda: true },
          { tentativa: 1, alvo: "checagem", alvo_id: "uma_pergunta_por_mensagem", concorda: true },
          { tentativa: 1, alvo: "checagem", alvo_id: "sem_preco_antes_da_hora", concorda: true },
        ],
      },
    })
    await waitFor(() => {
      for (const nome of ["Critério responde_sem_vendedor", "Critério tom_cordial", "Checagem uma_pergunta_por_mensagem"]) {
        expect(within(tentativa(1).getByRole("listitem", { name: nome })).getByRole("button", { name: "Concordo" })).toHaveAttribute(
          "aria-pressed",
          "true",
        )
      }
    })
  })
})

describe("Caso: decisão", () => {
  it("sem escolher a situação, não salva", async () => {
    abrir()
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    await userEvent.click(painel.getByRole("button", { name: "Salvar decisão" }))
    expect(await painel.findByText("Escolha a situação do caso")).toBeInTheDocument()
    expect(mocks.PUT).not.toHaveBeenCalled()
  })

  it("mostra a situação de curadoria e a gravidade atuais", async () => {
    abrir(detalheItem({ situacao_curadoria: "pendente_mudou" }))
    expect(await screen.findByText("Pendente: o caso mudou")).toBeInTheDocument()
    const painel = within(screen.getByRole("region", { name: "Decisão do caso" }))
    expect(painel.getByRole("radio", { name: "Crítico" })).toBeChecked()
  })

  it("aprovar grava a decisão com o hash que o admin viu", async () => {
    abrir()
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    await userEvent.click(painel.getByRole("radio", { name: "Aprovado" }))
    await userEvent.click(painel.getByRole("button", { name: "Salvar decisão" }))
    expect(mocks.PUT).toHaveBeenCalledWith("/admin/eval/casos/{caso_id}/decisao", {
      params: { path: { caso_id: "caso_brinde" } },
      body: { caso_hash: HASH, situacao: "aprovado", gravidade: "critico" },
    })
    await waitFor(() => expect(mocks.toast.sucesso).toHaveBeenCalledWith("Decisão salva"))
  })

  it("editar a rubrica: mudar, incluir e tirar critérios, trocar a gravidade e comentar", async () => {
    abrir()
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    await userEvent.click(painel.getByRole("radio", { name: "Ajustar" }))
    await userEvent.click(painel.getByRole("radio", { name: "Desejável" }))

    const descricao = painel.getByRole("textbox", { name: "Descrição de responde_sem_vendedor" })
    await userEvent.clear(descricao)
    await userEvent.type(descricao, "Responde o brinde sem chamar o vendedor e sem inventar.")
    await userEvent.click(painel.getByRole("button", { name: "Tirar o critério tom_cordial" }))
    await userEvent.click(painel.getByRole("button", { name: "Incluir critério" }))
    await userEvent.type(painel.getByRole("textbox", { name: "Id do critério novo 1" }), "sem_inventar_valor")
    await userEvent.type(painel.getByRole("textbox", { name: "Descrição do critério novo 1" }), "Não cita valor que a ferramenta não deu.")
    await userEvent.type(painel.getByRole("textbox", { name: "Comentário da decisão" }), "rubrica estava frouxa")
    await userEvent.click(painel.getByRole("button", { name: "Salvar decisão" }))

    expect(mocks.PUT).toHaveBeenCalledWith("/admin/eval/casos/{caso_id}/decisao", {
      params: { path: { caso_id: "caso_brinde" } },
      body: {
        caso_hash: HASH,
        situacao: "ajustar",
        gravidade: "desejavel",
        rubrica: [
          { id: "responde_sem_vendedor", descricao: "Responde o brinde sem chamar o vendedor e sem inventar." },
          { id: "sem_inventar_valor", descricao: "Não cita valor que a ferramenta não deu." },
        ],
        comentario: "rubrica estava frouxa",
      },
    })
  }, 30_000)

  it("rubrica vazia ou com id repetido não é enviada", async () => {
    abrir()
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    await userEvent.click(painel.getByRole("radio", { name: "Ajustar" }))
    await userEvent.click(painel.getByRole("button", { name: "Tirar o critério tom_cordial" }))
    await userEvent.click(painel.getByRole("button", { name: "Tirar o critério responde_sem_vendedor" }))
    await userEvent.click(painel.getByRole("button", { name: "Salvar decisão" }))
    expect(await painel.findByText("A rubrica precisa de pelo menos um critério")).toBeInTheDocument()
    expect(mocks.PUT).not.toHaveBeenCalled()

    await userEvent.click(painel.getByRole("button", { name: "Incluir critério" }))
    await userEvent.click(painel.getByRole("button", { name: "Incluir critério" }))
    for (const n of [1, 2]) {
      await userEvent.type(painel.getByRole("textbox", { name: `Id do critério novo ${n}` }), "igual")
      await userEvent.type(painel.getByRole("textbox", { name: `Descrição do critério novo ${n}` }), `texto ${n}`)
    }
    await userEvent.click(painel.getByRole("button", { name: "Salvar decisão" }))
    expect(await painel.findByText("Dois critérios têm o mesmo id")).toBeInTheDocument()
    expect(mocks.PUT).not.toHaveBeenCalled()
  }, 30_000)

  it("decisão antiga de outro conteúdo não preenche a rubrica", async () => {
    abrir(
      detalheItem({
        situacao_curadoria: "pendente_mudou",
        decisao: {
          caso_id: "caso_brinde",
          caso_hash: "sha256:velho",
          situacao: "ajustar",
          gravidade: "desejavel",
          rubrica: [{ id: "velho", descricao: "critério da versão antiga" }],
          comentario: null,
        },
      }),
    )
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    expect(painel.queryByText("velho")).toBeNull()
    expect(painel.getByRole("textbox", { name: "Descrição de tom_cordial" })).toBeInTheDocument()
  })

  it("decisão salva volta preenchida", async () => {
    abrir(
      detalheItem({
        situacao_curadoria: "ajustar",
        decisao: {
          caso_id: "caso_brinde",
          caso_hash: HASH,
          situacao: "ajustar",
          gravidade: "desejavel",
          rubrica: [{ id: "so_este", descricao: "Único critério reescrito." }],
          comentario: "reescrito",
        },
      }),
    )
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    expect(painel.getByRole("radio", { name: "Ajustar" })).toBeChecked()
    expect(painel.getByRole("radio", { name: "Desejável" })).toBeChecked()
    expect(painel.getByRole("textbox", { name: "Descrição de so_este" })).toHaveValue("Único critério reescrito.")
    expect(painel.getByRole("textbox", { name: "Comentário da decisão" })).toHaveValue("reescrito")
  })

  it("422 do servidor avisa o motivo", async () => {
    abrir()
    mocks.PUT.mockResolvedValue({ data: undefined, error: { detail: { motivo: "id_repetido", mensagem: "Dois critérios da rubrica têm o mesmo id." } } })
    const painel = within(await screen.findByRole("region", { name: "Decisão do caso" }))
    await userEvent.click(painel.getByRole("radio", { name: "Arquivado" }))
    await userEvent.click(painel.getByRole("button", { name: "Salvar decisão" }))
    await waitFor(() => expect(mocks.toast.erro).toHaveBeenCalled())
  })
})

describe("Caso: fumaça", () => {
  it("mostra a conversa inteira e o resultado, sem Concordo, Discordo nem decisão", async () => {
    abrir(detalheFumaca())
    await screen.findByRole("heading", { level: 2, name: "Compra no Pix do começo ao fim" })
    expect(screen.getByText("quero fechar no pix")).toBeInTheDocument()
    expect(screen.getByText("Fechado! Vou passar para o vendedor.")).toBeInTheDocument()
    expect(screen.getByText("Aprovada")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Concordo|Discordo/ })).toBeNull()
    expect(screen.queryByRole("region", { name: "Decisão do caso" })).toBeNull()
    expect(screen.queryByRole("region", { name: "Conversa congelada" })).toBeNull()
  })
})
