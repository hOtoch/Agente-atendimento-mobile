"use client"

import { useCallback, useEffect, useState } from "react"

import { Interruptor } from "@/components/ui/interruptor"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { DialogoConfirmacao } from "@/features/lojas/dialogo-confirmacao"
import type { components } from "@/lib/api/schema"

type EstadoIa = components["schemas"]["IaLojaSchema"]

const ERRO_SALVAR = "Não foi possível salvar. Tente de novo."

/** Por que o interruptor está travado (só a equipe mexe nisso), ou `null` quando o dono decide. */
function motivoTravado(situacao: EstadoIa["situacao"]): string | null {
  if (situacao === "suspenso") return "Suspensa pela equipe"
  if (situacao === "aguardando_onboarding" || situacao === "aguardando_liberacao") {
    return "Aguardando liberação da equipe"
  }
  return null
}

/**
 * "IA atendendo" no topo de Ajustes: o dono liga e desliga a IA da loja. Desligar pede confirmação;
 * ligar não. Falha ao salvar mantém o estado anterior. Loja suspensa ou ainda sem liberação fica travada.
 */
export function IaLoja({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const toast = useToast()
  const [estado, setEstado] = useState<EstadoIa | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [confirmando, setConfirmando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/ia", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (ativo && response.ok && data) setEstado(data)
      })
      .catch(() => undefined)
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  const salvar = useCallback(
    async (pausada: boolean) => {
      setSalvando(true)
      try {
        const { data, response } = await cliente.PUT("/lojas/{loja_id}/ia", {
          params: { path: { loja_id: lojaId } },
          body: { pausada },
        })
        if (response.ok && data) {
          setEstado(data)
          toast.sucesso(pausada ? "IA desligada." : "IA ligada.")
        } else {
          toast.erro(ERRO_SALVAR)
        }
      } catch {
        toast.erro(ERRO_SALVAR)
      } finally {
        setSalvando(false)
        setConfirmando(false)
      }
    },
    [cliente, lojaId, toast],
  )

  if (estado === null) return null
  const motivo = motivoTravado(estado.situacao)

  return (
    <div data-slot="ia-loja" className="flex flex-col items-start gap-1">
      <div className="flex items-center gap-3">
        <span className="text-sm font-medium text-foreground">IA atendendo</span>
        <Interruptor
          rotulo="IA atendendo"
          marcado={estado.ligada}
          desabilitado={motivo !== null}
          ocupado={salvando}
          aoMudar={(ligar) => (ligar ? void salvar(false) : setConfirmando(true))}
        />
      </div>
      {motivo ? <span className="text-xs text-muted-foreground">{motivo}</span> : null}
      {confirmando ? (
        <DialogoConfirmacao
          titulo="Desligar a IA?"
          descricao="Os clientes ficam sem resposta automática até você religar."
          confirmar="Desligar"
          enviando={salvando}
          onConfirmar={() => void salvar(true)}
          onFechar={() => setConfirmando(false)}
        />
      ) : null}
    </div>
  )
}
