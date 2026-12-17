/** Rótulos em linguagem simples para os códigos do cadastro do ERP (a API manda só o código). */

export const CODIGOS_MOTIVO = [
  "tipo_nao_classificado",
  "disponibilidade_nao_classificada",
  "modelo_incerto",
  "marca_incerta",
  "capacidade_incerta",
  "estado_incerto",
  "modelo_com_imei",
] as const
export type CodigoMotivo = (typeof CODIGOS_MOTIVO)[number]

export const CODIGOS_ALERTA = ["nada_importado", "queda_forte", "pendentes_antigos"] as const
export type CodigoAlerta = (typeof CODIGOS_ALERTA)[number]

export const CODIGOS_SITUACAO = ["celular", "fora", "a_venda", "fora_de_venda", "nao_classificado"] as const
export type CodigoSituacao = (typeof CODIGOS_SITUACAO)[number]

/** Por que o aparelho espera revisão. */
export const ROTULO_MOTIVO: Record<CodigoMotivo, string> = {
  tipo_nao_classificado: "Não sabemos se é celular",
  disponibilidade_nao_classificada: "Não sabemos se está à venda",
  modelo_incerto: "Não sabemos o modelo",
  marca_incerta: "Não sabemos a marca",
  capacidade_incerta: "Não sabemos a capacidade",
  estado_incerto: "Não sabemos se é novo ou seminovo",
  modelo_com_imei: "O nome tem IMEI ou número de série",
}

/** O que a faixa de alerta diz. */
export const ROTULO_ALERTA: Record<CodigoAlerta, string> = {
  nada_importado: "Nenhum aparelho entrou na última sincronização",
  queda_forte: "Entraram bem menos aparelhos que o normal",
  pendentes_antigos: "Aparelhos esperando revisão há mais de 1 dia",
}

/** Como cada tipo ou disponibilidade foi classificado. */
export const ROTULO_SITUACAO: Record<CodigoSituacao, string> = {
  celular: "Celular",
  fora: "Não é celular",
  a_venda: "À venda",
  fora_de_venda: "Fora de venda",
  nao_classificado: "Sem classificação",
}
