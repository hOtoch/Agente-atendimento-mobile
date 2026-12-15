import type { DataGridRow } from "@/components/ui/data-grid"
import type { criarCliente } from "@/lib/api"

import {
  COLUNAS_ESTOQUE,
  COLUNAS_MAPEAMENTO,
  COLUNAS_TAXAS,
  COLUNAS_TROCA,
  COLUNAS_VENDEDORES,
} from "./colunas"
import {
  estoqueParaLinhas,
  linhasParaEstoque,
  linhasParaMapeamento,
  linhasParaTaxas,
  linhasParaTroca,
  linhasParaVendedores,
  mapeamentoParaLinhas,
  somaPercentuais,
  taxasParaLinhas,
  trocaParaLinhas,
  vendedoresParaLinhas,
} from "./conversores"
import { lerCaminhoApi, type ErroApi } from "./erros"

export type Cliente = ReturnType<typeof criarCliente>
export type TipoImportacao = "troca" | "taxas" | "estoque"

/**
 * Grade cujos valores vêm de fora (ex.: o ERP) e que por isso não se edita: o painel mostra o selo da origem,
 * a data da última atualização e como o dono volta a editar.
 */
export type SomenteLeitura = {
  /** Selo curto da origem, ex.: "Do ERP". */
  selo: string
  /** Quando os valores foram atualizados pela última vez (ISO); `null` se não se sabe. */
  atualizadaEm: string | null
  /** Frase que diz como voltar a editar. */
  comoEditar: string
}

/**
 * O que uma grade carrega: as linhas e, quando a grade tem, o valor da caixa que a acompanha.
 * `somenteLeitura` trava a grade (sem edição, adicionar, salvar nem importar); `avisos` aparecem sob o título.
 */
export type Carga = {
  linhas: DataGridRow[]
  caixa?: boolean
  somenteLeitura?: SomenteLeitura
  avisos?: string[]
}

export type CelulaComErro = { linha: number; coluna: string; mensagem: string }
export type ResultadoGrade =
  | { ok: true }
  | { ok: false; celulas: CelulaComErro[]; gerais: string[] }

export type DefinicaoGrade = {
  id: string
  titulo: string
  /** Uma frase de apoio, visível sob o título. */
  descricao?: string
  /** O resto da explicação: fica atrás do "?" do cartão. */
  ajuda?: string
  rotuloGrade: string
  colunas: typeof COLUNAS_TROCA
  rotuloAdicionar: string
  /** Planilha que alimenta esta grade (modo validar e depois aplicar). */
  importar?: TipoImportacao
  /** Caixa de marcar que acompanha a grade (ex.: a opção da troca); o valor vem em `Carga.caixa`. */
  caixa?: { rotulo: string; descricao?: string }
  linhaVazia: () => DataGridRow
  carregar: (cliente: Cliente, lojaId: string) => Promise<Carga>
  /** `caixa` só vem quando o dono mexeu nela: sem ela, o servidor mantém o valor gravado. */
  salvar: (
    cliente: Cliente,
    lojaId: string,
    linhas: DataGridRow[],
    caixa?: boolean,
  ) => Promise<ResultadoGrade>
  /** Regra checada no cliente antes de chamar a API; devolve a mensagem de erro. */
  validarLocal?: (linhas: DataGridRow[]) => string | null
  /** Linhas por página da grade (com filtro); sem ele mostra tudo. Para grades grandes. */
  porPagina?: number
}

/** Corpo de erro uniforme da API (`{ erros: [{ caminho, mensagem }] }`), quando existir. */
export function errosDoCorpo(corpo: unknown): ErroApi[] | null {
  if (typeof corpo !== "object" || corpo === null || !("erros" in corpo)) return null
  const { erros } = corpo as { erros: unknown }
  if (!Array.isArray(erros)) return null
  const validos = erros.filter(
    (e): e is ErroApi => typeof e?.caminho === "string" && typeof e?.mensagem === "string",
  )
  return validos.length > 0 ? validos : null
}

type Posicao = { linha: number; coluna: string }

/**
 * Distribui os erros da API: os que apontam `<lista>[i].<campo>` vão para a célula da grade
 * (via `mapear`, que por padrão usa índice e campo); os demais viram mensagem geral.
 */
