"use client"

import { UserRoundPen } from "lucide-react"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { api } from "@/lib/api"

import { useAtualizarEmTeste } from "./atualizar-em-teste"
import { FormularioPerfil } from "./formulario-perfil"
import type { Cliente, EnvioPerfil, EstadoPerfil } from "./tipos"
import { VersaoDoPerfil } from "./versao-do-perfil"

const BASE = "/lojas/{loja_id}/perfil-atendimento"

/**
 * Página "Como sua IA atende" (Configurações): a situação do perfil de atendimento da loja, as
 * respostas e o texto exato que a IA recebe. O dono não edita: refaz o questionário, e a nova
 * versão é testada sozinha (aprovada ou recusada em alguns minutos, com a página se atualizando).
 */
export function PerfilAtendimento({
  lojaId,
  cliente = api,
}: {
  lojaId: string
  cliente?: Cliente
}) {
  const toast = useToast()
  const [estado, setEstado] = useState<EstadoPerfil | null>(null)
  const [falha, setFalha] = useState(false)
  const [carregando, setCarregando] = useState(true)
  const [editando, setEditando] = useState(false)
  const [trocando, setTrocando] = useState(false)

  // Cada `tentativa` busca o estado de novo (botões "Atualizar" e "Tentar de novo").
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let ativo = true
    cliente
      .GET(BASE, { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (response.ok && data) setEstado(data)
        else setFalha(true)
        setCarregando(false)
      })
      .catch(() => {
        if (!ativo) return
        setFalha(true)
        setCarregando(false)
      })
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, tentativa])

  // Em teste, busca o estado de novo a cada 15 s, sem piscar a tela, até sair de "em teste".
  useAtualizarEmTeste(estado?.em_andamento?.situacao === "em_teste", () =>
    setTentativa((n) => n + 1),
  )

  function carregar() {
    setCarregando(true)
    setFalha(false)
    setTentativa((n) => n + 1)
  }

  async function alternar(ligar: boolean) {
    setTrocando(true)
    try {
      const { data, response } = await cliente.POST(
        ligar ? `${BASE}/ativar` : `${BASE}/desativar`,
        { params: { path: { loja_id: lojaId } } },
      )
      if (response.ok && data) {
        setEstado(data)
        toast.sucesso(ligar ? "Perfil ligado." : "A IA voltou ao padrão da Power.")
      } else {
        toast.erro("Não foi possível mudar o perfil. Tente de novo.")
      }
    } catch {
      toast.erro("Não foi possível mudar o perfil. Verifique a conexão e tente de novo.")
    } finally {
      setTrocando(false)
    }
  }

  function aoEnviado(novo: EnvioPerfil) {
    setEstado(novo)
    setEditando(false)
    toast.sucesso("Perfil enviado. O teste começou.")
  }

  if (carregando && !estado) {
    return <Skeleton aria-busy="true" className="h-40 w-full" />
  }
  if (falha && !estado) {
    return (
      <div role="alert" className="flex flex-col items-start gap-3 text-sm text-danger">
        <p>Não foi possível carregar o perfil de atendimento.</p>
        <Button variant="outline" onClick={() => carregar()}>
          Tentar de novo
        </Button>
      </div>
    )
  }
  if (!estado) return null

  const { vigente, em_andamento: emAndamento } = estado
  const usandoPerfil = estado.ativo && vigente !== null
  // Refazer parte do perfil que vale; sem ele, da versão mais recente.
  const base = vigente ?? emAndamento

  if (editando) {
    return (
      <FormularioPerfil
        cliente={cliente}
        lojaId={lojaId}
        inicial={base?.respostas}
        aoEnviado={aoEnviado}
        aoCancelar={() => setEditando(false)}
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {base === null ? (
        <EmptyState
          icon={UserRoundPen}
          title="A IA atende no padrão da Power"
          description="Responda às perguntas para a IA falar com a voz da sua equipe sem mudar o método de vendas."
          action={<Button onClick={() => setEditando(true)}>Montar o perfil</Button>}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>
              <h2>Situação</h2>
            </CardTitle>
            <CardDescription>
              {usandoPerfil
                ? `A IA atende com o perfil da sua loja (versão ${vigente.numero}).`
                : vigente
                  ? "A IA atende no padrão da Power: o perfil aprovado da sua loja está desativado."
                  : "A IA atende no padrão da Power."}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={() => setEditando(true)}>
                Refazer
              </Button>
              {vigente ? (
                <Button
                  variant={usandoPerfil ? "outline" : "default"}
                  disabled={trocando}
                  onClick={() => void alternar(!usandoPerfil)}
                >
                  {usandoPerfil ? "Desativar" : "Ativar"}
                </Button>
              ) : null}
              {emAndamento?.situacao === "em_teste" ? (
                <Button variant="outline" disabled={carregando} onClick={() => carregar()}>
                  Atualizar
                </Button>
              ) : null}
            </div>
          </CardContent>
        </Card>
      )}

      {emAndamento ? <VersaoDoPerfil versao={emAndamento} titulo="Versão mais nova" /> : null}
      {vigente ? <VersaoDoPerfil versao={vigente} titulo="Perfil aprovado" /> : null}
    </div>
  )
}
