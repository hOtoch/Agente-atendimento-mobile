import type { EstadoConexao } from "@/lib/api"

import type { Resumo } from "../configuracoes/resumos"

/** O bloco WhatsApp de Ajustes: a situação da conexão em uma palavra. */
export function resumoWhatsapp(estado: EstadoConexao): Resumo {
  if (estado === "conectado") return { estado: "Conectado", tom: "ok" }
  if (estado === "conectando") return { estado: "Conectando", tom: "atencao" }
  return { estado: "Desconectado", tom: "atencao" }
}
