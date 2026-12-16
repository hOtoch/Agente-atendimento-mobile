"use client"

import { useCallback } from "react"

import { lerRegrasEquipe } from "@/features/apontamentos/api"
import type { Cliente } from "@/features/onboarding/grades"
import { useCarga } from "@/features/qualidade/use-carga"

import { corpoParaForm as followupParaForm } from "./followup"
import { respostaValida } from "./horario-ia"
import {
  resumoAcessos,
  resumoComandos,
  resumoFollowup,
  resumoHorario,
  resumoIndicacao,
  resumoRegras,
  resumoRetorno,
  type Resumo,
} from "./resumos"
import { contarComAcesso, lerEquipe } from "./use-acessos"

export type ResumoAjuste = { resumo: Resumo | null; falhou: boolean; recarregar: () => void }

/**
 * Lê o mesmo dado do painel (um GET leve) e o transforma no estado do bloco. `lerDados` devolve `null`
 * em falha; `recarregar` refaz a leitura (a grade chama depois de cada gravação do painel).
 */
function useResumoDe<T>(lerDados: () => Promise<T | null>, resumir: (dados: T) => Resumo, chave: string): ResumoAjuste {
  const carga = useCarga(lerDados, chave)
  return {
    resumo: carga.dados === null ? null : resumir(carga.dados),
    falhou: carga.status === "erro",
    recarregar: carga.recarregar,
  }
}

export function useResumoHorario(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useCallback(async () => {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/config/horario-ia", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && respostaValida(data) ? data.modo : null
  }, [cliente, lojaId])
  return useResumoDe(ler, resumoHorario, `horario|${lojaId}`)
}

function useLerFollowup(cliente: Cliente, lojaId: string) {
  return useCallback(async () => {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/config/followup", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? followupParaForm(data) : null
  }, [cliente, lojaId])
}

export function useResumoFollowup(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useLerFollowup(cliente, lojaId)
  return useResumoDe(ler, (f) => resumoFollowup(f.ligado === "sim"), `followup|${lojaId}`)
}

export function useResumoRetorno(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useLerFollowup(cliente, lojaId)
  return useResumoDe(ler, (f) => resumoRetorno(Number(f.retorno_ia_minutos), f.ia_nunca_volta), `retorno|${lojaId}`)
}

function useLerPerfil(cliente: Cliente, lojaId: string) {
  return useCallback(async () => {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/config/perfil", {
      params: { path: { loja_id: lojaId } },
    })
    // Loja sem perfil gravado: a API devolve vazio (nada configurado ainda), não é falha.
    return response.ok ? { perfil: data ?? null } : null
  }, [cliente, lojaId])
}

export function useResumoIndicacao(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useLerPerfil(cliente, lojaId)
  return useResumoDe(ler, ({ perfil }) => resumoIndicacao(perfil?.programa_indicacao ?? null), `indicacao|${lojaId}`)
}

export function useResumoComandos(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useLerPerfil(cliente, lojaId)
  return useResumoDe(ler, ({ perfil }) => resumoComandos(perfil?.comandos_cliente_ativos ?? true), `comandos|${lojaId}`)
}

export function useResumoRegras(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useCallback(async () => (await lerRegrasEquipe(lojaId, cliente))?.length ?? null, [cliente, lojaId])
  return useResumoDe(ler, resumoRegras, `regras|${lojaId}`)
}

export function useResumoAcessos(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useCallback(() => lerEquipe(cliente, lojaId), [cliente, lojaId])
  return useResumoDe(
    ler,
    (equipe) => {
      const { com, total } = contarComAcesso(equipe)
      return resumoAcessos(com, total)
    },
    `acessos|${lojaId}`,
  )
}
