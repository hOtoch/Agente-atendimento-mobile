import { useEffect, useRef } from "react"

/** Salva o que o passo tem na tela; `true` só se salvou sem erro (a aba pode avançar). */
export type SalvarAba = () => Promise<boolean>

/** Quem hospeda o passo (o onboarding em abas) recebe o salvar dele: `null` desregistra. */
export type RegistrarSalvar = (id: string, salvar: SalvarAba | null) => void

/**
 * Expõe o `salvar` do passo ao rodapé "Salvar e continuar" do onboarding.
 * Sem `registrar` (passo usado sozinho), nada acontece e o passo mostra o próprio botão Salvar.
 * O registro vale enquanto o passo está montado; a função registrada sempre chama a versão mais recente.
 */
export function useRegistrarSalvar(
  registrar: RegistrarSalvar | undefined,
  id: string,
  salvar: SalvarAba,
) {
  const ultimo = useRef(salvar)
  useEffect(() => {
    ultimo.current = salvar
  })
  useEffect(() => {
    registrar?.(id, () => ultimo.current())
    return () => registrar?.(id, null)
  }, [registrar, id])
}
