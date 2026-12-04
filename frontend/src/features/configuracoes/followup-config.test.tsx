import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { FollowupConfig } from "./followup-config"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const ROTA = `/lojas/${LOJA}/config/followup`
const ROTA_PERFIL = `/lojas/${LOJA}/config/perfil`

const PERFIL = {
  nome_exibicao: "Loja Teste",
  tom_de_voz: "simpático",
  endereco: "Rua A, 1",
  horarios: { "Segunda a sexta": "9h às 18h" },
  whatsapp_contato: "5511999990000",
  responder_em_audio: true,
  garantia: "90 dias",
  entrega_motoboy: false,
  entrega_observacao: null,
  nome_atendente: null,
  papel_atendente: null,
  comandos_cliente_ativos: true,
  programa_indicacao: null,
}

const CORPO = {
  ligado: false,
  horas_por_etapa: { interesse_qualificado: 2, interesse_identificado: 24 },
  max_tentativas: 2,
  intervalo_horas: 24,
  hora_inicio: "09:00",
  hora_fim: "18:00",
  max_dias_parado: 7,
  textos_etapas: null,
  recontato_antecedencia_dias: 2,
  retorno_ia_minutos: 5,
}

type Resposta = { status?: number; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function apiFalsa(
  get: Resposta,
  put?: (corpo: unknown) => Resposta,
  perfil: Resposta = { corpo: PERFIL },
  putPerfil?: (corpo: unknown) => Resposta,
) {
  const puts: unknown[] = []
  const putsPerfil: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    if (pathname === ROTA_PERFIL) {
      if (req.method === "GET") return json(perfil.corpo, perfil.status ?? 200)
      const corpo = await req.json()
      putsPerfil.push(corpo)
      const r: Resposta = putPerfil ? putPerfil(corpo) : { corpo }
      return json(r.corpo, r.status ?? 200)
    }
    if (pathname !== ROTA) return json({ erros: [{ caminho: "rota", mensagem: "sem rota" }] }, 404)
    if (req.method === "GET") return json(get.corpo, get.status ?? 200)
    const corpo = await req.json()
    puts.push(corpo)
    const r: Resposta = put ? put(corpo) : { corpo }
    return json(r.corpo, r.status ?? 200)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), puts, putsPerfil }
}

describe("FollowupConfig", () => {
  it("carrega a configuração da loja e mostra os campos", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Máximo de tentativas")).toHaveValue(2)
    expect(screen.getByLabelText("Interesse qualificado (horas)")).toHaveValue(2)
    expect(screen.getByLabelText("Interesse identificado (horas)")).toHaveValue(24)
    expect(screen.getByLabelText("Novo contato (horas)")).toHaveValue(null)
    expect(screen.getByLabelText("Início do horário comercial")).toHaveValue("09:00")
    expect(screen.getByLabelText("Fim do horário comercial")).toHaveValue("18:00")
  })

  it("salva as alterações com PUT no formato da API", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "3")
    const qualificado = screen.getByLabelText("Interesse qualificado (horas)")
    await user.clear(qualificado)
    await user.type(qualificado, "4")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({
      ...CORPO,
      max_tentativas: 3,
      horas_por_etapa: { interesse_qualificado: 4, interesse_identificado: 24 },
    })
  })

  it("não envia e mostra o erro quando o formulário é inválido", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "9")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/entre 1 e 5/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro por campo devolvido pela API", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "intervalo_horas", mensagem: "deve ser >= 1" }] },
    }))
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Máximo de tentativas")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("deve ser >= 1")).toBeInTheDocument()
  })

  it("avisa quando não consegue carregar", async () => {
    const { cliente } = apiFalsa({ status: 500, corpo: { erros: [] } })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
  })

  it("liga o follow-up pelo seletor", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByRole("combobox", { name: "Follow-up automático" }))
    await user.click(await screen.findByRole("option", { name: "Ligado" }))
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect((puts[0] as { ligado: boolean }).ligado).toBe(true)
  })

  it("mostra a sequência do método e a antecedência do recontato", async () => {
    const { cliente } = apiFalsa({
      corpo: { ...CORPO, textos_etapas: { encerramento: "Fico à disposição." }, recontato_antecedencia_dias: 4 },
    })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Avisar do recontato com antecedência (dias)")).toHaveValue(4)
    expect(screen.getByLabelText("Reabordagem (1ª tentativa)")).toHaveValue("")
    expect(screen.getByLabelText("Preocupação (2ª tentativa)")).toHaveValue("")
    expect(screen.getByLabelText("Encerramento (última tentativa)")).toHaveValue("Fico à disposição.")
  })

  it("salva os textos da sequência e a antecedência no PUT", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await user.type(await screen.findByLabelText("Reabordagem (1ª tentativa)"), "Oi! Tudo bem?")
    const antecedencia = screen.getByLabelText("Avisar do recontato com antecedência (dias)")
    await user.clear(antecedencia)
    await user.type(antecedencia, "5")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({
      ...CORPO,
      textos_etapas: { reabordagem: "Oi! Tudo bem?" },
      recontato_antecedencia_dias: 5,
    })
  })

  it("não envia com antecedência fora de 0 a 30", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const antecedencia = await screen.findByLabelText("Avisar do recontato com antecedência (dias)")
    await user.clear(antecedencia)
    await user.type(antecedencia, "45")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/entre 0 e 30/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro da API no texto de uma etapa", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "textos_etapas.encerramento", mensagem: "no máximo 500 caracteres" }] },
    }))
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await user.type(await screen.findByLabelText("Encerramento (última tentativa)"), "x")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("no máximo 500 caracteres")).toBeInTheDocument()
  })
})

