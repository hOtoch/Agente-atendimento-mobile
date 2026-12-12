import { NextResponse } from "next/server"
import type { NextRequest } from "next/server"

import { COOKIE_SESSAO } from "@/lib/sessao/cookie"
import { ROTA_ENTRADA } from "@/lib/sessao/volta"

/**
 * Raiz `/`: quem já tem o cookie de sessão vai direto ao painel, sem ver a landing nem por um instante.
 * Só olha se o cookie existe (a validade quem confere é a guarda do painel, em `/inicio`).
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has(COOKIE_SESSAO)) {
    return NextResponse.redirect(new URL(ROTA_ENTRADA, request.url))
  }
  return NextResponse.next()
}

export const config = { matcher: "/" }
