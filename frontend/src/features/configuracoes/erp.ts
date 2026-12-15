import type { TomSelo } from "@/components/ui/selo"
import type { components } from "@/lib/api/schema"

export type ConexaoErp = components["schemas"]["ConexaoErpSaida"]
export type CorpoErp = components["schemas"]["ConexaoErpEntrada"]
export type TesteConexaoErp = components["schemas"]["TesteConexaoErpSaida"]

export const INTERVALO_MINIMO = 5
export const INTERVALO_MAXIMO = 1440
export const INTERVALO_PADRAO = 15

export type FormErp = {
  system_unit_id: string
  filtro_loja: string
  ativo: boolean
  intervalo_min: string
  exportar_handoff: boolean
  /** Usar as taxas do cartão do ERP (padrão ligado); o servidor mantém a grade só leitura enquanto vierem de lá. */
  usar_taxas_erp: boolean
}

export type ErrosErp = Partial<Record<"system_unit_id" | "filtro_loja" | "intervalo_min", string>>

export function corpoParaForm(c: ConexaoErp): FormErp {
  return {
    system_unit_id: c.system_unit_id === null ? "" : String(c.system_unit_id),
    filtro_loja: c.filtro_loja ?? "",
    ativo: c.ativo,
    intervalo_min: String(c.intervalo_min),
    exportar_handoff: c.exportar_handoff,
    usar_taxas_erp: c.usar_taxas_erp,
  }
}

/** Inteiro positivo ou `null` (vazio, fracionado, negativo, zero ou lixo). */
function inteiro(texto: string): number | null {
  if (!/^\d+$/.test(texto.trim())) return null
  const n = Number(texto)
  return n >= 1 ? n : null
}

export function formParaCorpo(f: FormErp): CorpoErp {
  return {
    system_unit_id: Number(f.system_unit_id),
    filtro_loja: f.filtro_loja.trim() || null,
    ativo: f.ativo,
    intervalo_min: Number(f.intervalo_min),
    exportar_handoff: f.exportar_handoff,
    usar_taxas_erp: f.usar_taxas_erp,
  }
}

export function validarForm(f: FormErp): ErrosErp {
  const erros: ErrosErp = {}
  if (inteiro(f.system_unit_id) === null) {
    erros.system_unit_id = "Informe a unidade do ERP (número inteiro maior que zero)."
  }
  const intervalo = inteiro(f.intervalo_min)
  if (intervalo === null || intervalo < INTERVALO_MINIMO || intervalo > INTERVALO_MAXIMO) {
    erros.intervalo_min = `Informe um número de minutos entre ${INTERVALO_MINIMO} e ${INTERVALO_MAXIMO}.`
  }
  return erros
}

/** Mensagens curtas do `codigo` que o Testar conexão devolve (o texto cru do servidor é o plano B). */
const MENSAGENS_TESTE: Record<string, string> = {
  chave_recusada: "O Mercado Phone recusou a chave. Gere uma nova chave e cole aqui.",
  sem_unidades: "Essa chave não tem nenhuma loja liberada.",
  unidade_ausente: "A loja escolhida não está nesta chave. Escolha de novo.",
  erp_indisponivel: "Não foi possível falar com o Mercado Phone agora.",
}

export function mensagemDoTeste(teste: Pick<TesteConexaoErp, "codigo" | "mensagem">): string {
  return (teste.codigo ? MENSAGENS_TESTE[teste.codigo] : undefined) ?? teste.mensagem
}

export type UnidadeErp = TesteConexaoErp["unidades"][number]

/** Itens da lista "Unidade do ERP": o nome da loja e o id entre parênteses. */
export function itensDeUnidades(unidades: UnidadeErp[]): { value: string; label: string }[] {
  return unidades.map((u) => ({ value: String(u.system_unit_id), label: `${u.nome} (${u.system_unit_id})` }))
}

/**
 * Unidade escolhida depois do Testar: com uma só ela já vem escolhida; com várias fica a salva, se ainda
 * estiver na lista, senão volta vazio para o dono escolher de novo.
 */
export function unidadeAposTeste(atual: string, unidades: UnidadeErp[]): string {
  if (unidades.length === 1) return String(unidades[0].system_unit_id)
  return unidades.some((u) => String(u.system_unit_id) === atual) ? atual : ""
}

export type EstadoErp = {
  tom: TomSelo
  rotulo: "Em dia" | "Com avisos" | "Falhou" | "Chave recusada" | "Sem sincronizar" | "Não conectado"
}

/** Estado da conexão para o selo: o que a tela já recebe (conexão salva e status da última sincronização). */
export function estadoDoErp(conexao: { configurada: boolean }, ultima: { status: string } | null): EstadoErp {
  if (!conexao.configurada) return { tom: "neutro", rotulo: "Não conectado" }
  if (ultima?.status === "ok") return { tom: "sucesso", rotulo: "Em dia" }
  if (ultima?.status === "parcial") return { tom: "aviso", rotulo: "Com avisos" }
  if (ultima?.status === "erro") return { tom: "perigo", rotulo: "Falhou" }
  if (ultima?.status === "chave_recusada") return { tom: "perigo", rotulo: "Chave recusada" }
  return { tom: "neutro", rotulo: "Sem sincronizar" }
}

