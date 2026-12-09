"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import { errosPorCampo } from "@/features/onboarding/formulario"
import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"

import { corpoParaForm, formParaCorpo, validarForm, type ErrosFollowup, type FormFollowup } from "./followup"

export type ResultadoSalvar =
  | { ok: true }
  | { ok: false; erros: ErrosFollowup; gerais: string[]; rede: boolean }

const ERRO_CARGA = "Não foi possível carregar a configuração de follow-up."

/**
 * Configuração de follow-up da loja: guarda o último salvo e salva por partes.
 * `salvar(parcial)` manda `{...ultimoSalvo, ...parcial}` (o PUT é sempre o corpo completo):
 * o interruptor e o cartão do retorno da IA não levam edições pendentes dos detalhes.
 */
export function useConfigFollowup(cliente: Cliente, lojaId: string) {
  const [salvo, setSalvo] = useState<FormFollowup | null>(null)
  const ultimo = useRef<FormFollowup | null>(null)
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/followup", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) {
          setFalha(ERRO_CARGA)
          return
        }
        const form = corpoParaForm(data)
        ultimo.current = form
        setSalvo(form)
      })
      .catch(() => ativo && setFalha(ERRO_CARGA))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  const salvar = useCallback(
    async (parcial: Partial<FormFollowup>): Promise<ResultadoSalvar> => {
      const base = ultimo.current
      if (!base) return { ok: false, erros: {}, gerais: [], rede: false }
      const proposto: FormFollowup = { ...base, ...parcial }
      const locais = validarForm(proposto)
      if (Object.keys(locais).length > 0) return { ok: false, erros: locais, gerais: [], rede: false }
      setSalvando(true)
      try {
        const { response, error } = await cliente.PUT("/lojas/{loja_id}/config/followup", {
          params: { path: { loja_id: lojaId } },
          body: formParaCorpo(proposto),
        })
        if (response.ok) {
          ultimo.current = proposto
          setSalvo(proposto)
          return { ok: true }
        }
        const r = errosPorCampo(error)
        const textos = (errosDoCorpo(error) ?? []).filter((e) => /^textos_etapas\.\w+$/.test(e.caminho))
        return {
          ok: false,
          erros: {
            ...(r.campos as ErrosFollowup),
            ...Object.fromEntries(textos.map((e) => [e.caminho, e.mensagem])),
          },
          gerais: r.gerais.filter((g) => !textos.some((e) => e.mensagem === g)),
          rede: false,
        }
      } catch {
        return { ok: false, erros: {}, gerais: [], rede: true }
      } finally {
        setSalvando(false)
      }
    },
    [cliente, lojaId],
  )

  return { salvo, falha, salvando, salvar }
}

export type ConfigFollowup = ReturnType<typeof useConfigFollowup>
