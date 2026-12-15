import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { ErpConfig } from "./erp-config"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/erp`

const SAIDA = {
  configurada: true,
  provedor: "mercadophone",
  system_unit_id: 12,
  filtro_loja: "Centro",
  ativo: true,
  intervalo_min: 30,
  exportar_handoff: false,
  usar_taxas_erp: true,
  taxas_do_erp: false,
  chave_configurada: true,
  chave_atualizada_em: "2026-12-10T12:00:00Z",
  ultima_sincronizacao_em: null,
  ultimo_status: null,
  ultimo_relatorio: null,
}

const VAZIA = {
  ...SAIDA,
  configurada: false,
  chave_configurada: false,
  chave_atualizada_em: null,
  system_unit_id: null,
  filtro_loja: null,
  ativo: false,
  intervalo_min: 15,
}

type Resposta = { status?: number; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

type Acoes = {
  put?: (corpo: unknown) => Resposta
  testar?: () => Resposta
  sincronizar?: () => Resposta
  putChave?: (corpo: unknown) => Resposta
}

function apiFalsa(get: Resposta, acoes: Acoes | ((corpo: unknown) => Resposta) = {}) {
  const { put, testar, sincronizar, putChave }: Acoes = typeof acoes === "function" ? { put: acoes } : acoes
  const puts: unknown[] = []
  const putsChave: unknown[] = []
  const deletes: string[] = []
  const posts: string[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    if (pathname === `${ROTA}/chave`) {
      if (req.method === "DELETE") {
        deletes.push("chave")
        return new Response(null, { status: 204 })
      }
      const corpo = await req.json()
      putsChave.push(corpo)
      const r = putChave?.(corpo) ?? { corpo: { configurada: true, atualizada_em: "2026-12-11T10:00:00Z" } }
      return json(r.corpo, r.status ?? 200)
    }
    if (req.method === "POST" && pathname === `${ROTA}/testar`) {
      posts.push("testar")
      const r = testar?.() ?? {
        corpo: { ok: true, mensagem: "Conexão ok: a unidade 12 existe na chave do ERP.", unidades: [] },
      }
      return json(r.corpo, r.status ?? 200)
    }
    if (req.method === "POST" && pathname === `${ROTA}/sincronizar`) {
      posts.push("sincronizar")
      const r = sincronizar?.() ?? { corpo: SAIDA }
      return json(r.corpo, r.status ?? 200)
    }
    if (pathname !== ROTA) return json({ erros: [{ caminho: "rota", mensagem: "sem rota" }] }, 404)
    if (req.method === "GET") return json(get.corpo, get.status ?? 200)
    const corpo = await req.json()
    puts.push(corpo)
    const r: Resposta = put ? put(corpo) : { corpo: { ...SAIDA, ...(corpo as object) } }
    return json(r.corpo, r.status ?? 200)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), puts, posts, putsChave, deletes }
}

const RELATORIO_OK = {
  lidos: 2664,
  importados: 1087,
  outra_loja: 1500,
  descartados: 77,
  por_motivo: { sem_preco: 70, nao_e_celular: 7 },
  duracao_s: 21.3,
}

describe("ErpConfig", () => {
  it("carrega a conexão da loja e mostra os campos", async () => {
    const { cliente } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Unidade do ERP")).toHaveValue(12)
    expect(screen.getByLabelText("Filtro da loja")).toHaveValue("Centro")
    expect(screen.getByLabelText("Intervalo de sincronização (minutos)")).toHaveValue(30)
    expect(screen.getByRole("checkbox", { name: /Sincronização ativa/ })).toBeChecked()
    expect(screen.getByRole("checkbox", { name: /Exportar para o ERP/ })).not.toBeChecked()
  })

  it("loja sem conexão mostra o formulário vazio e a sincronização nunca feita", async () => {
    const { cliente } = apiFalsa({ corpo: VAZIA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Unidade do ERP")).toHaveValue(null)
    expect(screen.getByLabelText("Intervalo de sincronização (minutos)")).toHaveValue(15)
    expect(screen.getByRole("checkbox", { name: /Sincronização ativa/ })).not.toBeChecked()
    expect(screen.getByText("Ainda não sincronizou.")).toBeInTheDocument()
  })

  it("salva as alterações com PUT no formato da API", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    const unidade = await screen.findByLabelText("Unidade do ERP")
    await user.clear(unidade)
    await user.type(unidade, "20")
    const filtro = screen.getByLabelText("Filtro da loja")
    await user.clear(filtro)
    await user.click(screen.getByRole("checkbox", { name: /Exportar para o ERP/ }))
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({
      system_unit_id: 20,
      filtro_loja: null,
      ativo: true,
      intervalo_min: 30,
      exportar_handoff: true,
      usar_taxas_erp: true,
    })
  })

  describe("taxas do cartão do ERP", () => {
    it("o interruptor vem ligado e refletindo o valor salvo", async () => {
      const { cliente } = apiFalsa({ corpo: SAIDA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      const interruptor = await screen.findByRole("switch", { name: "Usar as taxas do cartão do ERP" })
      expect(interruptor).toBeChecked()
    })

    it("com a opção desligada na loja o interruptor vem desligado", async () => {
      const { cliente } = apiFalsa({ corpo: { ...SAIDA, usar_taxas_erp: false } })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      expect(await screen.findByRole("switch", { name: "Usar as taxas do cartão do ERP" })).not.toBeChecked()
    })

    it("desligar e salvar envia usar_taxas_erp: false (e nunca taxas_do_erp)", async () => {
      const user = userEvent.setup()
      const { cliente, puts } = apiFalsa({ corpo: { ...SAIDA, taxas_do_erp: true } })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await user.click(await screen.findByRole("switch", { name: "Usar as taxas do cartão do ERP" }))
      await user.click(screen.getByRole("button", { name: "Salvar" }))
      await waitFor(() => expect(puts).toHaveLength(1))
      expect(puts[0]).toMatchObject({ usar_taxas_erp: false })
      expect(puts[0]).not.toHaveProperty("taxas_do_erp")
      expect(screen.getByRole("switch", { name: "Usar as taxas do cartão do ERP" })).not.toBeChecked()
    })

    it("Sincronizar agora mostra o resultado das taxas e os avisos em Ver detalhes", async () => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: SAIDA },
        {
          sincronizar: () => ({
            corpo: {
              ...SAIDA,
              ultima_sincronizacao_em: "2026-11-22T15:30:00Z",
              ultimo_status: "ok",
              ultimo_relatorio: {
                ...RELATORIO_OK,
                taxas: { status: "aplicado", avisos: ["O ERP não tem taxa de débito."] },
              },
            },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Sincronizar agora" }))
      expect(await screen.findByText("Em dia")).toBeInTheDocument()
      const bloco = within(screen.getByText("Ver detalhes").closest("details")!)
      expect(bloco.getByText("Taxas do cartão").nextSibling).toHaveTextContent("Atualizadas do ERP")
      expect(bloco.getByText("O ERP não tem taxa de débito.")).toBeInTheDocument()
    })

    it.each([
      ["sem_taxas", "O ERP não tem taxas de cartão"],
      ["desligado", "Desligado em Ajustes"],
      ["erro", "Não foi possível ler"],
    ])("status %s aparece como texto legível", async (status, texto) => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: SAIDA },
        {
          sincronizar: () => ({
            corpo: {
              ...SAIDA,
              ultimo_status: "ok",
              ultimo_relatorio: { ...RELATORIO_OK, taxas: { status, avisos: [] } },
            },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Sincronizar agora" }))
      await screen.findByText("Em dia")
      expect(screen.getByText("Taxas do cartão").nextSibling).toHaveTextContent(texto)
    })
  })

  it("não envia e mostra o erro quando o intervalo é inválido", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    const intervalo = await screen.findByLabelText("Intervalo de sincronização (minutos)")
    await user.clear(intervalo)
    await user.type(intervalo, "2")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/entre 5 e 1440/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("exige a unidade para salvar", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: VAZIA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/Informe a unidade/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro por campo devolvido pela API", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: SAIDA }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "system_unit_id", mensagem: "deve ser maior que zero" }] },
    }))
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("deve ser maior que zero")).toBeInTheDocument()
  })

  it.each([
    ["ok", "Em dia", "sucesso"],
    ["parcial", "Com avisos", "aviso"],
    ["erro", "Falhou", "perigo"],
  ])("última sincronização %s mostra o selo %s", async (status, rotulo, tom) => {
    const { cliente } = apiFalsa({
      corpo: { ...SAIDA, ultima_sincronizacao_em: "2026-11-22T15:30:00Z", ultimo_status: status, ultimo_relatorio: RELATORIO_OK },
    })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    const selo = screen.getByText(rotulo).closest("[data-slot='selo']")
    expect(selo).toHaveAttribute("data-tom", tom)
    expect(screen.getByText(/Última sincronização/)).toHaveTextContent(/22\/11\/2026/)
  })

  it("conexão salva que nunca sincronizou mostra Sem sincronizar", async () => {
    const { cliente } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.getByText("Sem sincronizar").closest("[data-slot='selo']")).toHaveAttribute("data-tom", "neutro")
    expect(screen.getByText("Ainda não sincronizou.")).toBeInTheDocument()
  })

  it("conexão não salva mostra Não conectado e o Ajustar conexão já aberto", async () => {
    const { cliente } = apiFalsa({ corpo: VAZIA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.getByText("Não conectado").closest("[data-slot='selo']")).toHaveAttribute("data-tom", "neutro")
    expect(screen.getByText("Ajustar conexão").closest("details")!.open).toBe(true)
  })

  it("conexão salva traz o Ajustar conexão fechado e abre ao clicar", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    const bloco = screen.getByText("Ajustar conexão").closest("details")!
    expect(bloco.open).toBe(false)
    await user.click(screen.getByText("Ajustar conexão"))
    expect(bloco.open).toBe(true)
    expect(within(bloco).getByLabelText("Unidade do ERP")).toBeVisible()
    expect(within(bloco).getByRole("button", { name: "Salvar" })).toBeInTheDocument()
  })

  it("salvar com erro de campo abre o Ajustar conexão", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    const intervalo = await screen.findByLabelText("Intervalo de sincronização (minutos)")
    const bloco = screen.getByText("Ajustar conexão").closest("details")!
    await user.click(screen.getByText("Ajustar conexão"))
    await user.clear(intervalo)
    await user.type(intervalo, "2")
    await user.click(screen.getByText("Ajustar conexão"))
    expect(bloco.open).toBe(false)
    await user.click(within(bloco).getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(bloco.open).toBe(true))
    expect(within(bloco).getByText(/entre 5 e 1440/)).toBeInTheDocument()
  })

  it("o relatório da última sincronização fica em Ver detalhes, fechado", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({
      corpo: {
        ...SAIDA,
        ultima_sincronizacao_em: "2026-11-22T15:30:00Z",
        ultimo_status: "ok",
        ultimo_relatorio: RELATORIO_OK,
      },
    })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    const bloco = screen.getByText("Ver detalhes").closest("details")!
    expect(bloco.open).toBe(false)
    await user.click(screen.getByText("Ver detalhes"))
    expect(bloco.open).toBe(true)
    const relatorio = within(bloco)
    expect(relatorio.getByText("Itens lidos do ERP").nextSibling).toHaveTextContent("2.664")
    expect(relatorio.getByText("Importados").nextSibling).toHaveTextContent("1.087")
    expect(relatorio.getByText("De outra loja").nextSibling).toHaveTextContent("1.500")
    expect(relatorio.getByText("Sem preço").nextSibling).toHaveTextContent("70")
    expect(relatorio.getByText("Não é celular").nextSibling).toHaveTextContent("7")
    expect(relatorio.getByText("Duração").nextSibling).toHaveTextContent("21,3 s")
  })

  it("sem relatório não mostra Ver detalhes", async () => {
    const { cliente } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.queryByText("Ver detalhes")).not.toBeInTheDocument()
  })

  it("sincronização com erro: o relatório só aparece em Ver detalhes e diz que o estoque anterior ficou", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({
      corpo: {
        ...SAIDA,
        ultima_sincronizacao_em: "2026-11-22T15:30:00Z",
        ultimo_status: "erro",
        ultimo_relatorio: { erro: "ERP indisponível no momento: timeout", duracao_s: 15 },
      },
    })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.getByText("Falhou")).toBeInTheDocument()
    const bloco = screen.getByText("Ver detalhes").closest("details")!
    expect(bloco.open).toBe(false)
    await user.click(screen.getByText("Ver detalhes"))
    expect(within(bloco).getByText(/ERP indisponível no momento: timeout/)).toBeInTheDocument()
    expect(within(bloco).getByText(/estoque anterior foi mantido/i)).toBeInTheDocument()
  })

  it("loja sem chave nem conexão não pode testar nem sincronizar", async () => {
    const { cliente } = apiFalsa({ corpo: VAZIA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.getByRole("button", { name: "Testar conexão" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Sincronizar agora" })).toBeDisabled()
    expect(screen.getByText("Cole a chave primeiro")).toBeInTheDocument()
  })

  it("com chave e sem conexão salva, testa antes de salvar a unidade e só sincroniza depois", async () => {
    const { cliente } = apiFalsa({ corpo: { ...VAZIA, chave_configurada: true } })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.getByRole("button", { name: "Testar conexão" })).toBeEnabled()
    expect(screen.getByRole("button", { name: "Sincronizar agora" })).toBeDisabled()
    expect(screen.queryByText("Cole a chave primeiro")).not.toBeInTheDocument()
  })

  it("Testar conexão chama a API e mostra o resultado", async () => {
    const user = userEvent.setup()
    const { cliente, posts } = apiFalsa({ corpo: SAIDA })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    await user.click(screen.getByRole("button", { name: "Testar conexão" }))
    expect(await screen.findByText(/a unidade 12 existe na chave do ERP/)).toBeInTheDocument()
    expect(posts).toEqual(["testar"])
  })

  it("Testar conexão mostra a falha quando a unidade não existe na chave", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa(
      { corpo: SAIDA },
      {
        testar: () => ({
          corpo: { ok: false, mensagem: "A unidade 12 não existe na chave do ERP.", unidades: [] },
        }),
      },
    )
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    await user.click(screen.getByRole("button", { name: "Testar conexão" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("A unidade 12 não existe na chave do ERP.")
  })

  it("Sincronizar agora atualiza o status e o relatório com a resposta da API", async () => {
    const user = userEvent.setup()
    const { cliente, posts } = apiFalsa(
      { corpo: SAIDA },
      {
        sincronizar: () => ({
          corpo: {
            ...SAIDA,
            ultima_sincronizacao_em: "2026-11-22T15:30:00Z",
            ultimo_status: "ok",
            ultimo_relatorio: RELATORIO_OK,
          },
        }),
      },
    )
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    expect(screen.getByText("Ainda não sincronizou.")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    expect(await screen.findByText("Em dia")).toBeInTheDocument()
    expect(screen.getByText("2.664")).toBeInTheDocument()
    expect(posts).toEqual(["sincronizar"])
    expect(screen.queryByText("Ainda não sincronizou.")).not.toBeInTheDocument()
  })

  it("Sincronizar agora fica desabilitado enquanto roda (a leitura leva alguns segundos)", async () => {
    const user = userEvent.setup()
    let liberar: () => void = () => {}
    const espera = new Promise<void>((r) => (liberar = r))
    const fetchFalso = vi.fn(async (req: Request) => {
      const { pathname } = new URL(req.url)
      if (req.method === "POST") {
        await espera
        return json(SAIDA)
      }
      return pathname === ROTA ? json(SAIDA) : json({}, 404)
    })
    const cliente = criarCliente("http://api.local", fetchFalso)
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    await user.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    expect(await screen.findByRole("button", { name: "Sincronizando…" })).toBeDisabled()
    liberar()
    expect(await screen.findByRole("button", { name: "Sincronizar agora" })).toBeEnabled()
  })

  it("Sincronizar agora mostra o erro da API (ex.: ERP não configurado no servidor)", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa(
      { corpo: SAIDA },
      {
        sincronizar: () => ({
          status: 409,
          corpo: { erros: [{ caminho: "erp", mensagem: "Integração com o ERP não configurada no servidor." }] },
        }),
      },
    )
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Unidade do ERP")
    await user.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Integração com o ERP não configurada no servidor.",
    )
  })

  it("avisa quando não consegue carregar", async () => {
    const { cliente } = apiFalsa({ status: 500, corpo: { erros: [] } })
    render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
  })

  describe("chave do Mercado Phone", () => {
    const DUAS = [
      { system_unit_id: 1252, nome: "Loja Centro" },
      { system_unit_id: 1300, nome: "Loja Shopping" },
    ]

    it("sem chave mostra o campo de senha com o placeholder e o botão Salvar chave", async () => {
      const { cliente } = apiFalsa({ corpo: VAZIA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      const campo = await screen.findByLabelText("Chave do Mercado Phone")
      expect(campo).toHaveAttribute("type", "password")
      expect(campo).toHaveAttribute("placeholder", "Cole o link MCP do Mercado Phone")
      expect(screen.getByRole("button", { name: "Salvar chave" })).toBeDisabled()
      expect(screen.queryByText("Chave configurada")).not.toBeInTheDocument()
      expect(screen.queryByText(/chave de acesso fica no servidor/i)).not.toBeInTheDocument()
    })

    it("o \"?\" do campo explica como criar a chave no Mercado Phone", async () => {
      const { cliente } = apiFalsa({ corpo: VAZIA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Chave do Mercado Phone")
      await userEvent.setup().click(screen.getByRole("button", { name: "Ajuda: Chave do Mercado Phone" }))
      expect(screen.getByText(/platform\.mercadophone\.tech\/account/)).toBeInTheDocument()
      expect(screen.getByText(/Somente leitura/)).toBeInTheDocument()
    })

    it("colar o link e salvar mostra Chave configurada e o campo some", async () => {
      const user = userEvent.setup()
      const { cliente, putsChave } = apiFalsa({ corpo: VAZIA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      const link = "https://platform.mercadophone.tech/mcp/platform/?key=mpl_abc12345"
      await user.type(await screen.findByLabelText("Chave do Mercado Phone"), link)
      await user.click(screen.getByRole("button", { name: "Salvar chave" }))
      expect(await screen.findByText("Chave configurada")).toBeInTheDocument()
      expect(putsChave).toEqual([{ chave: link }])
      expect(screen.queryByLabelText("Chave do Mercado Phone")).not.toBeInTheDocument()
      expect(screen.queryByDisplayValue(/mpl_/)).not.toBeInTheDocument()
      expect(screen.getByRole("button", { name: "Testar conexão" })).toBeEnabled()
    })

    it("texto inválido: a mensagem do servidor aparece no campo e a chave não fica salva", async () => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: VAZIA },
        {
          putChave: () => ({
            status: 422,
            corpo: {
              codigo: "credencial_invalida",
              erros: [{ caminho: "chave", mensagem: "Cole o link MCP ou a chave que o Mercado Phone mostrou" }],
            },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      const campo = await screen.findByLabelText("Chave do Mercado Phone")
      await user.type(campo, "minha senha")
      await user.click(screen.getByRole("button", { name: "Salvar chave" }))
      expect(await screen.findByText("Cole o link MCP ou a chave que o Mercado Phone mostrou")).toBeInTheDocument()
      expect(campo).toHaveAccessibleDescription(/Cole o link MCP ou a chave/)
      expect(screen.queryByText("Chave configurada")).not.toBeInTheDocument()
    })

    it("cofre indisponível aparece como aviso geral", async () => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: VAZIA },
        {
          putChave: () => ({
            status: 409,
            corpo: {
              codigo: "cofre_indisponivel",
              erros: [{ caminho: "chave", mensagem: "O servidor não está pronto para guardar chaves; fale com a equipe" }],
            },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await user.type(await screen.findByLabelText("Chave do Mercado Phone"), "mpk_abc12345")
      await user.click(screen.getByRole("button", { name: "Salvar chave" }))
      expect(await screen.findByRole("alert")).toHaveTextContent("O servidor não está pronto para guardar chaves")
      expect(screen.queryByText("Chave configurada")).not.toBeInTheDocument()
    })

    it("com chave mostra o selo e os botões Trocar e Remover, nunca a chave", async () => {
      const { cliente } = apiFalsa({ corpo: SAIDA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      expect(await screen.findByText("Chave configurada")).toBeInTheDocument()
      expect(screen.getByRole("button", { name: "Trocar chave" })).toBeInTheDocument()
      expect(screen.getByRole("button", { name: "Remover chave" })).toBeInTheDocument()
      expect(screen.queryByLabelText("Chave do Mercado Phone")).not.toBeInTheDocument()
      expect(screen.queryByText(/mp[kl]_/)).not.toBeInTheDocument()
    })

    it("Trocar chave reabre o campo vazio e Cancelar volta ao selo", async () => {
      const user = userEvent.setup()
      const { cliente, putsChave } = apiFalsa({ corpo: SAIDA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await user.click(await screen.findByRole("button", { name: "Trocar chave" }))
      const campo = screen.getByLabelText("Chave do Mercado Phone")
      expect(campo).toHaveValue("")
      await user.click(screen.getByRole("button", { name: "Cancelar" }))
      expect(screen.queryByLabelText("Chave do Mercado Phone")).not.toBeInTheDocument()
      expect(screen.getByText("Chave configurada")).toBeInTheDocument()
      await user.click(screen.getByRole("button", { name: "Trocar chave" }))
      await user.type(screen.getByLabelText("Chave do Mercado Phone"), "mpk_nova12345")
      await user.click(screen.getByRole("button", { name: "Salvar chave" }))
      expect(await screen.findByText("Chave configurada")).toBeInTheDocument()
      expect(putsChave).toEqual([{ chave: "mpk_nova12345" }])
    })

    it("Remover chave pede confirmação e, confirmada, volta o campo vazio", async () => {
      const user = userEvent.setup()
      const { cliente, deletes } = apiFalsa({ corpo: SAIDA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await user.click(await screen.findByRole("button", { name: "Remover chave" }))
      expect(deletes).toEqual([])
      const dialogo = await screen.findByRole("dialog")
      await user.click(within(dialogo).getByRole("button", { name: "Remover chave" }))
      expect(await screen.findByLabelText("Chave do Mercado Phone")).toHaveValue("")
      expect(deletes).toEqual(["chave"])
      expect(screen.queryByText("Chave configurada")).not.toBeInTheDocument()
      expect(screen.getByRole("button", { name: "Testar conexão" })).toBeDisabled()
    })

    it("Remover chave cancelado não apaga nada", async () => {
      const user = userEvent.setup()
      const { cliente, deletes } = apiFalsa({ corpo: SAIDA })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await user.click(await screen.findByRole("button", { name: "Remover chave" }))
      await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancelar" }))
      expect(deletes).toEqual([])
      expect(screen.getByText("Chave configurada")).toBeInTheDocument()
    })

    it("Testar com duas unidades mostra a lista pelo nome e o salvar grava a escolhida", async () => {
      const user = userEvent.setup()
      const { cliente, puts } = apiFalsa(
        { corpo: { ...VAZIA, chave_configurada: true } },
        {
          testar: () => ({
            corpo: { ok: true, mensagem: "Conexão ok.", codigo: null, unidades: DUAS, unidade_salva_presente: null },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Testar conexão" }))
      const lista = await screen.findByRole("combobox", { name: "Unidade do ERP" })
      expect(screen.queryByRole("spinbutton", { name: "Unidade do ERP" })).not.toBeInTheDocument()
      await user.click(lista)
      expect(await screen.findByRole("option", { name: "Loja Centro (1252)" })).toBeInTheDocument()
      await user.click(screen.getByRole("option", { name: "Loja Shopping (1300)" }))
      await user.click(screen.getByRole("button", { name: "Salvar" }))
      await waitFor(() => expect(puts).toHaveLength(1))
      expect(puts[0]).toMatchObject({ system_unit_id: 1300 })
    })

    it("Testar com uma unidade só já vem com ela escolhida e o salvar grava o id", async () => {
      const user = userEvent.setup()
      const { cliente, puts } = apiFalsa(
        { corpo: { ...VAZIA, chave_configurada: true } },
        {
          testar: () => ({
            corpo: { ok: true, mensagem: "Conexão ok.", codigo: null, unidades: [DUAS[0]], unidade_salva_presente: null },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Testar conexão" }))
      expect(await screen.findByRole("combobox", { name: "Unidade do ERP" })).toHaveTextContent("Loja Centro")
      await user.click(screen.getByRole("button", { name: "Salvar" }))
      await waitFor(() => expect(puts).toHaveLength(1))
      expect(puts[0]).toMatchObject({ system_unit_id: 1252 })
    })

    it("Testar mantém a unidade já salva quando ela está na lista", async () => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: { ...SAIDA, system_unit_id: 1300 } },
        {
          testar: () => ({
            corpo: { ok: true, mensagem: "Conexão ok.", codigo: null, unidades: DUAS, unidade_salva_presente: true },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Testar conexão" }))
      expect(await screen.findByRole("combobox", { name: "Unidade do ERP" })).toHaveTextContent("Loja Shopping")
    })

    it.each([
      ["chave_recusada", [], /Gere uma nova chave e cole aqui/],
      ["sem_unidades", [], /não tem nenhuma loja liberada/],
      ["erp_indisponivel", [], /Não foi possível falar com o Mercado Phone agora/],
      ["unidade_ausente", DUAS, /A loja escolhida não está nesta chave/],
    ])("o código %s vira uma mensagem curta", async (codigo, unidades, texto) => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: SAIDA },
        {
          testar: () => ({
            corpo: { ok: false, mensagem: "mensagem crua do servidor", codigo, unidades, unidade_salva_presente: false },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Testar conexão" }))
      expect(await screen.findByRole("alert")).toHaveTextContent(texto)
      expect(screen.queryByText("mensagem crua do servidor")).not.toBeInTheDocument()
    })

    it("unidade_ausente limpa a escolha para o dono escolher de novo", async () => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa(
        { corpo: SAIDA },
        {
          testar: () => ({
            corpo: { ok: false, mensagem: "x", codigo: "unidade_ausente", unidades: DUAS, unidade_salva_presente: false },
          }),
        },
      )
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await screen.findByLabelText("Unidade do ERP")
      await user.click(screen.getByRole("button", { name: "Testar conexão" }))
      const lista = await screen.findByRole("combobox", { name: "Unidade do ERP" })
      expect(lista).not.toHaveTextContent("Loja")
    })

    it("último status chave_recusada mostra o selo Chave recusada e pede uma chave nova", async () => {
      const { cliente } = apiFalsa({
        corpo: { ...SAIDA, ultima_sincronizacao_em: "2026-12-10T15:30:00Z", ultimo_status: "chave_recusada" },
      })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      expect(await screen.findByText("Chave recusada")).toBeInTheDocument()
      expect(screen.getByText("Chave recusada").closest("[data-slot='selo']")).toHaveAttribute("data-tom", "perigo")
      expect(screen.getByText("Gere uma nova chave e cole aqui")).toBeInTheDocument()
    })

    it("trocar a chave recusada tira o aviso", async () => {
      const user = userEvent.setup()
      const { cliente } = apiFalsa({ corpo: { ...SAIDA, ultimo_status: "chave_recusada" } })
      render(<ErpConfig cliente={cliente} lojaId={LOJA} />)
      await user.click(await screen.findByRole("button", { name: "Trocar chave" }))
      await user.type(screen.getByLabelText("Chave do Mercado Phone"), "mpk_nova12345")
      await user.click(screen.getByRole("button", { name: "Salvar chave" }))
      await screen.findByText("Chave configurada")
      expect(screen.queryByText("Gere uma nova chave e cole aqui")).not.toBeInTheDocument()
    })
  })
})
