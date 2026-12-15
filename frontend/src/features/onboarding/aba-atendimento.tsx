"use client"

import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import {
  FormularioPerfil,
  VersaoDoPerfil,
  type EstadoPerfil,
} from "@/features/perfil-atendimento"

import type { Cliente } from "./grades"

const ROTA = "/lojas/{loja_id}/perfil-atendimento"

/**
 * Aba opcional "Como sua loja atende": o mesmo questionário da página
 * "Como sua IA atende" (Configurações). Enviar, com o aceite marcado, cria uma versão que vale na hora;
 * pular não impede o envio do onboarding. `aoEnviado` recarrega o estado, que marca a aba como preenchida.
 */
export function AbaAtendimento({
  cliente,
  lojaId,
  aoEnviado,
}: {
  cliente: Cliente
  lojaId: string
  aoEnviado: () => void
}) {
  const [estado, setEstado] = useState<EstadoPerfil | null>(null)
  const [falha, setFalha] = useState(false)
  const [tentativa, setTentativa] = useState(0)
  const [editando, setEditando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET(ROTA, { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (response.ok && data) setEstado(data)
        else setFalha(true)
      })
      .catch(() => {
        if (ativo) setFalha(true)
      })
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, tentativa])

  function enviado(novo: EstadoPerfil) {
    setEstado(novo)
    setEditando(false)
    aoEnviado()
  }

  if (falha && !estado) {
    return (
      <div role="alert" className="flex flex-col items-start gap-3 text-sm text-danger">
        <p>Não foi possível carregar o perfil de atendimento.</p>
        <Button
          variant="outline"
          onClick={() => {
            setFalha(false)
            setTentativa((n) => n + 1)
          }}
        >
          Tentar de novo
        </Button>
      </div>
    )
  }
  if (!estado) return <Skeleton aria-busy="true" className="h-40 w-full" />

  const { vigente, recusada } = estado
  const base = vigente ?? recusada

  if (base === null || editando) {
    return (
      <FormularioPerfil
        cliente={cliente}
        lojaId={lojaId}
        textoAceite={estado.texto_aceite}
        inicial={base?.respostas}
        aoEnviado={enviado}
        aoCancelar={base ? () => setEditando(false) : undefined}
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {recusada ? <VersaoDoPerfil versao={recusada} titulo="Versão recusada" /> : null}
      {vigente ? (
        <VersaoDoPerfil
          versao={vigente}
          titulo="Perfil em uso"
          desativado={!estado.ativo}
        />
      ) : null}
      <div>
        <Button variant="outline" onClick={() => setEditando(true)}>
          Refazer
        </Button>
      </div>
    </div>
  )
}
