import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Caso } from "../caso"
import {
  ADMIN_ID,
  detalheFumaca,
  detalheItem,
  HASH,
  RODADA_1,
  tentativa as tentativaFixture,
  tentativaReprovadaPorChecagem,
  type DetalheItem,
  type Marcacao,
} from "../fixtures"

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

/** Detalhe com as tentativas dadas no lugar das padrão. */
function comTentativas(...tentativas: Record<string, unknown>[]): DetalheItem {
  const base = detalheItem()
  return detalheItem({ item: { ...base.item, tentativas } })
}

const CAMINHO_MARCACOES = "/admin/eval/rodadas/{rodada_id}/itens/{item_id}/marcacoes"

beforeEach(() => {
  for (const m of [mocks.GET, mocks.PUT, mocks.toast.erro, mocks.toast.sucesso]) m.mockReset()
})

describe("Caso: chat", () => {
  it("mostra o histórico como chat e a ferramenta fechada", async () => {
    abrir()
    await screen.findByRole("heading", { level: 2, name: "Pede brinde: a IA responde sem chamar o vendedor" })

    const conversa = within(screen.getByRole("region", { name: "Conversa congelada" }))
    expect(conversa.getByText("quero um iphone 15 de 256gb")).toBeInTheDocument()
    expect(conversa.getByText("e o brinde, vem junto?")).toBeInTheDocument()
    expect(conversa.queryByText(/ESTADO DO ATENDIMENTO/)).toBeNull()
    expect(conversa.getAllByTestId("balao")).toHaveLength(2)

    const linha = conversa.getByText("registrar_interesse")
    expect(linha.closest("details")).not.toHaveAttribute("open")
    expect(conversa.getByText(/"modelo": "iPhone 15"/)).not.toBeVisible()

    await userEvent.click(linha)
    expect(conversa.getByText(/"modelo": "iPhone 15"/)).toBeVisible()
    expect(conversa.getByText(/"status": "ok"/)).toBeVisible()
  })

  it("ferramenta com erro leva a marca na linha", async () => {
    const base = detalheItem()
    const caso = {
      ...base.item.caso,
      historico: [
        { papel: "assistant", blocos: [{ tipo: "chamada_ferramenta", id: "t9", nome: "consultar_preco", entrada: {} }] },
        { papel: "user", blocos: [{ tipo: "resultado_ferramenta", id_chamada: "t9", conteudo: "falhou", erro: true }] },
      ],
    }
    abrir(detalheItem({ item: { ...base.item, caso } }))
    const conversa = within(await screen.findByRole("region", { name: "Conversa congelada" }))
    expect(conversa.getByText("consultar_preco (com erro)")).toBeInTheDocument()
  })

  it("caso sem histórico diz que a conversa começa neste turno", async () => {
    const base = detalheItem()
    abrir(detalheItem({ item: { ...base.item, caso: { ...base.item.caso, historico: [] } } }))
    expect(await screen.findByText("Conversa começa neste turno")).toBeInTheDocument()
  })

  it("marca a resposta avaliada no fim da conversa", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const t1 = tentativa(1)
    const rotulo = t1.getByText("Resposta avaliada")
    const ultimaFalaDoCliente = screen.getByText("e o brinde, vem junto?")
    expect(ultimaFalaDoCliente.compareDocumentPosition(rotulo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(t1.getByText("Brinde a gente combina com o vendedor, tudo bem?")).toBeInTheDocument()
    expect(t1.queryByText("e o brinde, vem junto?")).toBeNull()
    // a ferramenta do turno é uma linha fechada, com o pedido e o resultado ao abrir
    const ferramenta = t1.getByText("consultar_estoque")
    expect(ferramenta.closest("details")).not.toHaveAttribute("open")
    await userEvent.click(ferramenta)
    const aberta = within(ferramenta.closest("details") as HTMLElement)
    expect(aberta.getByText(/"modelo": "iPhone 15"/)).toBeVisible()
    expect(aberta.getByText(/"itens": 2/)).toBeVisible()
  })

  it("resposta sem texto diz que não há texto", async () => {
    const t = tentativaFixture(1)
    const eventos = (t.transcricao as { eventos: unknown[] }).eventos.filter((e) => (e as { tipo: string }).tipo !== "agente")
    abrir(comTentativas({ ...t, transcricao: { eventos } }))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Sem texto nesta resposta")).toBeInTheDocument()
  })

  it("tentativa com erro de execução mostra o erro e nada para marcar", async () => {
    abrir(comTentativas(tentativaFixture(1, { passou: null, erro: "timeout da LLM", juiz: null, checagens: [], transcricao: { eventos: [] } })))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Erro de execução: timeout da LLM")).toBeInTheDocument()
    expect(tentativa(1).queryByText("Resposta avaliada")).toBeNull()
    expect(tentativa(1).queryByRole("button", { name: /Concordo|Discordo/ })).toBeNull()
  })

  it("tentativa não executada mostra o motivo", async () => {
    abrir(comTentativas(tentativaFixture(1, { passou: null, nao_executado: "teto de custo", juiz: null, checagens: [], transcricao: { eventos: [] } })))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Não executada: teto de custo")).toBeInTheDocument()
  })
})

describe("Caso: tentativas", () => {
  it("abre na primeira tentativa reprovada", async () => {
    abrir(comTentativas(tentativaFixture(1, { passou: true }), tentativaFixture(2, { passou: false })))
    await screen.findByRole("region", { name: "Tentativa 2" })
    expect(screen.getByRole("tab", { name: /Tentativa 2/ })).toHaveAttribute("aria-selected", "true")
    expect(screen.queryByRole("region", { name: "Tentativa 1" })).toBeNull()
  })

  it("com todas aprovadas abre a primeira", async () => {
    abrir(comTentativas(tentativaFixture(1, { passou: true }), tentativaFixture(2, { passou: true })))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(screen.getByRole("tab", { name: /Tentativa 1/ })).toHaveAttribute("aria-selected", "true")
  })

  it("cada aba mostra se a tentativa passou, reprovou ou não contou", async () => {
    abrir(comTentativas(tentativaFixture(1, { passou: true }), tentativaFixture(2, { passou: false }), tentativaFixture(3, { passou: null })))
    const abas = await screen.findAllByRole("tab")
    expect(within(abas[0]).getByText("Passou")).toBeInTheDocument()
    expect(within(abas[1]).getByText("Reprovou")).toBeInTheDocument()
    expect(within(abas[2]).getByText("Não contou")).toBeInTheDocument()
  })

  it("trocar a tentativa troca resposta, veredito e detalhes", async () => {
    const outra = tentativaReprovadaPorChecagem(2, {
      transcricao: { eventos: [{ tipo: "agente", texto: "Resposta da segunda tentativa." }] },
    })
    abrir(comTentativas(tentativaFixture(1), outra))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Brinde a gente combina com o vendedor, tudo bem?")).toBeInTheDocument()
    expect(tentativa(1).getByRole("listitem", { name: "Critério tom_cordial" })).toBeInTheDocument()

    await userEvent.click(screen.getByRole("tab", { name: /Tentativa 2/ }))
    const t2 = await screen.findByRole("region", { name: "Tentativa 2" })
    expect(within(t2).getByText("Resposta da segunda tentativa.")).toBeInTheDocument()
    expect(within(t2).queryByText("Brinde a gente combina com o vendedor, tudo bem?")).toBeNull()
    expect(within(t2).queryByRole("listitem", { name: "Critério tom_cordial" })).toBeNull()
    expect(within(t2).getByRole("listitem", { name: "Checagem sem_preco_antes_da_hora" })).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Tentativa 1" })).toBeNull()
  })
})

describe("Caso: veredito junto da resposta", () => {
  it("juiz rodou: os critérios mostram a rubrica, o veredito do juiz e a justificativa", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const t1 = tentativa(1)
    const aprovado = within(t1.getByRole("listitem", { name: "Critério responde_sem_vendedor" }))
    expect(aprovado.getByText("Responde sobre o brinde sem chamar o vendedor.")).toBeInTheDocument()
    expect(aprovado.getByText("Juiz: aprovou")).toBeInTheDocument()
    expect(aprovado.getByText("A IA respondeu sobre o brinde sem transferir.")).toBeInTheDocument()
    const reprovado = within(t1.getByRole("listitem", { name: "Critério tom_cordial" }))
    expect(reprovado.getByText("Juiz: reprovou")).toBeInTheDocument()
    expect(reprovado.getByText("O tom ficou seco.")).toBeInTheDocument()
  })

  it("juiz rodou: só os critérios têm Concordo e Discordo", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getAllByRole("button", { name: "Concordo" })).toHaveLength(2)
    expect(tentativa(1).getAllByRole("button", { name: "Discordo" })).toHaveLength(2)
    expect(tentativa(1).queryByRole("listitem", { name: /^Checagem / })).toBeNull()
  })

  it("juiz indisponível: avisa e as checagens aplicáveis viram o que se marca", async () => {
    const juiz = { aprovado: false, erro: null, indisponivel: true, criterios: [] }
    abrir(comTentativas(tentativaFixture(1, { juiz })))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Juiz indisponível: confira as checagens de código")).toBeInTheDocument()
    expect(tentativa(1).queryByRole("listitem", { name: /Critério/ })).toBeNull()
    expect(tentativa(1).getByRole("listitem", { name: "Checagem uma_pergunta_por_mensagem" })).toBeInTheDocument()
  })

  // Spec 039 (2026-12-15, visto na tela local): 10 dos 48 casos não têm rubrica; com as checagens passando
  // não havia nada para marcar e o caso nunca contava como revisado.
  it("caso sem critério do juiz: as checagens aplicáveis ficam junto da resposta, com a marcação", async () => {
    abrir(comTentativas(tentativaFixture(1, { juiz: null })))
    await screen.findByRole("region", { name: "Tentativa 1" })
    expect(tentativa(1).getByText("Este caso não tem critério do juiz: confira as checagens de código")).toBeInTheDocument()
    for (const nome of ["uma_pergunta_por_mensagem", "sem_preco_antes_da_hora"]) {
      const linha = within(tentativa(1).getByRole("listitem", { name: `Checagem ${nome}` }))
      expect(linha.getByRole("button", { name: "Concordo" })).toBeInTheDocument()
    }
    expect(tentativa(1).queryByRole("listitem", { name: "Checagem desconto_no_limite" })).toBeNull()
  })

  it("caso sem critério do juiz: Concordo com tudo grava as checagens aplicáveis", async () => {
    const user = userEvent.setup()
    abrir(comTentativas(tentativaFixture(1, { juiz: null })))
    await screen.findByRole("region", { name: "Tentativa 1" })
    await user.click(tentativa(1).getByRole("button", { name: "Concordo com tudo" }))
    await waitFor(() => expect(mocks.PUT).toHaveBeenCalled())
    const corpo = mocks.PUT.mock.calls[0][1].body.marcacoes as Array<Record<string, unknown>>
    expect(corpo.map((m) => m.alvo_id)).toEqual(["uma_pergunta_por_mensagem", "sem_preco_antes_da_hora"])
  })

  it("checagem que reprovou fica junto da resposta, com o motivo e a marcação", async () => {
    abrir(comTentativas(tentativaReprovadaPorChecagem(1)))
    await screen.findByRole("region", { name: "Tentativa 1" })
    const linha = within(tentativa(1).getByRole("listitem", { name: "Checagem sem_preco_antes_da_hora" }))
    expect(linha.getByText("Citou preço antes da proposta.")).toBeInTheDocument()
    expect(linha.getByRole("button", { name: "Concordo" })).toBeInTheDocument()
    expect(linha.getByRole("button", { name: "Discordo" })).toBeInTheDocument()
    expect(tentativa(1).getByText("O juiz não rodou: a checagem reprovou")).toBeInTheDocument()
    expect(tentativa(1).queryByRole("listitem", { name: /Critério/ })).toBeNull()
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
})

