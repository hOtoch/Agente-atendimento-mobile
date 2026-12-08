import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { versao } from "@/features/perfil-atendimento/testes"

import { AbaAtendimento } from "./aba-atendimento"
import { AbaNegocio } from "./aba-negocio"
import { AdiarReuniao } from "./adiar-reuniao"
import { ESTADO, LOJA, apiFalsa, estadoFalso, type Rotas } from "./api-falsa"
import { FotosEstoque } from "./fotos-estoque"
import { GRADE_ESTOQUE, GRADE_MAPEAMENTO, GRADE_TAXAS, GRADE_TROCA, GRADE_VENDEDORES } from "./grades"
import { ImportarVendedoresErp } from "./importar-vendedores-erp"
import { PassoGrade } from "./passo-grade"
import { PassoPagamento } from "./passo-pagamento"
import { PassoPerfil } from "./passo-perfil"
import { PassoPreco } from "./passo-preco"
import { PassoWhatsapp } from "./passo-whatsapp"
import { RevisaoEnvio } from "./revisao-envio"

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => true,
}))
vi.mock("@/lib/sessao/sessao", () => ({ useSessao: () => ({ recarregarIdentidade: async () => {} }) }))

/**
 * PRD 019: nenhum cartão do onboarding mostra mais de uma frase de apoio sem clicar no "?".
 * Apoio = dica, descrição do cartão e qualquer parágrafo de texto (erros e avisos de falha ficam de fora:
 * são resposta a uma ação, não explicação). Texto que saiu da tela tem de estar na ajuda do cartão.
 */

/** Frases de um texto: terminam em ponto, interrogação ou exclamação seguidos de espaço ou do fim. "Ex.:" não conta. */
function frases(texto: string): number {
  return texto
    .split(/[.!?…]+(?=\s|$)/)
    .filter((trecho) => /\p{L}{2}/u.test(trecho)).length
}

function textoDeApoio(el: Element): string {
  return (el.textContent ?? "").trim()
}

const SELETOR_APOIO = "p, [data-slot=card-description], span.text-muted-foreground"

function apoioVisivel(raiz: ParentNode): Element[] {
  return [...raiz.querySelectorAll(SELETOR_APOIO)].filter(
    (el) => !el.closest("[role=alert], [data-slot=ajuda-texto], .text-danger") && textoDeApoio(el) !== "",
  )
}

function conferirUmaFrasePorCartao(container: HTMLElement) {
  const problemas: string[] = []
  for (const el of apoioVisivel(container)) {
    if (frases(textoDeApoio(el)) > 1) problemas.push(`mais de uma frase: "${textoDeApoio(el)}"`)
  }
  for (const cartao of container.querySelectorAll("[data-slot=cartao-pergunta]")) {
    const titulo = cartao.querySelector("h3")?.textContent ?? "(sem título)"
    const total = apoioVisivel(cartao).reduce((soma, el) => soma + frases(textoDeApoio(el)), 0)
    if (total > 1) problemas.push(`cartão "${titulo}" tem ${total} frases de apoio visíveis`)
  }
  expect(problemas).toEqual([])
}

const PERFIL = {
  nome_exibicao: "Loja Centro",
  tom_de_voz: "",
  endereco: "",
  horarios: {},
  whatsapp_contato: "",
  responder_em_audio: true,
  entrega_motoboy: false,
  comandos_cliente_ativos: true,
}

const ROTAS: Rotas = {
  [`GET /lojas/${LOJA}/config/perfil`]: { corpo: PERFIL },
  [`GET /lojas/${LOJA}/config/pagamento`]: {
    corpo: {
      aceita_pix: true,
      aceita_debito: true,
      aceita_credito: true,
      aceita_entrada_mais_credito: false,
      chave_pix_tipo: null,
      chave_pix: null,
      chave_pix_favorecido: null,
      moedas: [],
    },
  },
  [`GET /lojas/${LOJA}/config/vendedores`]: { corpo: { vendedores: [] } },
  [`GET /lojas/${LOJA}/config/taxas`]: { corpo: { taxas: [] } },
  [`GET /lojas/${LOJA}/config/troca`]: { corpo: { tabela_troca: [] } },
  [`GET /lojas/${LOJA}/config/estoque`]: { corpo: { estoque: [] } },
  [`GET /lojas/${LOJA}/config/mapeamento-sku`]: { corpo: { mapeamento_sku: [] } },
  [`GET /lojas/${LOJA}/estoque/fotos`]: { corpo: { fotos: [] } },
  [`GET /lojas/${LOJA}/whatsapp/status`]: { corpo: { status: "conectado" } },
  [`POST /lojas/${LOJA}/vendedores/importar-erp`]: {
    corpo: { criados: 2, atualizados: 0, desativados: 0, sem_alteracao: 0 },
  },
  [`PUT ${ESTADO}/adiadas`]: { corpo: estadoFalso() },
  [`GET /lojas/${LOJA}/config/preco`]: {
    corpo: {
      max_parcelas: 12,
      repassa_taxa: true,
      desconto_pix_tipo: "nenhum",
      desconto_pix_valor: null,
      aceita_entrada_mais_cartao: true,
      desconto_teto: "100.00",
      desconto_degrau: "50.00",
      oportunidade_ativa: false,
      oportunidade_dias_minimos: 0,
      oportunidade_valor: "0.00",
      oportunidade_conta_no_teto: false,
    },
  },
  [`POST /lojas/${LOJA}/config/preco/exemplo`]: {
    corpo: {
      preco: "3000.00",
      pix: "3000.00",
      debito: "3000.00",
      parcela_maxima: { parcelas: 12, valor_parcela: "250.00" },
      sem_juros: null,
      depende_de_taxas: false,
    },
  },
}

