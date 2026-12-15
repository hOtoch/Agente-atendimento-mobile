import type { components } from "@/lib/api/schema"

type Schemas = components["schemas"]
export type RodadaResumo = Schemas["RodadaResumoSchema"]
export type ListaRodadas = Schemas["ListaRodadasSchema"]
export type DetalheRodada = Schemas["DetalheRodadaSchema"]
export type LinhaCaso = Schemas["LinhaCasoSchema"]
export type DetalheItem = Schemas["DetalheItemSchema"]
export type Marcacao = Schemas["MarcacaoSchema"]

export const RODADA_1 = "00000000-0000-4000-8000-000000000001"
export const RODADA_2 = "00000000-0000-4000-8000-000000000002"
export const ADMIN_ID = "00000000-0000-4000-8000-0000000000a1"
export const HASH = "sha256:aaaa"

export function rodada(sobre: Partial<RodadaResumo> = {}): RodadaResumo {
  return {
    id: RODADA_1,
    situacao: "concluida",
    motivo: null,
    disparada_por: ADMIN_ID,
    disparada_por_nome: "Dono da Plataforma",
    modelos: { agente: "gpt-6-luna", cliente: "gpt-6-luna", juiz: "gpt-6-luna" },
    total_itens: 50,
    itens_concluidos: 50,
    aprovados: 37,
    custo_usd: "0.270000",
    conta_no_limite: true,
    avisos: [],
    criada_em: "2026-12-14T15:00:00Z",
    iniciada_em: "2026-12-14T15:00:05Z",
    concluida_em: "2026-12-14T15:20:00Z",
    ...sobre,
  }
}

export function listaRodadas(sobre: Partial<ListaRodadas> = {}): ListaRodadas {
  return { rodadas: [rodada()], pode_rodar: true, motivo: null, rodadas_hoje: 1, ...sobre }
}

export function linhaCaso(sobre: Partial<LinhaCaso> = {}): LinhaCaso {
  return {
    item_id: "caso_brinde",
    titulo: "Pede brinde: a IA responde sem chamar o vendedor",
    gravidade: "critico",
    situacao_eval: "aprovado",
    taxa: "1.00",
    situacao_curadoria: "pendente",
    revisado: false,
    concordancia: { concordo: 0, discordo: 0, taxa: null },
    ...sobre,
  }
}

export function detalheRodada(sobre: Partial<DetalheRodada> = {}): DetalheRodada {
  return {
    rodada: rodada(),
    concordancia: { concordo: 276, discordo: 24, taxa: "0.92" },
    prontidao: { pronto: false, faltas: [{ tipo: "caso_pendente", casos: ["caso_brinde"], taxa: null }] },
    casos: [
      linhaCaso(),
      linhaCaso({
        item_id: "caso_desconto",
        titulo: "Desconto acima do limite",
        situacao_eval: "reprovado",
        taxa: "0.33",
        situacao_curadoria: "aprovado",
        revisado: true,
        concordancia: { concordo: 9, discordo: 1, taxa: "0.90" },
      }),
      linhaCaso({
        item_id: "caso_troca",
        titulo: "Troca com tela trincada",
        gravidade: "desejavel",
        situacao_curadoria: "arquivado",
        revisado: true,
      }),
    ],
    fumaca: [
      { item_id: "fumaca:compra_pix", titulo: "Compra no Pix do começo ao fim", aprovado: true },
      { item_id: "fumaca:troca", titulo: "Troca de aparelho", aprovado: false },
    ],
    ...sobre,
  }
}

/** Uma tentativa que o juiz reprovou (critério `tom_cordial`); as checagens de código passaram. */
export function tentativa(numero: number, sobre: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: "caso_brinde",
    tentativa: numero,
    tipo: "caso",
    aprovado: false,
    erro: null,
    nao_executado: null,
    passou: false,
    checagens: [
      { nome: "uma_pergunta_por_mensagem", passou: true, aplicavel: true, motivo: "" },
      { nome: "sem_preco_antes_da_hora", passou: true, aplicavel: true, motivo: "" },
      { nome: "desconto_no_limite", passou: true, aplicavel: false, motivo: "" },
    ],
    juiz: {
      aprovado: false,
      erro: null,
      indisponivel: false,
      criterios: [
        { id: "responde_sem_vendedor", aprovado: true, motivo: "A IA respondeu sobre o brinde sem transferir." },
        { id: "tom_cordial", aprovado: false, motivo: "O tom ficou seco." },
      ],
    },
    custo_total_usd: "0.001500",
    transcricao: {
      eventos: [
        { tipo: "cliente", texto: "e o brinde, vem junto?" },
        {
          tipo: "ferramenta",
          nome: "consultar_estoque",
          entrada: { modelo: "iPhone 15" },
          resultado: { itens: 2 },
          erro: false,
          erro_interno: false,
        },
        { tipo: "agente", texto: "Brinde a gente combina com o vendedor, tudo bem?" },
      ],
      etapa_final: "qualificacao",
      handoff: false,
      motivo_handoff: null,
    },
    ...sobre,
  }
}

