"use client"

import { useState } from "react"

import { api } from "@/lib/api"
import type { LojaAdmin } from "@/lib/sessao"

import { DialogoConfirmacao } from "./dialogo-confirmacao"
import { executar } from "./operacao"

type Comum = { loja: LojaAdmin; onConcluir: () => void; onFechar: () => void }

/**
 * Liberar a IA. Loja que não enviou o onboarding volta `409 sem_envio`: aí pede a segunda confirmação
 * ("liberar mesmo assim") e repete a chamada com `forcar` (as mesmas regras do `liberar_loja.py`).
 */
export function DialogoLiberar({ loja, onConcluir, onFechar }: Comum) {
  const [forcar, setForcar] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  async function confirmar() {
    setEnviando(true)
    setErro(null)
    const r = await executar(() =>
      api.POST("/admin/lojas/{id}/liberar", { params: { path: { id: loja.id } }, body: { forcar } }),
    )
    setEnviando(false)
    if (r.ok) return onConcluir()
    if (r.erro.codigo === "sem_envio" && !forcar) {
      setForcar(true)
      return
    }
    setErro(r.erro.mensagem)
  }

  if (forcar) {
    return (
      <DialogoConfirmacao
        titulo="Liberar mesmo assim?"
        descricao={`${loja.nome} ainda não enviou o onboarding. A IA vai responder os clientes com a configuração que existir hoje.`}
        confirmar="Liberar mesmo assim"
        erro={erro}
        enviando={enviando}
        onConfirmar={() => void confirmar()}
        onFechar={onFechar}
      />
    )
  }
  return (
    <DialogoConfirmacao
      titulo={`Liberar a IA da ${loja.nome}?`}
      descricao="A IA passa a responder os clientes dessa loja e o aviso some do painel do lojista."
      confirmar="Liberar"
      erro={erro}
      enviando={enviando}
      onConfirmar={() => void confirmar()}
      onFechar={onFechar}
    />
  )
}

export function DialogoSuspender({ loja, onConcluir, onFechar }: Comum) {
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  async function confirmar() {
    setEnviando(true)
    setErro(null)
    const r = await executar(() => api.POST("/admin/lojas/{id}/suspender", { params: { path: { id: loja.id } } }))
    setEnviando(false)
    if (r.ok) return onConcluir()
    setErro(r.erro.mensagem)
  }

  return (
    <DialogoConfirmacao
      titulo={`Suspender a IA da ${loja.nome}?`}
      descricao="A IA deixa de responder os clientes dessa loja até ser liberada de novo. Os vendedores continuam atendendo."
      confirmar="Suspender"
      destrutivo
      erro={erro}
      enviando={enviando}
      onConfirmar={() => void confirmar()}
      onFechar={onFechar}
    />
  )
}

export function DialogoRedefinirSenha({
  loja,
  onConcluir,
  onFechar,
}: {
  loja: LojaAdmin
  onConcluir: (email: string, senha: string) => void
  onFechar: () => void
}) {
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  async function confirmar() {
    setEnviando(true)
    setErro(null)
    const r = await executar(() =>
      api.POST("/admin/lojas/{id}/redefinir-senha", { params: { path: { id: loja.id } } }),
    )
    setEnviando(false)
    if (r.ok) return onConcluir(r.dados.email, r.dados.senha_provisoria)
    setErro(r.erro.mensagem)
  }

  return (
    <DialogoConfirmacao
      titulo={`Redefinir a senha do dono da ${loja.nome}?`}
      descricao="Gera uma nova senha provisória e desconecta o dono de todos os aparelhos. A senha atual deixa de valer."
      confirmar="Redefinir senha"
      destrutivo
      erro={erro}
      enviando={enviando}
      onConfirmar={() => void confirmar()}
      onFechar={onFechar}
    />
  )
}
