"use client"

import { Info, Lock, Store } from "lucide-react"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { useSessao, type LojaAdmin } from "@/lib/sessao"

import { DialogoSenha, type SenhaProvisoria } from "./dialogo-senha"
import { DialogoLiberar, DialogoRedefinirSenha, DialogoSuspender } from "./dialogos-ia"
import { ListaLojas, type AcaoLoja } from "./lista-lojas"
import { DialogoNovaLoja } from "./nova-loja"
import { DialogoPerfil } from "./perfil-analise"

type Dialogo =
  | { tipo: "nova" }
  | { tipo: "liberar" | "suspender" | "redefinir" | "perfil"; loja: LojaAdmin }
  | { tipo: "senha"; dados: SenhaProvisoria }

/**
 * Página `/lojas` (só admin): lista as lojas e faz a operação que antes era comando na VPS. A API do admin
 * nem é chamada para os outros (o servidor responde 403 de qualquer jeito). Depois de cada ação a lista
 * recarrega (`recarregarLojas`).
 */
export function PaginaLojas() {
  const { admin, lojasDoAdmin, escolherLoja, recarregarLojas } = useSessao()
  const router = useRouter()
  const params = useSearchParams()
  const [dialogo, setDialogo] = useState<Dialogo | null>(null)

  if (!admin) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title="Lojas" />
        <EmptyState
          icon={Lock}
          title="Acesso só para o admin"
          description="Esta tela é do admin da plataforma."
        />
      </div>
    )
  }

  function agir(acao: AcaoLoja, loja: LojaAdmin) {
    if (acao === "abrir") {
      escolherLoja(loja.id)
      router.push("/kanban")
      return
    }
    setDialogo({ tipo: acao, loja })
  }

  async function concluir(depois: Dialogo | null = null) {
    await recarregarLojas()
    setDialogo(depois)
  }

  const fechar = () => setDialogo(null)
  const mostrarSenha = (titulo: string) => (email: string, senha: string) =>
    concluir({ tipo: "senha", dados: { titulo, email, senha } })

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Lojas" description="Libere a IA, crie lojas e abra os dados de cada uma.">
        <Button onClick={() => setDialogo({ tipo: "nova" })}>Nova loja</Button>
      </PageHeader>

      {params.get("aviso") === "escolha-loja" ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-border bg-card p-3 text-sm text-foreground"
        >
          <Info aria-hidden className="size-4 shrink-0 text-muted-foreground" />
          Escolha uma loja para ver conversas, kanban, desempenho e configurações.
        </div>
      ) : null}

      {lojasDoAdmin.length === 0 ? (
        <EmptyState
          icon={Store}
          title="Nenhuma loja cadastrada"
          description="Crie a primeira loja para liberar a IA."
        />
      ) : (
        <ListaLojas lojas={lojasDoAdmin} onAcao={agir} />
      )}

      {dialogo?.tipo === "nova" ? (
        <DialogoNovaLoja onCriada={mostrarSenha("Loja criada")} onFechar={fechar} />
      ) : null}
      {dialogo?.tipo === "liberar" ? (
        <DialogoLiberar loja={dialogo.loja} onConcluir={() => void concluir()} onFechar={fechar} />
      ) : null}
      {dialogo?.tipo === "suspender" ? (
        <DialogoSuspender loja={dialogo.loja} onConcluir={() => void concluir()} onFechar={fechar} />
      ) : null}
      {dialogo?.tipo === "redefinir" ? (
        <DialogoRedefinirSenha
          loja={dialogo.loja}
          onConcluir={mostrarSenha("Nova senha provisória")}
          onFechar={fechar}
        />
      ) : null}
      {dialogo?.tipo === "perfil" ? (
        <DialogoPerfil loja={dialogo.loja} onConcluir={() => void concluir()} onFechar={fechar} />
      ) : null}
      {dialogo?.tipo === "senha" ? <DialogoSenha dados={dialogo.dados} onFechar={fechar} /> : null}
    </div>
  )
}