type Etapa = {
  nome: string
  /** Monta a etapa e espera ela carregar; devolve o container. */
  montar: () => Promise<HTMLElement>
}

const noGrade = (definicao: Parameters<typeof PassoGrade>[0]["definicao"], rotuloGrade: string) => async () => {
  const { cliente } = apiFalsa(ROTAS)
  const { container } = render(
    <PassoGrade definicao={definicao} cliente={cliente} lojaId={LOJA} aoSalvar={() => {}} />,
  )
  await screen.findByRole("table", { name: rotuloGrade })
  return container
}

/** Todas as etapas do onboarding (Atendimento reusa o formulário de Configurações, que segue a mesma regra). */
const ETAPAS: Etapa[] = [
  {
    nome: "Dados da loja",
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(<PassoPerfil cliente={cliente} lojaId={LOJA} aoSalvar={() => {}} />)
      await screen.findByRole("textbox", { name: "Nome da loja" })
      return container
    },
  },
  {
    nome: "Pagamento",
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(<PassoPagamento cliente={cliente} lojaId={LOJA} aoSalvar={() => {}} />)
      await screen.findAllByRole("group", { name: "Formas aceitas" })
      return container
    },
  },
  {
    nome: "Vendedores (grade e importar do ERP)",
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(
        <PassoGrade
          definicao={GRADE_VENDEDORES}
          cliente={cliente}
          lojaId={LOJA}
          aoSalvar={() => {}}
          mostrarSoma
          acoes={(recarregar) => <ImportarVendedoresErp cliente={cliente} lojaId={LOJA} aoImportar={recarregar} />}
        />,
      )
      await screen.findByRole("table", { name: "Vendedores" })
      await userEvent.click(screen.getByRole("button", { name: "Importar do ERP" }))
      await screen.findByRole("status")
      return container
    },
  },
  { nome: "Taxas (grade)", montar: noGrade(GRADE_TAXAS, "Taxas") },
  { nome: "Troca (grade)", montar: noGrade(GRADE_TROCA, "Tabela de troca") },
  { nome: "Estoque (grade)", montar: noGrade(GRADE_ESTOQUE, "Estoque") },
  { nome: "Estoque (mapeamento de SKU)", montar: noGrade(GRADE_MAPEAMENTO, "Mapeamento de SKU") },
  {
    nome: "Estoque (fotos)",
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(<FotosEstoque cliente={cliente} lojaId={LOJA} />)
      await screen.findByText("Nenhuma foto ainda")
      return container
    },
  },
  ...(["planilha", "reuniao"] as const).map((modo) => ({
    nome: `Escolha "como prefere fazer" (${modo})`,
    montar: async () => {
      const estado = estadoFalso({ abas: modo === "reuniao" ? { troca: { adiada: true } } : {} })
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(
        <AdiarReuniao
          aba="troca"
          estado={estado}
          cliente={cliente}
          lojaId={LOJA}
          aoAtualizar={() => {}}
          planilha={<p>Baixe o modelo.</p>}
          preencher={<p>Grade.</p>}
        />,
      )
      if (modo === "planilha") await userEvent.click(screen.getByRole("radio", { name: /enviar a planilha/i }))
      return container
    },
  })),
  ...(["conectado", "desconectado"] as const).map((status) => ({
    nome: `WhatsApp (${status})`,
    montar: async () => {
      const { cliente } = apiFalsa({
        ...ROTAS,
        [`GET /lojas/${LOJA}/whatsapp/status`]: { corpo: { status } },
        [`POST /lojas/${LOJA}/whatsapp/conectar`]: { corpo: { status: "conectando", qr_base64: "AAAA" } },
      })
      const { container } = render(<PassoWhatsapp cliente={cliente} lojaId={LOJA} />)
      if (status === "conectado") await screen.findByText(/está conectado/i)
      else {
        await screen.findByText("Desconectado")
        await userEvent.click(screen.getByRole("button", { name: "Conectar" }))
        await screen.findByRole("img", { name: /QR Code/i })
      }
      return container
    },
  })),
  ...(["aguardando_onboarding", "aguardando_liberacao", "liberado", "suspenso"] as const).map((situacao) => ({
    nome: `Revisão e envio (${situacao})`,
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(
        <RevisaoEnvio
          estado={estadoFalso({ situacao, abas: { taxas: { adiada: true }, loja: { completa: true } } })}
          cliente={cliente}
          lojaId={LOJA}
          aoAtualizar={() => {}}
          aoIrParaAba={() => {}}
        />,
      )
      await screen.findByRole("link", { name: "Testar no Simulador" })
      return container
    },
  })),
]

