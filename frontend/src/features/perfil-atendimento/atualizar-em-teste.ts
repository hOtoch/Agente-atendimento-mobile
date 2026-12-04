import { useEffect, useRef } from "react"

/** De quanto em quanto tempo a tela busca o estado enquanto o teste automático roda. */
export const INTERVALO_TESTE_MS = 15_000

/**
 * Enquanto `emTeste` for verdadeiro chama `atualizar` a cada 15 s. Para sozinho quando a situação
 * sai de "em teste" e quando o componente sai da tela.
 */
export function useAtualizarEmTeste(emTeste: boolean, atualizar: () => void) {
  const ultima = useRef(atualizar)
  useEffect(() => {
    ultima.current = atualizar
  })
  useEffect(() => {
    if (!emTeste) return
    const id = setInterval(() => ultima.current(), INTERVALO_TESTE_MS)
    return () => clearInterval(id)
  }, [emTeste])
}
