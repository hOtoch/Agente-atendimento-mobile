import type { LojaAdmin } from "@/lib/sessao"

export const ID_A = "00000000-0000-4000-8000-0000000000a1"
export const ID_B = "00000000-0000-4000-8000-0000000000b2"
export const ID_C = "00000000-0000-4000-8000-0000000000c3"

/** Três lojas nas situações que a tela precisa distinguir (dados fictícios). */
export function lojasFicticias(): LojaAdmin[] {
  return [
    {
      id: ID_A,
      nome: "Loja Alfa",
      email_dono: "alfa@exemplo.com",
      situacao: "aguardando_liberacao",
      enviado_em: "2026-12-05T15:00:00Z",
      perfil_em_uso: 3,
      ia_pausada: false,
      erp_atencao: false,
    },
    {
      id: ID_B,
      nome: "Loja Beta",
      email_dono: "beta@exemplo.com",
      situacao: "liberado",
      enviado_em: "2026-11-20T15:00:00Z",
      perfil_em_uso: null,
      ia_pausada: false,
      erp_atencao: false,
    },
    {
      id: ID_C,
      nome: "Loja Gama",
      email_dono: null,
      situacao: "aguardando_onboarding",
      enviado_em: null,
      perfil_em_uso: null,
      ia_pausada: false,
      erp_atencao: false,
    },
  ]
}
