"use client"

import { useCallback, useEffect, useState } from "react"

import { useCarga } from "@/features/qualidade/use-carga"
import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"

import {
  corpoParaForm,
  distribuirErros,
  formParaCorpo,
  resumoHorarioLoja,
  respostaValida,
  semErros,
  temErros,
  validarForm,
  type ErrosHorarioLoja,
  type FormHorarioLoja,
  type RespostaHorarioLoja,
} from "./horario-loja"
import type { Resumo } from "./resumos"
import type { ResumoAjuste } from "./use-resumos"

export type ResultadoSalvarHorarioLoja =
  | { ok: true }
  | { ok: false; erros: ErrosHorarioLoja; gerais: string[]; rede: boolean }

const ERRO_CARGA = "Não foi possível carregar o horário da loja."

/** Horário da loja (grade + observação): carrega o salvo e salva o corpo completo. */
export function useConfigHorarioLoja(cliente: Cliente, lojaId: string) {
  const [salvo, setSalvo] = useState<FormHorarioLoja | null>(null)
  const [textoAntigo, setTextoAntigo] = useState<string | null>(null)
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/horario-loja", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !respostaValida(data)) {
          setFalha(ERRO_CARGA)
          return
        }
        setSalvo(corpoParaForm(data))
        setTextoAntigo(data.texto_antigo ?? null)
      })
      .catch(() => ativo && setFalha(ERRO_CARGA))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  const salvar = useCallback(
    async (proposto: FormHorarioLoja): Promise<ResultadoSalvarHorarioLoja> => {
      const locais = validarForm(proposto)
      if (temErros(locais)) return { ok: false, erros: locais, gerais: [], rede: false }
      setSalvando(true)
      try {
        const { data, response, error } = await cliente.PUT("/lojas/{loja_id}/config/horario-loja", {
          params: { path: { loja_id: lojaId } },
          body: formParaCorpo(proposto),
        })
        if (response.ok) {
          setSalvo(respostaValida(data) ? corpoParaForm(data) : proposto)
          setTextoAntigo(respostaValida(data) ? (data.texto_antigo ?? null) : null)
          return { ok: true }
        }
        const lista = errosDoCorpo(error)
        if (!lista) {
          return { ok: false, erros: semErros(), gerais: ["Não foi possível salvar. Tente de novo."], rede: false }
        }
        return { ok: false, ...distribuirErros(lista), rede: false }
      } catch {
        return { ok: false, erros: semErros(), gerais: [], rede: true }
      } finally {
        setSalvando(false)
      }
    },
    [cliente, lojaId],
  )

  return { salvo, textoAntigo, falha, salvando, salvar }
}

export type ConfigHorarioLoja = ReturnType<typeof useConfigHorarioLoja>

/** Bloco "Horário da loja" em Ajustes: o resumo da grade salva, ou "Não cadastrado". */
export function useResumoHorarioLoja(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useCallback(async (): Promise<RespostaHorarioLoja | null> => {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/config/horario-loja", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && respostaValida(data) ? data : null
  }, [cliente, lojaId])
  const carga = useCarga(ler, `horario-loja|${lojaId}`)
  const resumo: Resumo | null =
    carga.dados === null
      ? null
      : carga.dados.cadastrado
        ? { estado: resumoHorarioLoja(true, corpoParaForm(carga.dados).dias), tom: "neutro" }
        : { estado: resumoHorarioLoja(false, []), tom: "atencao" }
  return { resumo, falhou: carga.status === "erro", recarregar: carga.recarregar }
}