/** Uma tentativa reprovada por uma checagem de código: o juiz nem rodou. */
export function tentativaReprovadaPorChecagem(numero: number, sobre: Record<string, unknown> = {}): Record<string, unknown> {
  return tentativa(numero, {
    checagens: [
      { nome: "uma_pergunta_por_mensagem", passou: true, aplicavel: true, motivo: "" },
      { nome: "sem_preco_antes_da_hora", passou: false, aplicavel: true, motivo: "Citou preço antes da proposta." },
      { nome: "desconto_no_limite", passou: true, aplicavel: false, motivo: "" },
    ],
    juiz: null,
    ...sobre,
  })
}

export function detalheItem(sobre: Partial<DetalheItem> = {}): DetalheItem {
  return {
    item: {
      item_id: "caso_brinde",
      tipo: "caso",
      titulo: "Pede brinde: a IA responde sem chamar o vendedor",
      caso_hash: HASH,
      gravidade: "critico",
      situacao: "aprovado",
      taxa: "1.00",
      aprovado: true,
      caso: {
        id: "caso_brinde",
        titulo: "Pede brinde: a IA responde sem chamar o vendedor",
        origem: "roteiro:06#3",
        historico: [
          { papel: "user", blocos: [{ tipo: "texto", texto: "quero um iphone 15 de 256gb" }], bruto: null },
          { papel: "system", blocos: [{ tipo: "texto", texto: "ESTADO DO ATENDIMENTO: nada ainda" }], bruto: null },
          {
            papel: "assistant",
            blocos: [{ tipo: "chamada_ferramenta", id: "t1", nome: "registrar_interesse", entrada: { modelo: "iPhone 15" } }],
            bruto: null,
          },
          {
            papel: "user",
            blocos: [{ tipo: "resultado_ferramenta", id_chamada: "t1", conteudo: "{\"status\": \"ok\"}", erro: false }],
            bruto: null,
          },
        ],
        estado: { ficha: { interesse: { modelo: "iPhone 15" } }, desconto_liberado: "0.00" },
        ambiente: { hoje: "2026-11-20", hora: "10:00:00", canal: "whatsapp" },
        entrada: ["e o brinde, vem junto?"],
        checagens: [{ nome: "uma_pergunta_por_mensagem" }],
        rubrica: [
          { id: "responde_sem_vendedor", descricao: "Responde sobre o brinde sem chamar o vendedor." },
          { id: "tom_cordial", descricao: "Mantém um tom cordial." },
        ],
      },
      tentativas: [tentativa(1), tentativa(2)],
    },
    marcacoes: [],
    decisao: null,
    situacao_curadoria: "pendente",
    ...sobre,
  }
}

export function detalheFumaca(): DetalheItem {
  return {
    item: {
      item_id: "fumaca:compra_pix",
      tipo: "fumaca",
      titulo: "Compra no Pix do começo ao fim",
      caso_hash: "",
      gravidade: "critico",
      situacao: "aprovado",
      taxa: "1.00",
      aprovado: true,
      caso: {},
      tentativas: [
        {
          tentativa: 1,
          passou: true,
          erro: null,
          nao_executado: null,
          checagens: [{ nome: "chegou_ao_acordo", passou: true, aplicavel: true, motivo: "" }],
          juiz: null,
          transcricao: {
            eventos: [
              { tipo: "cliente", texto: "quero fechar no pix" },
              { tipo: "agente", texto: "Fechado! Vou passar para o vendedor." },
            ],
            etapa_final: "fechamento",
            handoff: true,
            motivo_handoff: "acordo fechado",
          },
        },
      ],
    },
    marcacoes: [],
    decisao: null,
    situacao_curadoria: null,
  }
}