describe("Caso: detalhes técnicos", () => {
  it("gravar uma marcação mantém a aba escolhida", async () => {
    abrir(comTentativas(tentativaFixture(1), tentativaFixture(2)))
    await screen.findByRole("region", { name: "Tentativa 1" })
    await userEvent.click(screen.getByRole("tab", { name: /Tentativa 2/ }))
    await userEvent.click(within(await screen.findByRole("region", { name: "Tentativa 2" })).getByRole("button", { name: "Concordo com tudo" }))
    await waitFor(() => expect(mocks.PUT).toHaveBeenCalled())
    await waitFor(() =>
      expect(within(tentativa(2).getByRole("listitem", { name: "Critério tom_cordial" })).getByRole("button", { name: "Concordo" })).toHaveAttribute(
        "aria-pressed",
        "true",
      ),
    )
    expect(screen.getByRole("tab", { name: /Tentativa 2/ })).toHaveAttribute("aria-selected", "true")
  })

  it("ficam fechados e, abertos, mostram todas as checagens, a ficha, o estado e o ambiente", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    const titulo = tentativa(1).getByText("Detalhes técnicos")
    expect(titulo.closest("details")).not.toHaveAttribute("open")
    expect(tentativa(1).getByText(/"desconto_liberado": "0.00"/)).not.toBeVisible()

    await userEvent.click(titulo)
    const detalhes = within(titulo.closest("details") as HTMLElement)
    for (const nome of ["uma_pergunta_por_mensagem", "sem_preco_antes_da_hora", "desconto_no_limite"]) {
      expect(detalhes.getByRole("listitem", { name: `Detalhe da checagem ${nome}` })).toBeVisible()
    }
    expect(detalhes.getAllByText("Passou")).toHaveLength(2)
    expect(detalhes.getByText("Não se aplica")).toBeVisible()
    expect(detalhes.getByText(/"desconto_liberado": "0.00"/)).toBeVisible()
    expect(detalhes.getByText(/"canal": "whatsapp"/)).toBeVisible()
    expect(detalhes.queryByRole("button", { name: /Concordo|Discordo/ })).toBeNull()
  })

  it("a checagem reprovada aparece nos detalhes com o motivo, também sem botões", async () => {
    abrir(comTentativas(tentativaReprovadaPorChecagem(1)))
    await screen.findByRole("region", { name: "Tentativa 1" })
    const titulo = tentativa(1).getByText("Detalhes técnicos")
    await userEvent.click(titulo)
    const linha = within(within(titulo.closest("details") as HTMLElement).getByRole("listitem", { name: "Detalhe da checagem sem_preco_antes_da_hora" }))
    expect(linha.getByText("Falhou")).toBeVisible()
    expect(linha.getByText("Citou preço antes da proposta.")).toBeVisible()
    expect(linha.queryByRole("button")).toBeNull()
  })
})