export function distribuirErros(
  erros: ErroApi[],
  lista: string,
  mapear?: (indice: number, campo: string | null) => Posicao | null,
): ResultadoGrade {
  const celulas: CelulaComErro[] = []
  const gerais: string[] = []
  for (const erro of erros) {
    const pos = lerCaminhoApi(erro.caminho)
    if (pos && pos.lista === lista) {
      const destino = mapear
        ? mapear(pos.indice, pos.campo)
        : pos.campo
          ? { linha: pos.indice, coluna: pos.campo }
          : null
      if (destino) {
        celulas.push({ ...destino, mensagem: erro.mensagem })
        continue
      }
      gerais.push(`Linha ${pos.indice + 1}: ${erro.mensagem}`)
      continue
    }
    gerais.push(erro.mensagem)
  }
  return { ok: false, celulas, gerais }
}

type RespostaPut = { error?: unknown; response: { ok: boolean } }

function resultado(
  r: RespostaPut,
  lista: string,
  mapear?: (indice: number, campo: string | null) => Posicao | null,
): ResultadoGrade {
  if (r.response.ok) return { ok: true }
  const erros = errosDoCorpo(r.error)
  if (!erros) return { ok: false, celulas: [], gerais: ["Não foi possível salvar. Tente de novo."] }
  return distribuirErros(erros, lista, mapear)
}

async function carregarOuFalhar<T>(
  chamada: Promise<{ data?: T; response: { ok: boolean } }>,
): Promise<T> {
  const r = await chamada
  if (!r.response.ok || r.data === undefined) throw new Error("Não foi possível carregar os dados.")
  return r.data
}

export const GRADE_VENDEDORES: DefinicaoGrade = {
  id: "vendedores",
  titulo: "Vendedores e distribuição",
  descricao: "Quem atende e a parte de cada um.",
  ajuda: "A soma dos percentuais precisa dar 100.",
  rotuloGrade: "Vendedores",
  colunas: COLUNAS_VENDEDORES,
  rotuloAdicionar: "Adicionar vendedor",
  linhaVazia: () => ({ id: null, nome: "", telefone: "", peso_percentual: null }),
  carregar: async (c, lojaId) =>
    ({ linhas: vendedoresParaLinhas(
      (
        await carregarOuFalhar(
          c.GET("/lojas/{loja_id}/config/vendedores", { params: { path: { loja_id: lojaId } } }),
        )
      ).vendedores,
    ) }),
  salvar: async (c, lojaId, linhas) =>
    resultado(
      await c.PUT("/lojas/{loja_id}/config/vendedores", {
        params: { path: { loja_id: lojaId } },
        body: linhasParaVendedores(linhas),
      }),
      "vendedores",
    ),
  validarLocal: (linhas) => {
    const soma = somaPercentuais(linhas)
    return soma === 100
      ? null
      : `Os percentuais dos vendedores precisam somar 100% (hoje somam ${String(soma).replace(".", ",")}%).`
  },
}

export const GRADE_TAXAS: DefinicaoGrade = {
  id: "taxas",
  titulo: "Taxas da maquininha",
  descricao: "Percentual cobrado por parcela e bandeira.",
  ajuda: "Escreva “igual” para usar a taxa da Mastercard; deixe em branco o que não se aplica.",
  rotuloGrade: "Taxas",
  colunas: COLUNAS_TAXAS,
  rotuloAdicionar: "Adicionar parcela",
  importar: "taxas",
  linhaVazia: () => ({ chave: "", mastercard: "", visa: "", elo: "", hipercard: "", amex: "" }),
  carregar: async (c, lojaId) => {
    const dados = await carregarOuFalhar(
      c.GET("/lojas/{loja_id}/config/taxas", { params: { path: { loja_id: lojaId } } }),
    )
    return {
      linhas: taxasParaLinhas(dados.taxas),
      avisos: dados.avisos ?? [],
      ...(dados.origem === "erp"
        ? {
            somenteLeitura: {
              selo: "Do ERP",
              atualizadaEm: dados.sincronizadas_em ?? null,
              comoEditar: "Para editar, desligue “Usar as taxas do cartão do ERP” em Ajustes.",
            },
          }
        : {}),
    }
  },
  salvar: async (c, lojaId, linhas) => {
    const { taxas, origens } = linhasParaTaxas(linhas)
    return resultado(
      await c.PUT("/lojas/{loja_id}/config/taxas", {
        params: { path: { loja_id: lojaId } },
        // `origem` é só leitura (o servidor ignora), mas o tipo gerado a exige.
        body: { ...taxas, origem: "planilha" },
      }),
      "taxas",
      (indice, campo) => {
        const origem = origens[indice]
        if (!origem) return null
        return { linha: origem.linha, coluna: campo === "chave" ? "chave" : origem.coluna }
      },
    )
  },
}

