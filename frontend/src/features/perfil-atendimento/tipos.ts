import type { components } from "@/lib/api/schema"

export type { Cliente } from "@/features/onboarding/grades"

type Schemas = components["schemas"]

export type EstadoPerfil = Schemas["EstadoPerfilSchema"]
export type VersaoPerfil = Schemas["VersaoPerfilSchema"]
export type EnvioPerfil = Schemas["EnvioPerfilSchema"]
export type RespostasAtendimento = Schemas["RespostasAtendimentoSchema"]
export type SituacaoPerfil = Schemas["SituacaoPerfil"]