const PRAZO = "Se o vendedor não responder, a IA volta a atender depois de (minutos)"

describe("Prazo para a IA voltar a atender", () => {
  it("mostra o prazo da loja e a caixa desmarcada", async () => {
    const { cliente } = apiFalsa({ corpo: { ...CORPO, retorno_ia_minutos: 10 } })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText(PRAZO)).toHaveValue(10)
    expect(screen.getByLabelText("A IA nunca volta sozinha")).not.toBeChecked()
  })

  it("explica que o prazo conta da mensagem do cliente sem resposta", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText(PRAZO)
    expect(
      screen.getByText(
        "De 2 a 60 minutos, contados da primeira mensagem do cliente que ficou sem resposta do vendedor.",
      ),
    ).toBeInTheDocument()
  })

  it("salva o prazo alterado no PUT", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO)
    await user.clear(prazo)
    await user.type(prazo, "15")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({ ...CORPO, retorno_ia_minutos: 15 })
  })

  it("marcar 'A IA nunca volta sozinha' desabilita o campo e salva null", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO)
    await user.click(screen.getByLabelText("A IA nunca volta sozinha"))
    expect(prazo).toBeDisabled()
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect((puts[0] as { retorno_ia_minutos: unknown }).retorno_ia_minutos).toBeNull()
  })

  it("ao recarregar com null, a caixa vem marcada e o campo desabilitado", async () => {
    const { cliente } = apiFalsa({ corpo: { ...CORPO, retorno_ia_minutos: null } })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("A IA nunca volta sozinha")).toBeChecked()
    expect(screen.getByLabelText(PRAZO)).toBeDisabled()
  })

  it("desmarcar a caixa reabilita o campo", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: { ...CORPO, retorno_ia_minutos: null } })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByLabelText("A IA nunca volta sozinha"))
    expect(screen.getByLabelText(PRAZO)).toBeEnabled()
  })

  it("com 70 digitado, mostra o erro no campo e não envia", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO)
    await user.clear(prazo)
    await user.type(prazo, "70")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/entre 2 e 60/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro por campo devolvido pela API", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "retorno_ia_minutos", mensagem: "deve estar entre 2 e 60" }] },
    }))
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText(PRAZO)
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("deve estar entre 2 e 60")).toBeInTheDocument()
  })
})

describe("Programa de indicação", () => {
  it("carrega o texto da loja e salva só esse campo, mantendo o resto do perfil", async () => {
    const user = userEvent.setup()
    const { cliente, putsPerfil } = apiFalsa(
      { corpo: CORPO },
      undefined,
      { corpo: { ...PERFIL, programa_indicacao: "Indique e ganhe uma capinha." } },
    )
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const campo = await screen.findByLabelText("Programa de indicação")
    expect(campo).toHaveValue("Indique e ganhe uma capinha.")
    await user.clear(campo)
    await user.type(campo, "Indique um amigo e ganhe um brinde.")
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    await waitFor(() => expect(putsPerfil).toHaveLength(1))
    expect(putsPerfil[0]).toEqual({ ...PERFIL, programa_indicacao: "Indique um amigo e ganhe um brinde." })
  })

  it("texto vazio desliga o programa (envia null)", async () => {
    const user = userEvent.setup()
    const { cliente, putsPerfil } = apiFalsa(
      { corpo: CORPO },
      undefined,
      { corpo: { ...PERFIL, programa_indicacao: "Indique e ganhe." } },
    )
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await user.clear(await screen.findByLabelText("Programa de indicação"))
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    await waitFor(() => expect(putsPerfil).toHaveLength(1))
    expect((putsPerfil[0] as { programa_indicacao: unknown }).programa_indicacao).toBeNull()
  })

  it("não deixa salvar com mais de 500 caracteres", async () => {
    const user = userEvent.setup()
    const { cliente, putsPerfil } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    const campo = await screen.findByLabelText("Programa de indicação")
    await user.click(campo)
    await user.paste("x".repeat(501))
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    expect(await screen.findByText(/máximo 500/)).toBeInTheDocument()
    expect(putsPerfil).toHaveLength(0)
  })

  it("mostra o erro da API no campo", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, undefined, { corpo: PERFIL }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "programa_indicacao", mensagem: "texto inválido" }] },
    }))
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await user.type(await screen.findByLabelText("Programa de indicação"), "Indique")
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    expect(await screen.findByText("texto inválido")).toBeInTheDocument()
  })

  it("falha ao carregar o perfil não derruba o formulário de follow-up", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO }, undefined, { status: 500, corpo: { erros: [] } })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Máximo de tentativas")).toBeInTheDocument()
    expect(await screen.findByText(/Não foi possível carregar o programa de indicação/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Salvar indicação" })).not.toBeInTheDocument()
  })
})