/**
 * Estado da conexão a partir do que a API devolve. Sem a chave a sincronização parou: "Não conectado",
 * mesmo com a conexão salva e o último status antigo (remover a chave não apaga a conexão).
 */
export function estadoDaConexao(
  conexao: Pick<ConexaoErp, "configurada" | "chave_configurada" | "ultimo_status">,
): EstadoErp {
  if (!conexao.chave_configurada) return { tom: "neutro", rotulo: "Não conectado" }
  return estadoDoErp(conexao, conexao.ultimo_status ? { status: conexao.ultimo_status } : null)
}

/** Passos do "conectar o ERP" (nomes curtos, na ordem). */
export const PASSOS_ERP = ["Chave", "Testar", "Unidade", "Sincronizar"] as const

/** O passo a passo só some quando a chave e a conexão já estão salvas. */
export function precisaDePassos(conexao: Pick<ConexaoErp, "configurada" | "chave_configurada">): boolean {
  return !conexao.configurada || !conexao.chave_configurada
}

/** Onde o passo a passo abre: sem chave, no 1; com a chave já guardada, no 2 (testar). */
export function passoInicial(conexao: Pick<ConexaoErp, "chave_configurada">): 1 | 2 {
  return conexao.chave_configurada ? 2 : 1
}

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Sao_Paulo",
})

export function formatarData(iso: string): string {
  return FORMATO_DATA.format(new Date(iso))
}

const ROTULOS_MOTIVO: Record<string, string> = {
  item_malformado: "Item malformado",
  nao_e_celular: "Não é celular",
  indisponivel: "Indisponível para venda",
  sem_quantidade: "Sem quantidade em estoque",
  sem_modelo: "Sem modelo",
  marca_nao_identificada: "Marca não identificada",
  sem_capacidade: "Sem capacidade",
  estado_nao_informado: "Estado (novo ou seminovo) não informado",
  sem_preco: "Sem preço",
  sku_duplicado: "SKU repetido",
}

export function rotuloMotivo(motivo: string): string {
  return ROTULOS_MOTIVO[motivo] ?? motivo
}

export type LinhaRelatorio = { rotulo: string; valor: string; nivel: 0 | 1 }
export type RelatorioFormatado = { linhas: LinhaRelatorio[]; erro: string | null }

const FORMATO_INTEIRO = new Intl.NumberFormat("pt-BR")
const FORMATO_SEGUNDOS = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 })

function numero(valor: unknown): number | null {
  return typeof valor === "number" && Number.isFinite(valor) ? valor : null
}

const CONTADORES: [chave: string, rotulo: string][] = [
  ["lidos", "Itens lidos do ERP"],
  ["importados", "Importados"],
  ["outra_loja", "De outra loja"],
  ["descartados", "Descartados"],
]

const RESULTADO_TAXAS: Record<string, string> = {
  aplicado: "Atualizadas do ERP",
  sem_taxas: "O ERP não tem taxas de cartão",
  desligado: "Desligado em Ajustes",
  erro: "Não foi possível ler",
}

/** `taxas` do relatório da sincronização: `{ status, avisos }`, ou `null` quando não veio (ou veio torto). */
function taxasDoRelatorio(
  relatorio: Record<string, unknown> | null | undefined,
): { status: string; avisos: string[] } | null {
  const taxas = relatorio?.taxas
  if (typeof taxas !== "object" || taxas === null) return null
  const { status, avisos } = taxas as { status?: unknown; avisos?: unknown }
  if (typeof status !== "string") return null
  return {
    status,
    avisos: Array.isArray(avisos) ? avisos.filter((a): a is string => typeof a === "string" && a !== "") : [],
  }
}

/** Avisos da leitura das taxas do ERP na última sincronização (vazio se o relatório não trouxe). */
export function avisosDasTaxas(relatorio: Record<string, unknown> | null | undefined): string[] {
  return taxasDoRelatorio(relatorio)?.avisos ?? []
}

/** Relatório da última sincronização (JSON livre da API) em linhas legíveis; ignora o que não conhece. */
export function formatarRelatorio(relatorio: Record<string, unknown> | null | undefined): RelatorioFormatado {
  const linhas: LinhaRelatorio[] = []
  if (!relatorio) return { linhas, erro: null }
  for (const [chave, rotulo] of CONTADORES) {
    const n = numero(relatorio[chave])
    if (n === null) continue
    linhas.push({ rotulo, valor: FORMATO_INTEIRO.format(n), nivel: 0 })
    if (chave === "descartados" && typeof relatorio.por_motivo === "object" && relatorio.por_motivo) {
      for (const [motivo, qtd] of Object.entries(relatorio.por_motivo)) {
        const q = numero(qtd)
        if (q !== null) linhas.push({ rotulo: rotuloMotivo(motivo), valor: FORMATO_INTEIRO.format(q), nivel: 1 })
      }
    }
  }
  const taxas = taxasDoRelatorio(relatorio)
  if (taxas) {
    linhas.push({ rotulo: "Taxas do cartão", valor: RESULTADO_TAXAS[taxas.status] ?? taxas.status, nivel: 0 })
  }
  const duracao = numero(relatorio.duracao_s)
  if (duracao !== null) linhas.push({ rotulo: "Duração", valor: `${FORMATO_SEGUNDOS.format(duracao)} s`, nivel: 0 })
  const erro = typeof relatorio.erro === "string" && relatorio.erro ? relatorio.erro : null
  return { linhas, erro }
}