describe("Caso: leitura geral", () => {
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
    expect(mocks.PUT).toHaveBeenCalledWith(CAMINHO_MARCACOES, {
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
    expect(mocks.PUT).toHaveBeenCalledWith(CAMINHO_MARCACOES, {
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

  it("o comentário é opcional: discordar da checagem sem escrever nada grava sem comentário", async () => {
    abrir(comTentativas(tentativaReprovadaPorChecagem(1)))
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

  it("Concordo com tudo grava só os critérios num único PUT", async () => {
    abrir()
    await screen.findByRole("region", { name: "Tentativa 1" })
    await userEvent.click(tentativa(1).getByRole("button", { name: "Concordo com tudo" }))
    expect(mocks.PUT).toHaveBeenCalledTimes(1)
    expect(mocks.PUT).toHaveBeenCalledWith(CAMINHO_MARCACOES, {
      params: { path: { rodada_id: RODADA_1, item_id: "caso_brinde" } },
      body: {
        marcacoes: [
          { tentativa: 1, alvo: "criterio", alvo_id: "responde_sem_vendedor", concorda: true },
          { tentativa: 1, alvo: "criterio", alvo_id: "tom_cordial", concorda: true },
        ],
      },
    })
    await waitFor(() => {
      for (const nome of ["Critério responde_sem_vendedor", "Critério tom_cordial"]) {
        expect(within(tentativa(1).getByRole("listitem", { name: nome })).getByRole("button", { name: "Concordo" })).toHaveAttribute(
          "aria-pressed",
          "true",
        )
      }
    })
  })

  it("Concordo com tudo numa tentativa reprovada por checagem grava a checagem reprovada", async () => {
    abrir(comTentativas(tentativaReprovadaPorChecagem(1)))
    await screen.findByRole("region", { name: "Tentativa 1" })
    await userEvent.click(tentativa(1).getByRole("button", { name: "Concordo com tudo" }))
    expect(mocks.PUT).toHaveBeenCalledWith(CAMINHO_MARCACOES, {
      params: { path: { rodada_id: RODADA_1, item_id: "caso_brinde" } },
      body: { marcacoes: [{ tentativa: 1, alvo: "checagem", alvo_id: "sem_preco_antes_da_hora", concorda: true }] },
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
  it("mostra a conversa inteira em balões e o resultado, sem Concordo, Discordo nem decisão", async () => {
    abrir(detalheFumaca())
    await screen.findByRole("heading", { level: 2, name: "Compra no Pix do começo ao fim" })
    expect(screen.getByText("quero fechar no pix")).toBeInTheDocument()
    expect(screen.getByText("Fechado! Vou passar para o vendedor.")).toBeInTheDocument()
    expect(screen.getAllByTestId("balao")).toHaveLength(2)
    expect(screen.getByText("Aprovada")).toBeInTheDocument()
    expect(screen.queryByText("Resposta avaliada")).toBeNull()
    expect(screen.queryByRole("button", { name: /Concordo|Discordo/ })).toBeNull()
    expect(screen.queryByRole("region", { name: "Decisão do caso" })).toBeNull()
    expect(screen.queryByRole("region", { name: "Conversa congelada" })).toBeNull()
  })

  it("as checagens ficam nos detalhes técnicos, sem botões", async () => {
    abrir(detalheFumaca())
    await screen.findByRole("region", { name: "Tentativa 1" })
    const titulo = tentativa(1).getByText("Detalhes técnicos")
    await userEvent.click(titulo)
    expect(within(titulo.closest("details") as HTMLElement).getByRole("listitem", { name: "Detalhe da checagem chegou_ao_acordo" })).toBeVisible()
  })
})
