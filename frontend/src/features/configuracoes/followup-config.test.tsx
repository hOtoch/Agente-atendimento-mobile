import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { Toaster, toast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { criarCliente } from "@/lib/api"
import { violacoesDeTexto } from "@/test/textos-curtos"

import { FollowupConfig, FollowupPainel } from "./followup-config"
import { IndicacaoPainel } from "./followup-indicacao"
import { RetornoPainel } from "./followup-retorno"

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
  retorno_apos_fala_vendedor: true,
  retorno_cliente_calado: true,
  retorno_calado_minutos: 15,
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

// O sonner guarda os avisos ativos e repete no próximo Toaster: fecha os do teste anterior.
afterEach(() => toast.fechar())

/** Os três painéis de Atendimento lado a lado (na tela cada um abre sozinho no seu painel). */
function Todos(props: { cliente: Cliente; lojaId: string; onSalvo?: () => void }) {
  return (
    <>
      <FollowupPainel {...props} />
      <RetornoPainel {...props} />
      <IndicacaoPainel {...props} />
    </>
  )
}

describe("FollowupPainel", () => {
  it("carrega a configuração da loja e mostra os campos", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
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
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "3")
    const qualificado = screen.getByLabelText("Interesse qualificado (horas)")
    await user.clear(qualificado)
    await user.type(qualificado, "4")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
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
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "9")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
    expect(await screen.findByText(/entre 1 e 5/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro por campo devolvido pela API", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "intervalo_horas", mensagem: "deve ser >= 1" }] },
    }))
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Máximo de tentativas")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
    expect(await screen.findByText("deve ser >= 1")).toBeInTheDocument()
  })

  it("avisa quando não consegue carregar", async () => {
    const { cliente } = apiFalsa({ status: 500, corpo: { erros: [] } })
    render(<FollowupPainel cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
  })

  it("mostra interruptor, sequência e etiquetas, sem título nem linha de apoio; os ajustes ficam fechados", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const chave = await screen.findByRole("switch", { name: "Follow-up automático" })
    expect(chave).not.toBeChecked()
    expect(screen.queryByRole("heading", { name: "Follow-up automático" })).not.toBeInTheDocument()
    expect(screen.queryByText("A IA chama de volta quem parou de responder.")).not.toBeInTheDocument()
    const sequencia = screen.getByRole("list", { name: /sequência/i })
    expect(within(sequencia).getAllByRole("listitem").map((i) => i.textContent)).toEqual([
      "1Reabordagem",
      "2Preocupação",
      "3Encerramento",
    ])
    expect(sequencia).toHaveAttribute("data-apagada", "true")
    for (const etiqueta of ["Horário comercial", "Sem valores", "Só clientes com a IA"]) {
      expect(screen.getByText(etiqueta)).toBeInTheDocument()
    }
    expect(screen.getByText("Ajustar detalhes").closest("details")!.open).toBe(false)
    expect(screen.queryByText(/lead/i)).not.toBeInTheDocument()
  })

  it("ligar chama onSalvo", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<FollowupPainel cliente={cliente} lojaId={LOJA} onSalvo={onSalvo} />)
    await user.click(await screen.findByRole("switch", { name: "Follow-up automático" }))
    await waitFor(() => expect(onSalvo).toHaveBeenCalledTimes(1))
  })

  it("não chama onSalvo quando a validação local barra o salvamento", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<FollowupPainel cliente={cliente} lojaId={LOJA} onSalvo={onSalvo} />)
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "9")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
    expect(await screen.findByText(/entre 1 e 5/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
    expect(onSalvo).not.toHaveBeenCalled()
  })

  it("ligar salva só o interruptor sobre o que está salvo e avisa", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(
      <>
        <Toaster />
        <Todos cliente={cliente} lojaId={LOJA} />
      </>,
    )
    // Edição pendente nos detalhes: não pode ir junto.
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "4")
    await user.click(screen.getByRole("switch", { name: "Follow-up automático" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({ ...CORPO, ligado: true })
    expect(await screen.findByText("Follow-up ligado")).toBeInTheDocument()
    expect(screen.getByRole("switch", { name: "Follow-up automático" })).toBeChecked()
    expect(screen.getByLabelText("Máximo de tentativas")).toHaveValue(4)
  })

  it("desligar salva ligado false e avisa", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: { ...CORPO, ligado: true } })
    render(
      <>
        <Toaster />
        <Todos cliente={cliente} lojaId={LOJA} />
      </>,
    )
    await user.click(await screen.findByRole("switch", { name: "Follow-up automático" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect((puts[0] as { ligado: boolean }).ligado).toBe(false)
    expect(await screen.findByText("Follow-up desligado")).toBeInTheDocument()
  })

  it("ligar sem nenhum prazo não salva, o interruptor volta e os detalhes abrem com o erro", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: { ...CORPO, horas_por_etapa: {} } })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const chave = await screen.findByRole("switch", { name: "Follow-up automático" })
    await user.click(chave)
    expect(await screen.findByText(/ao menos uma etapa/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
    expect(chave).not.toBeChecked()
    expect(screen.getByText("Ajustar detalhes").closest("details")!.open).toBe(true)
  })

  it("erro da API em campo de dentro dos detalhes abre o bloco", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "intervalo_horas", mensagem: "deve ser >= 1" }] },
    }))
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Máximo de tentativas")
    expect(screen.getByText("Ajustar detalhes").closest("details")!.open).toBe(false)
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
    expect(await screen.findByText("deve ser >= 1")).toBeInTheDocument()
    expect(screen.getByText("Ajustar detalhes").closest("details")!.open).toBe(true)
  })

  it("mostra a sequência do método e a antecedência do recontato", async () => {
    const { cliente } = apiFalsa({
      corpo: { ...CORPO, textos_etapas: { encerramento: "Fico à disposição." }, recontato_antecedencia_dias: 4 },
    })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Avisar do recontato com antecedência (dias)")).toHaveValue(4)
    expect(screen.getByLabelText("Reabordagem (1ª tentativa)")).toHaveValue("")
    expect(screen.getByLabelText("Preocupação (2ª tentativa)")).toHaveValue("")
    expect(screen.getByLabelText("Encerramento (última tentativa)")).toHaveValue("Fico à disposição.")
  })

  it("salva os textos da sequência e a antecedência no PUT", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.type(await screen.findByLabelText("Reabordagem (1ª tentativa)"), "Oi! Tudo bem?")
    const antecedencia = screen.getByLabelText("Avisar do recontato com antecedência (dias)")
    await user.clear(antecedencia)
    await user.type(antecedencia, "5")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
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
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const antecedencia = await screen.findByLabelText("Avisar do recontato com antecedência (dias)")
    await user.clear(antecedencia)
    await user.type(antecedencia, "45")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
    expect(await screen.findByText(/entre 0 e 30/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro da API no texto de uma etapa", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "textos_etapas.encerramento", mensagem: "no máximo 500 caracteres" }] },
    }))
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.type(await screen.findByLabelText("Encerramento (última tentativa)"), "x")
    await user.click(screen.getByRole("button", { name: "Salvar detalhes" }))
    expect(await screen.findByText("no máximo 500 caracteres")).toBeInTheDocument()
  })
})