ETAPAS.push(
  ...([true, false] as const).map((editavel) => ({
    nome: `Sobre o seu negócio (${editavel ? "uma pergunta por vez" : "resumo só leitura"})`,
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(
        <AbaNegocio
          cliente={cliente}
          lojaId={LOJA}
          negocio={{}}
          editavel={editavel}
          aoSalvar={() => {}}
          aoContinuar={() => {}}
        />,
      )
      return container
    },
  })),
  {
    nome: "Regras de preço (com o exemplo)",
    montar: async () => {
      const { cliente } = apiFalsa(ROTAS)
      const { container } = render(<PassoPreco cliente={cliente} lojaId={LOJA} aoSalvar={() => {}} />)
      await screen.findByRole("textbox", { name: "Desconto máximo (teto)" })
      await screen.findByText(/12x de/i, {}, { timeout: 3000 })
      return container
    },
  },
)

ETAPAS.push(
  ...(
    [
      ["formulário de uma loja sem perfil", { ativo: false, vigente: null, em_andamento: null }],
      [
        "versão aprovada e outra em teste",
        {
          ativo: true,
          vigente: versao(),
          em_andamento: versao({ numero: 2, situacao: "em_teste" }),
        },
      ],
    ] as const
  ).map(([caso, perfil]) => ({
    nome: `Atendimento (${caso})`,
    montar: async () => {
      const { cliente } = apiFalsa({ ...ROTAS, [`GET /lojas/${LOJA}/perfil-atendimento`]: { corpo: perfil } })
      const { container } = render(<AbaAtendimento cliente={cliente} lojaId={LOJA} aoEnviado={() => {}} />)
      if (perfil.vigente) await screen.findAllByText(/versão 2/i)
      else {
        const montar = await screen.findByRole("button", { name: /montar o perfil/i }).catch(() => null)
        if (montar) await userEvent.click(montar)
        await screen.findByRole("group", { name: /frases típicas/i })
      }
      return container
    },
  })),
)

describe("onboarding: uma frase de apoio por cartão", () => {
  for (const etapa of ETAPAS) {
    it(`${etapa.nome}: nenhum cartão passa de uma frase visível`, async () => {
      const container = await etapa.montar()
      conferirUmaFrasePorCartao(container)
    })
  }

  it("o contador de frases não confunde 'Ex.:' nem números com frases", () => {
    expect(frases("Ex.: só com CPF ou CNPJ, sem custo extra.")).toBe(1)
    expect(frases("Ex.: 90 dias. Vazio: o atendimento confirma.")).toBe(2)
    expect(frases("Embalagem, estacionamento, assistência... Preço não entra.")).toBe(2)
    expect(frases("14/1000")).toBe(0)
  })
})

