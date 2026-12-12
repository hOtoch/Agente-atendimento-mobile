import { Selo } from "@/components/ui/selo"
import { cn } from "@/lib/utils"

import { ROTULO_SITUACAO, TOM_SITUACAO, type SituacaoApontamento } from "./tipos"

/** Selo da situação de um apontamento: "Apontado · em análise", "Virou regra", "Não é erro" ou "Já resolvido". */
export function SeloApontamento({ situacao, className }: { situacao: SituacaoApontamento; className?: string }) {
  return (
    <Selo tom={TOM_SITUACAO[situacao]} className={cn("text-xs", className)}>
      {ROTULO_SITUACAO[situacao]}
    </Selo>
  )
}