const PRAZO = "A IA volta a atender depois de (minutos)"

describe("Se o vendedor não responder", () => {
  it("mostra o prazo da loja e a caixa desmarcada", async () => {
    const { cliente } = apiFalsa({ corpo: { ...CORPO, retorno_ia_minutos: 10 } })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText(PRAZO)).toHaveValue(10)
    expect(screen.getByLabelText("A IA nunca volta sozinha")).not.toBeChecked()
  })

  it("é um painel sem título nem linha de apoio; a dica do campo e o ? do campo ficam", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText(PRAZO)
    expect(screen.queryByRole("heading", { name: "Se o vendedor não responder" })).not.toBeInTheDocument()
    expect(screen.queryByText("A IA volta a atender depois de um tempo.")).not.toBeInTheDocument()
    expect(screen.getByText("De 2 a 60 minutos.")).toBeInTheDocument()
    const longa = /contados da primeira mensagem do cliente que ficou sem resposta do vendedor/
    expect(screen.queryByText(longa)).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: `Ajuda: ${PRAZO}` }))
    expect(screen.getByText(longa)).toBeInTheDocument()
  })

  it("salvar o retorno chama onSalvo", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<RetornoPainel cliente={cliente} lojaId={LOJA} onSalvo={onSalvo} />)
    await user.click(await screen.findByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(onSalvo).toHaveBeenCalledTimes(1))
  })

  it("salvar o retorno não leva edições pendentes dos detalhes", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const tentativas = await screen.findByLabelText("Máximo de tentativas")
    await user.clear(tentativas)
    await user.type(tentativas, "4")
    const prazo = screen.getByLabelText(PRAZO)
    await user.clear(prazo)
    await user.type(prazo, "20")
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({ ...CORPO, retorno_ia_minutos: 20 })
  })

  it("salva o prazo alterado no PUT", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO)
    await user.clear(prazo)
    await user.type(prazo, "15")
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({ ...CORPO, retorno_ia_minutos: 15 })
  })

  it("marcar 'A IA nunca volta sozinha' desabilita o campo e salva null", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO)
    await user.click(screen.getByLabelText("A IA nunca volta sozinha"))
    expect(prazo).toBeDisabled()
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect((puts[0] as { retorno_ia_minutos: unknown }).retorno_ia_minutos).toBeNull()
  })

  it("ao recarregar com null, a caixa vem marcada e o campo desabilitado", async () => {
    const { cliente } = apiFalsa({ corpo: { ...CORPO, retorno_ia_minutos: null } })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("A IA nunca volta sozinha")).toBeChecked()
    expect(screen.getByLabelText(PRAZO)).toBeDisabled()
  })

  it("desmarcar a caixa reabilita o campo", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: { ...CORPO, retorno_ia_minutos: null } })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByLabelText("A IA nunca volta sozinha"))
    expect(screen.getByLabelText(PRAZO)).toBeEnabled()
  })

  it("com 70 digitado, mostra o erro no campo e não envia", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO)
    await user.clear(prazo)
    await user.type(prazo, "70")
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    expect(await screen.findByText(/entre 2 e 60/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("mostra o erro por campo devolvido pela API", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "retorno_ia_minutos", mensagem: "deve estar entre 2 e 60" }] },
    }))
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText(PRAZO)
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    expect(await screen.findByText("deve estar entre 2 e 60")).toBeInTheDocument()
  })
})