describe("onboarding: o que saiu da tela está no ?", () => {
  async function abrirAjuda(rotulo: string) {
    await userEvent.click(screen.getByRole("button", { name: `Ajuda: ${rotulo}` }))
  }

  it("Dados da loja: garantias, nome do atendente e outras informações", async () => {
    await ETAPAS[0].montar()
    await abrirAjuda("Garantia do novo")
    expect(screen.getByText(/o atendimento repete o que estiver aqui/i)).toBeInTheDocument()
    await abrirAjuda("Garantia do seminovo")
    expect(screen.getByText(/vazio: o atendimento diz que o vendedor confirma/i)).toBeInTheDocument()
    await abrirAjuda("Nome do atendente")
    expect(screen.getByText(/se apresenta só como da equipe da loja/i)).toBeInTheDocument()
    await abrirAjuda("Outras informações")
    expect(screen.getByText(/preço e promoção não entram aqui/i)).toBeInTheDocument()
  })

  it("Pagamento: chave Pix guardada, crédito e entrada + cartão", async () => {
    await ETAPAS[1].montar()
    await abrirAjuda("Formas de pagamento")
    expect(screen.getByText(/só é passada ao cliente quando ele escolhe pagar no Pix/i)).toBeInTheDocument()
    await abrirAjuda("Formas aceitas")
    expect(screen.getByText(/até o máximo das regras de preço/i)).toBeInTheDocument()
    expect(screen.getByText(/entrada \+ cartão: não aceita/i)).toBeInTheDocument()
  })

  it("Grades: cada grade guarda a explicação das regras no ?", async () => {
    await noGrade(GRADE_VENDEDORES, "Vendedores")()
    await abrirAjuda("Vendedores e distribuição")
    expect(screen.getByText(/soma dos percentuais precisa dar 100/i)).toBeInTheDocument()
  })

  it("Grade de taxas: o 'igual' da Mastercard", async () => {
    await noGrade(GRADE_TAXAS, "Taxas")()
    await abrirAjuda("Taxas da maquininha")
    expect(screen.getByText(/escreva “igual” para usar a taxa da mastercard/i)).toBeInTheDocument()
  })

  it("Grade de troca: valor, 0 ou SEM", async () => {
    await noGrade(GRADE_TROCA, "Tabela de troca")()
    await abrirAjuda("Tabela de troca")
    expect(screen.getByText(/use um valor, 0 ou SEM/i)).toBeInTheDocument()
  })

  it("Grade de estoque: o ERP", async () => {
    await noGrade(GRADE_ESTOQUE, "Estoque")()
    await abrirAjuda("Estoque local")
    expect(screen.getByText(/se a loja tiver ERP, o estoque virá de lá/i)).toBeInTheDocument()
  })

  it("Importar do ERP: salvar antes as edições pendentes", async () => {
    const { cliente } = apiFalsa(ROTAS)
    render(<ImportarVendedoresErp cliente={cliente} lojaId={LOJA} aoImportar={() => {}} />)
    await abrirAjuda("Importar do ERP")
    expect(screen.getByText(/salve antes as edições pendentes/i)).toBeInTheDocument()
  })

  it("Fotos: o limite por modelo e cor e o SKU", async () => {
    await ETAPAS.find((e) => e.nome === "Estoque (fotos)")!.montar()
    await abrirAjuda("Fotos dos aparelhos")
    expect(screen.getByText(/até 3 fotos por modelo e cor/i)).toBeInTheDocument()
    expect(screen.getByText(/foto real de um seminovo específico/i)).toBeInTheDocument()
  })

  it("Escolha adiada: a aba conta como completa", async () => {
    const estado = estadoFalso({ abas: { troca: { adiada: true } } })
    const { cliente } = apiFalsa(ROTAS)
    render(
      <AdiarReuniao
        aba="troca"
        estado={estado}
        cliente={cliente}
        lojaId={LOJA}
        aoAtualizar={() => {}}
        preencher={<p>Grade.</p>}
      />,
    )
    await abrirAjuda("Combinado para a reunião")
    expect(screen.getByText(/conta como completa e você pode mudar de ideia/i)).toBeInTheDocument()
  })

  it("WhatsApp: o QR é renovado sozinho", async () => {
    await ETAPAS.find((e) => e.nome === "WhatsApp (desconectado)")!.montar()
    await abrirAjuda("Conectar o WhatsApp da loja")
    expect(screen.getByText(/o QR Code é renovado sozinho/i)).toBeInTheDocument()
  })

  it("Revisão: o que ficou para a reunião e o que ainda dá para ajustar depois do envio", async () => {
    await ETAPAS.find((e) => e.nome === "Revisão e envio (aguardando_onboarding)")!.montar()
    await abrirAjuda("Resumo")
    expect(screen.getByText(/o que ficou para a reunião a gente vê juntos/i)).toBeInTheDocument()
    await abrirAjuda("Enviar para a nossa equipe")
    expect(screen.getByText(/você ainda poderá ajustar as respostas/i)).toBeInTheDocument()
  })

  it("Revisão depois do envio: a IA só atende depois da reunião, e o Simulador serve até lá", async () => {
    await ETAPAS.find((e) => e.nome === "Revisão e envio (aguardando_liberacao)")!.montar()
    await abrirAjuda("Recebemos suas respostas")
    expect(screen.getByText(/a IA começa a atender depois da reunião/i)).toBeInTheDocument()
    expect(screen.getByText(/testar tudo no Simulador/i)).toBeInTheDocument()
  })
})

