"use client"

import { useCallback, useEffect, useMemo, useState } from "react"

import { api } from "@/lib/api"

import * as servico from "./api"
import type { Cliente } from "./api"
import type { Apontamento, ResultadoAcao } from "./tipos"

export type ControleApontamentos = {
  /** Os apontamentos de cada mensagem (vários vendedores podem apontar a mesma). */
  porMensagem: ReadonlyMap<string, Apontamento[]>
  apontar: (mensagemId: string, correcao: string, motivo: string | null) => Promise<ResultadoAcao>
  editar: (id: string, correcao: string, motivo: string | null) => Promise<ResultadoAcao>
  retirar: (id: string) => Promise<ResultadoAcao>
  /** Busca de novo (ex.: a equipe decidiu enquanto a tela estava aberta). */
  recarregar: () => void
}

type Carga = { chave: string; itens: Apontamento[] }

/**
 * Os apontamentos de uma conversa e as ações da loja (apontar, editar, retirar).
 * Sem `lojaId` ou `conversaId` não busca nada (a conversa do simulador só existe depois da 1ª resposta).
 */
export function useApontamentos(
  lojaId: string | null | undefined,
  conversaId: string | null | undefined,
  cliente: Cliente = api,
): ControleApontamentos {
  const chave = lojaId && conversaId ? `${lojaId}/${conversaId}` : null
  const [carga, setCarga] = useState<Carga | null>(null)
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    if (!lojaId || !conversaId || !chave) return
    let vigente = true
    servico
      .listarDaConversa(lojaId, conversaId, cliente)
      .then((itens) => {
        if (vigente && itens) setCarga({ chave, itens })
      })
      .catch(() => undefined)
    return () => {
      vigente = false
    }
  }, [lojaId, conversaId, chave, cliente, tentativa])

  const itens = useMemo(() => (carga && carga.chave === chave ? carga.itens : []), [carga, chave])
  const recarregar = useCallback(() => setTentativa((t) => t + 1), [])

  const mudar = useCallback(
    (fn: (atuais: Apontamento[]) => Apontamento[]) => {
      if (!chave) return
      setCarga((c) => ({ chave, itens: fn(c && c.chave === chave ? c.itens : []) }))
    },
    [chave],
  )

  const porMensagem = useMemo(() => {
    const mapa = new Map<string, Apontamento[]>()
    for (const a of itens) {
      if (!a.mensagem_id) continue
      mapa.set(a.mensagem_id, [...(mapa.get(a.mensagem_id) ?? []), a])
    }
    return mapa
  }, [itens])

  const aposAcao = useCallback(
    (r: servico.RespostaApontamento, aplicar: (a: Apontamento | undefined) => void): ResultadoAcao => {
      if (r.resultado.ok) aplicar(r.apontamento)
      else if (r.resultado.travado) recarregar()
      return r.resultado
    },
    [recarregar],
  )

  return {
    porMensagem,
    recarregar,
    apontar: async (mensagemId, correcao, motivo) => {
      if (!lojaId) return { ok: false, campos: {}, mensagem: "Loja não identificada.", travado: false }
      const r = await servico.apontar(lojaId, mensagemId, correcao, motivo, cliente)
      return aposAcao(r, (novo) => novo && mudar((atuais) => [novo, ...atuais]))
    },
    editar: async (id, correcao, motivo) => {
      if (!lojaId) return { ok: false, campos: {}, mensagem: "Loja não identificada.", travado: false }
      const r = await servico.editar(lojaId, id, correcao, motivo, cliente)
      return aposAcao(r, (novo) => novo && mudar((atuais) => atuais.map((a) => (a.id === id ? novo : a))))
    },
    retirar: async (id) => {
      if (!lojaId) return { ok: false, campos: {}, mensagem: "Loja não identificada.", travado: false }
      const r = await servico.retirar(lojaId, id, cliente)
      return aposAcao(r, () => mudar((atuais) => atuais.filter((a) => a.id !== id)))
    },
  }
}
