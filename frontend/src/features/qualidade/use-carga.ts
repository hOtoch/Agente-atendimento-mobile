"use client"

import { useCallback, useEffect, useRef, useState } from "react"

export type StatusCarga = "carregando" | "pronto" | "erro"

type Resultado<T> = { chave: string; erro: boolean; dados: T | null }

/**
 * Busca um dado ao trocar a `chave`. Ao trocar o filtro mantém a resposta anterior na tela
 * (`atualizando`), sem voltar ao esqueleto; só a primeira carga (ou a de depois de um erro) mostra esqueleto.
 * `buscar` devolve `null` em falha (quem busca já registra o motivo).
 */
export function useCarga<T>(buscar: () => Promise<T | null>, chave: string, ativo = true) {
  const [tentativa, setTentativa] = useState(0)
  const [resultado, setResultado] = useState<Resultado<T> | null>(null)
  const chaveCompleta = `${chave}|${tentativa}`
  const buscarRef = useRef(buscar)
  useEffect(() => {
    buscarRef.current = buscar
  })

  useEffect(() => {
    if (!ativo) return
    let vigente = true
    const registrar = (dados: T | null) =>
      setResultado((anterior) => ({
        chave: chaveCompleta,
        erro: dados === null,
        dados: dados ?? anterior?.dados ?? null,
      }))
    buscarRef
      .current()
      .then((dados) => {
        if (vigente) registrar(dados)
      })
      .catch(() => {
        if (vigente) registrar(null)
      })
    return () => {
      vigente = false
    }
  }, [chaveCompleta, ativo])

  const recarregar = useCallback(() => setTentativa((t) => t + 1), [])

  const atual = resultado?.chave === chaveCompleta
  const status: StatusCarga = atual
    ? resultado.erro
      ? "erro"
      : "pronto"
    : resultado?.dados && !resultado.erro
      ? "pronto"
      : "carregando"

  return {
    status,
    dados: status === "pronto" ? (resultado?.dados ?? null) : null,
    atualizando: status === "pronto" && !atual,
    recarregar,
  }
}