export const GRADE_TROCA: DefinicaoGrade = {
  id: "troca",
  titulo: "Tabela de troca",
  descricao: "Valor do usado perfeito e o desconto de cada problema.",
  ajuda: "Em cada desconto use um valor, 0 ou SEM (avaliação na loja).",
  rotuloGrade: "Tabela de troca",
  colunas: COLUNAS_TROCA,
  rotuloAdicionar: "Adicionar modelo",
  importar: "troca",
  caixa: {
    rotulo: "Mostrar ao cliente quanto vale o aparelho da troca",
    descricao: "Desmarcada, a IA só diz o valor final com a troca.",
  },
  linhaVazia: () => ({
    marca: "Apple",
    modelo: "",
    capacidade_gb: null,
    valor_sem_detalhes: null,
    desconto_tela: "",
    desconto_traseira: "",
    desconto_carcaca: "",
    desconto_bateria: "",
    limite_bateria_pct: 80,
  }),
  carregar: async (c, lojaId) => {
    const dados = await carregarOuFalhar(
      c.GET("/lojas/{loja_id}/config/troca", { params: { path: { loja_id: lojaId } } }),
    )
    return {
      linhas: trocaParaLinhas(dados.tabela_troca),
      caixa: dados.mostrar_valor_troca ?? false,
    }
  },
  salvar: async (c, lojaId, linhas, caixa) =>
    resultado(
      await c.PUT("/lojas/{loja_id}/config/troca", {
        params: { path: { loja_id: lojaId } },
        body: {
          ...linhasParaTroca(linhas),
          ...(caixa === undefined ? {} : { mostrar_valor_troca: caixa }),
        },
      }),
      "tabela_troca",
    ),
}

export const GRADE_ESTOQUE: DefinicaoGrade = {
  id: "estoque",
  titulo: "Estoque local",
  descricao: "Itens à venda.",
  ajuda: "Se a loja tiver ERP, o estoque virá de lá e esta grade serve de apoio.",
  rotuloGrade: "Estoque",
  colunas: COLUNAS_ESTOQUE,
  rotuloAdicionar: "Adicionar item",
  importar: "estoque",
  // Com o ERP a grade passa de mil itens.
  porPagina: 50,
  linhaVazia: () => ({
    sku: "",
    marca: "Apple",
    modelo: "",
    capacidade_gb: null,
    cor: "",
    condicao: "novo",
    preco_pix: null,
    quantidade: 1,
    bateria_pct: null,
  }),
  carregar: async (c, lojaId) =>
    ({ linhas: estoqueParaLinhas(
      (
        await carregarOuFalhar(
          c.GET("/lojas/{loja_id}/config/estoque", { params: { path: { loja_id: lojaId } } }),
        )
      ).estoque,
    ) }),
  salvar: async (c, lojaId, linhas) =>
    resultado(
      await c.PUT("/lojas/{loja_id}/config/estoque", {
        params: { path: { loja_id: lojaId } },
        body: linhasParaEstoque(linhas),
      }),
      "estoque",
    ),
}

export const GRADE_MAPEAMENTO: DefinicaoGrade = {
  id: "mapeamento-sku",
  titulo: "Mapeamento de SKU",
  descricao: "Liga o SKU do ERP ao modelo, capacidade, cor e condição.",
  rotuloGrade: "Mapeamento de SKU",
  colunas: COLUNAS_MAPEAMENTO,
  rotuloAdicionar: "Adicionar SKU",
  linhaVazia: () => ({
    sku_externo: "",
    marca: "Apple",
    modelo: "",
    capacidade_gb: null,
    cor: "",
    condicao: "novo",
  }),
  carregar: async (c, lojaId) =>
    ({ linhas: mapeamentoParaLinhas(
      (
        await carregarOuFalhar(
          c.GET("/lojas/{loja_id}/config/mapeamento-sku", {
            params: { path: { loja_id: lojaId } },
          }),
        )
      ).mapeamento_sku,
    ) }),
  salvar: async (c, lojaId, linhas) =>
    resultado(
      await c.PUT("/lojas/{loja_id}/config/mapeamento-sku", {
        params: { path: { loja_id: lojaId } },
        body: linhasParaMapeamento(linhas),
      }),
      "mapeamento_sku",
    ),
}
