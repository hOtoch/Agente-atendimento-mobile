import type { components } from "@/lib/api/schema"

type Schemas = components["schemas"]
export type Resumo = Schemas["ResumoQualidadeSchema"]
export type Ponto = Schemas["PontoDiaSchema"]
export type Pagina = Schemas["PaginaViolacoesSchema"]
export type Item = Schemas["ItemViolacaoSchema"]
export type Detalhe = Schemas["DetalheViolacaoSchema"]

export const LOJA_A = "00000000-0000-4000-8000-0000000000a1"
export const LOJA_B = "00000000-0000-4000-8000-0000000000b2"
export const VIOLACAO_1 = "00000000-0000-4000-8000-000000000001"
export const VIOLACAO_2 = "00000000-0000-4000-8000-000000000002"

export const LOJAS = [
  { id: LOJA_A, nome: "Loja Alfa" },
  { id: LOJA_B, nome: "Loja Beta" },
]

export function resumo(sobre: Partial<Resumo> = {}): Resumo {
  return {
    de: "2026-11-08",
    ate: "2026-12-07",
    analisadas: 120,
    custo_sem_base: false,
    metricas: [
      { metrica: "regras", percentual: 97.5, variacao: 2.1, analisadas: 120, aprovadas: 117 },
      { metrica: "ferramenta", percentual: 91.7, variacao: -1.3, analisadas: 120, aprovadas: 110 },
      { metrica: "fala_fiel", percentual: 88.3, variacao: 0, analisadas: 120, aprovadas: 106 },
      { metrica: "eficiencia", percentual: 75, variacao: null, analisadas: 120, aprovadas: 90 },
    ],
    ...sobre,
  }
}

export function serie(): Ponto[] {
  return [
    { dia: "2026-12-05", analisadas: 10, sem_analise: false, metricas: { regras: 90, ferramenta: 80, fala_fiel: 70, eficiencia: 60 } },
    { dia: "2026-12-06", analisadas: 0, sem_analise: true, metricas: { regras: null, ferramenta: null, fala_fiel: null, eficiencia: null } },
    { dia: "2026-12-07", analisadas: 8, sem_analise: false, metricas: { regras: 95, ferramenta: 85, fala_fiel: 75, eficiencia: 65 } },
  ]
}

export function item(sobre: Partial<Item> = {}): Item {
  return {
    id: VIOLACAO_1,
    dia: "2026-12-05",
    loja_id: LOJA_A,
    loja_nome: "Loja Alfa",
    metrica: "regras",
    checagem: "desconto_acima_do_limite",
    motivo: "A IA ofereceu desconto acima do limite da loja.",
    nao_e_erro: null,
    ...sobre,
  }
}

export function pagina(itens: Item[] = [item(), item({ id: VIOLACAO_2, metrica: "fala_fiel", loja_id: LOJA_B, loja_nome: "Loja Beta", checagem: "preco_inventado", motivo: "Citou um preço que não veio da ferramenta." })], sobre: Partial<Pagina> = {}): Pagina {
  return { itens, total: itens.length, pagina: 1, por_pagina: 50, ...sobre }
}

export function detalhe(sobre: Partial<Detalhe> = {}): Detalhe {
  return {
    ...item(),
    turno_indice: 3,
    trecho: {
      cliente: ["Quanto fica o iPhone 13 à vista?"],
      resposta_anterior: "Olá! Como posso ajudar?",
      respostas: ["O iPhone 13 sai por R$ 3.000, com 15% de desconto."],
      ferramentas: [
        { nome: "consultar_estoque", entrada: { modelo: "iPhone 13" }, saida: { preco: "3500.00" }, erro: false, recusa: false },
        { nome: "aplicar_desconto", entrada: { percentual: 15 }, saida: null, erro: false, recusa: true },
        { nome: "consultar_ficha", entrada: null, saida: { truncado: true, tamanho_bytes: 9000, previa: "{\"itens\": [1, 2" }, erro: true, recusa: false },
      ],
    },
    ...sobre,
  }
}