const OPCAO_A = "A IA volta mesmo que o vendedor já tenha falado"
const OPCAO_B = "A IA retoma se o cliente ficou esperando calado"
const PRAZO_B = "A IA retoma depois de (minutos)"

describe("Opções do retorno da IA", () => {
  it("vêm ligadas por padrão, com o prazo de B em 15 minutos e a regra de B explicada", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText(OPCAO_A)).toBeChecked()
    expect(screen.getByLabelText(OPCAO_B)).toBeChecked()
    expect(screen.getByLabelText(PRAZO_B)).toHaveValue(15)
    expect(screen.getByText(/Só retoma no horário da loja, uma vez por transferência/)).toBeInTheDocument()
  })

  it("mostram o que a loja salvou", async () => {
    const { cliente } = apiFalsa({
      corpo: { ...CORPO, retorno_apos_fala_vendedor: false, retorno_cliente_calado: false, retorno_calado_minutos: 40 },
    })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText(OPCAO_A)).not.toBeChecked()
    expect(screen.getByLabelText(OPCAO_B)).not.toBeChecked()
    expect(screen.getByLabelText(PRAZO_B)).toHaveValue(40)
    expect(screen.getByLabelText(PRAZO_B)).toBeDisabled()
  })

  it("salvar envia os três campos novos", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByLabelText(OPCAO_A))
    const prazo = screen.getByLabelText(PRAZO_B)
    await user.clear(prazo)
    await user.type(prazo, "30")
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toEqual({
      ...CORPO,
      retorno_apos_fala_vendedor: false,
      retorno_cliente_calado: true,
      retorno_calado_minutos: 30,
    })
  })

  it("desligar B desabilita o prazo de B", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByLabelText(OPCAO_B))
    expect(screen.getByLabelText(PRAZO_B)).toBeDisabled()
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toMatchObject({ retorno_cliente_calado: false, retorno_calado_minutos: 15 })
  })

  it.each(["4", "121"])("prazo de B em %s mostra o erro e não salva", async (valor) => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const prazo = await screen.findByLabelText(PRAZO_B)
    await user.clear(prazo)
    await user.type(prazo, valor)
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    expect(await screen.findByText(/entre 5 e 120/)).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it("com 'a IA nunca volta sozinha', as opções ficam inativas, com a explicação", async () => {
    const user = userEvent.setup()
    const { cliente, puts } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByLabelText("A IA nunca volta sozinha"))
    expect(screen.getByLabelText(OPCAO_A)).toBeDisabled()
    expect(screen.getByLabelText(OPCAO_B)).toBeDisabled()
    expect(screen.getByLabelText(PRAZO_B)).toBeDisabled()
    expect(screen.getByText(/Com “nunca volta” marcada, as opções ficam inativas/)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Salvar retorno" }))
    await waitFor(() => expect(puts).toHaveLength(1))
    expect(puts[0]).toMatchObject({
      retorno_ia_minutos: null,
      retorno_apos_fala_vendedor: true,
      retorno_cliente_calado: true,
    })
    await user.click(screen.getByLabelText("A IA nunca volta sozinha"))
    expect(screen.getByLabelText(OPCAO_A)).toBeEnabled()
    expect(screen.getByLabelText(OPCAO_B)).toBeEnabled()
  })

  it("mostra o erro por campo do prazo de B devolvido pela API", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO }, () => ({
      status: 422,
      corpo: { erros: [{ caminho: "retorno_calado_minutos", mensagem: "deve estar entre 5 e 120" }] },
    }))
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.click(await screen.findByRole("button", { name: "Salvar retorno" }))
    expect(await screen.findByText("deve estar entre 5 e 120")).toBeInTheDocument()
  })
})

