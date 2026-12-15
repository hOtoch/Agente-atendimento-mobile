"use client"

import { useEffect, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import type { components } from "@/lib/api/schema"

type PerfilGravado = components["schemas"]["PerfilSchema"]

/** Explicação do "?" (o título do painel a mostra ao lado do nome). */
export const AJUDA_COMANDOS =
  "Permite que o cliente reinicie a conversa (/reset) ou devolva o atendimento à IA (/ia) pelo próprio canal. Em produção, desligue para não perder o histórico."

/**
 * Painel do ajuste (sem cartão nem título): o cliente pode digitar `/reset` e `/ia` na conversa
 * (salva ao marcar, o perfil inteiro com só esse campo alterado).
 */
export function ComandosPainel({
  cliente,
  lojaId,
  onSalvo,
}: {
  cliente: Cliente
  lojaId: string
  onSalvo?: () => void
}) {
  const toast = useToast()
  const [perfil, setPerfil] = useState<PerfilGravado | null | undefined>(undefined)
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    const erroCarga = "Não foi possível carregar esta opção."
    cliente
      .GET("/lojas/{loja_id}/config/perfil", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok) setFalha(erroCarga)
        else setPerfil(data ?? null)
      })
      .catch(() => ativo && setFalha(erroCarga))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  async function alterar(ativos: boolean) {
    if (!perfil) return
    setSalvando(true)
    try {
      const { response } = await cliente.PUT("/lojas/{loja_id}/config/perfil", {
        params: { path: { loja_id: lojaId } },
        body: { ...perfil, comandos_cliente_ativos: ativos },
      })
      if (response.ok) {
        setPerfil({ ...perfil, comandos_cliente_ativos: ativos })
        toast.sucesso(ativos ? "Comandos do cliente ligados." : "Comandos do cliente desligados.")
        onSalvo?.()
      } else {
        toast.erro("Não foi possível salvar. Tente de novo.")
      }
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
    } finally {
      setSalvando(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Badge variant="outline" className="self-start">
        Só para testes
      </Badge>
      {falha ? (
        <p role="alert" className="text-sm text-danger">
          {falha}
        </p>
      ) : perfil === undefined ? (
        <Skeleton aria-busy="true" className="h-6 w-full" />
      ) : (
        <Checkbox
          rotulo="Aceitar /reset e /ia digitados pelo cliente"
          descricao={
            perfil === null
              ? "Preencha os dados da loja no onboarding primeiro."
              : "Desligado, o texto segue como mensagem comum."
          }
          checked={perfil?.comandos_cliente_ativos ?? true}
          disabled={perfil === null || salvando}
          onCheckedChange={(marcado) => void alterar(marcado)}
        />
      )}
    </div>
  )
}
