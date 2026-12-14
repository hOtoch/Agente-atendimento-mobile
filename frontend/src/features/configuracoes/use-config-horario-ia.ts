"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"

import {
  corpoParaForm,
  distribuirErros,
  formParaCorpo,
  respostaValida,
  temErros,
  validarForm,
  type ErrosHorarioIa,
  type FormHorarioIa,
} from "./horario-ia"

export type ResultadoSalvarHorario =
  | { ok: true }
  | { ok: false; erros: ErrosHorarioIa; gerais: string[]; rede: boolean }

const ERRO_CARGA = "Não foi possível carregar o horário da IA."

/** Horário da IA da loja: carrega o último salvo e salva o corpo completo (o PUT nunca é parcial). */
export function useConfigHorarioIa(cliente: Cliente, lojaId: string) {
  const [salvo, setSalvo] = useState<FormHorarioIa | null>(null)
  const ultimo = useRef<FormHorarioIa | null>(null)
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/horario-ia", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !respostaValida(data)) {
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
    async (proposto: FormHorarioIa): Promise<ResultadoSalvarHorario> => {
      const base = ultimo.current
      if (!base) return { ok: false, erros: { porDia: {} }, gerais: [], rede: false }
      const locais = validarForm(proposto)
      if (temErros(locais)) return { ok: false, erros: locais, gerais: [], rede: false }
      setSalvando(true)
      try {
        const { data, response, error } = await cliente.PUT("/lojas/{loja_id}/config/horario-ia", {
          params: { path: { loja_id: lojaId } },
          body: formParaCorpo(proposto, base),
        })
        if (response.ok) {
          const novo = respostaValida(data) ? corpoParaForm(data) : proposto
          ultimo.current = novo
          setSalvo(novo)
          return { ok: true }
        }
        const lista = errosDoCorpo(error)
        if (!lista) {
          return { ok: false, erros: { porDia: {} }, gerais: ["Não foi possível salvar. Tente de novo."], rede: false }
        }
        return { ok: false, ...distribuirErros(lista), rede: false }
      } catch {
        return { ok: false, erros: { porDia: {} }, gerais: [], rede: true }
      } finally {
        setSalvando(false)
      }
    },
    [cliente, lojaId],
  )

  return { salvo, falha, salvando, salvar }
}

export type ConfigHorarioIa = ReturnType<typeof useConfigHorarioIa>