describe("Programa de indicação", () => {
  it("é um painel sem título nem etiqueta de estado (o estado fica no bloco)", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await screen.findByLabelText("Texto do programa")
    expect(screen.queryByRole("heading", { name: "Programa de indicação" })).not.toBeInTheDocument()
    expect(screen.queryByText("Texto que a IA oferece a quem não vai comprar agora.")).not.toBeInTheDocument()
    expect(screen.getByText("Ex.: Indique um amigo e ganhe uma capinha.")).toBeInTheDocument()
  })

  it("salvar chama onSalvo", async () => {
    const user = userEvent.setup()
    const onSalvo = vi.fn()
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<IndicacaoPainel cliente={cliente} lojaId={LOJA} onSalvo={onSalvo} />)
    await user.type(await screen.findByLabelText("Texto do programa"), "Indique e ganhe.")
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    await waitFor(() => expect(onSalvo).toHaveBeenCalledTimes(1))
  })

  it("carrega o texto da loja e salva só esse campo, mantendo o resto do perfil", async () => {
    const user = userEvent.setup()
    const { cliente, putsPerfil } = apiFalsa(
      { corpo: CORPO },
      undefined,
      { corpo: { ...PERFIL, programa_indicacao: "Indique e ganhe uma capinha." } },
    )
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const campo = await screen.findByLabelText("Texto do programa")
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
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.clear(await screen.findByLabelText("Texto do programa"))
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    await waitFor(() => expect(putsPerfil).toHaveLength(1))
    expect((putsPerfil[0] as { programa_indicacao: unknown }).programa_indicacao).toBeNull()
  })

  it("não deixa salvar com mais de 500 caracteres", async () => {
    const user = userEvent.setup()
    const { cliente, putsPerfil } = apiFalsa({ corpo: CORPO })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    const campo = await screen.findByLabelText("Texto do programa")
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
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    await user.type(await screen.findByLabelText("Texto do programa"), "Indique")
    await user.click(screen.getByRole("button", { name: "Salvar indicação" }))
    expect(await screen.findByText("texto inválido")).toBeInTheDocument()
  })

  it("falha ao carregar o perfil não derruba o formulário de follow-up", async () => {
    const { cliente } = apiFalsa({ corpo: CORPO }, undefined, { status: 500, corpo: { erros: [] } })
    render(<Todos cliente={cliente} lojaId={LOJA} />)
    expect(await screen.findByLabelText("Máximo de tentativas")).toBeInTheDocument()
    expect(await screen.findByText(/Não foi possível carregar o programa de indicação/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Salvar indicação" })).not.toBeInTheDocument()
  })
})

describe("cartões antigos (até a página de Ajustes trocar)", () => {
  it("Follow-up, retorno e indicação seguem com título, linha de apoio e ? ", async () => {
    const user = userEvent.setup()
    const { cliente } = apiFalsa({ corpo: CORPO })
    render(<FollowupConfig cliente={cliente} lojaId={LOJA} />)
    await screen.findByRole("switch", { name: "Follow-up automático" })
    for (const titulo of ["Follow-up automático", "Se o vendedor não responder", "Programa de indicação"]) {
      expect(screen.getByRole("heading", { name: titulo })).toBeInTheDocument()
    }
    expect(screen.getByText("A IA chama de volta quem parou de responder.")).toBeInTheDocument()
    expect(screen.queryByText(/encerramento que deixa a porta aberta/)).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Ajuda: Follow-up automático" }))
    expect(screen.getByText(/encerramento que deixa a porta aberta/)).toBeInTheDocument()
    expect(screen.getByText(/Clientes com o vendedor não recebem follow-up da IA/)).toBeInTheDocument()
  })
})

describe("textos do follow-up", () => {
  it("nenhum texto à vista passa de 60 caracteres, tem mais de uma frase, ';' ou 'lead'", () => {
    const meus = violacoesDeTexto("features/configuracoes").filter((v) =>
      /(^|\/)(followup[^/]*\.tsx|use-config-followup\.tsx?)$/.test(v.arquivo),
    )
    expect(meus).toEqual([])
  })
})
