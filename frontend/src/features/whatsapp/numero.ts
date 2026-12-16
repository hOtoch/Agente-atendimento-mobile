/**
 * Formata o número que a Evolution informa (só dígitos, com DDI) para a tela:
 * "5511987654321" → "(11) 98765-4321". Formato que não reconhece volta como veio.
 */
export function formatarNumeroWhatsapp(digitos: string): string {
  if (!/^\d+$/.test(digitos)) return digitos
  const comDdi = digitos.startsWith("55") && (digitos.length === 12 || digitos.length === 13)
  const local = comDdi ? digitos.slice(2) : digitos
  if (local.length === 11) return `(${local.slice(0, 2)}) ${local.slice(2, 7)}-${local.slice(7)}`
  if (local.length === 10) return `(${local.slice(0, 2)}) ${local.slice(2, 6)}-${local.slice(6)}`
  return digitos
}
