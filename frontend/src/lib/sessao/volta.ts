const PADRAO = "/hoje"

/** Entrada do painel: decide para onde cada perfil vai (admin, onboarding pendente, Hoje). A raiz `/` é a landing pública. */
export const ROTA_ENTRADA = "/inicio"

/** Rotas que não exigem sessão: a landing (`/`) e a tela de login. */
export function ehRotaPublica(pathname: string): boolean {
  return pathname === "/" || pathname === "/login"
}

/**
 * Valida o destino pós-login (`?volta=`): só caminhos internos, para evitar open redirect.
 * Qualquer outra coisa (URL absoluta, `//host`, barra invertida, o próprio login) vira o Hoje.
 */
export function sanitizarVolta(valor: string | null | undefined): string {
  if (typeof valor !== "string" || !valor.startsWith("/")) return PADRAO
  if (valor.startsWith("//") || valor.includes("\\")) return PADRAO
  if (/[\u0000-\u001f]/.test(valor)) return PADRAO
  const caminho = valor.split(/[?#]/)[0]
  if (caminho === "/login") return PADRAO
  return valor
}

/** `/login?volta=<rota>`; sem rota interna válida (ou se já for o login) vai só para `/login`. */
export function urlLogin(rota: string): string {
  const volta = sanitizarVolta(rota)
  if (volta === PADRAO && rota !== PADRAO) return "/login"
  return `/login?volta=${encodeURIComponent(volta).replace(/%2F/g, "/")}`
}

/** Telas que mostram dados de uma loja: o admin precisa ter escolhido uma para abri-las. */
const PREFIXOS_DE_LOJA = ["/hoje", "/kanban", "/conversas", "/onboarding", "/simulador", "/desempenho", "/configuracoes"]

export function ehRotaDeLoja(pathname: string): boolean {
  return PREFIXOS_DE_LOJA.some((p) => pathname === p || pathname.startsWith(`${p}/`))
}
