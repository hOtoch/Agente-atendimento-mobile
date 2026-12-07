"use client"

import { useState, type FormEvent } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"

import { executar } from "./operacao"

const EMAIL_VALIDO = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

type Erros = { nome?: string; email?: string }

/** Cria a loja e o login do dono (IA desligada até liberar). A senha provisória sai por `onCriada`, uma vez. */
export function DialogoNovaLoja({
  onCriada,
  onFechar,
}: {
  onCriada: (email: string, senha: string) => void
  onFechar: () => void
}) {
  const [nome, setNome] = useState("")
  const [email, setEmail] = useState("")
  const [erros, setErros] = useState<Erros>({})
  const [erroGeral, setErroGeral] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const nomeLimpo = nome.trim()
    const emailLimpo = email.trim()
    const novos: Erros = {}
    if (!nomeLimpo) novos.nome = "Informe o nome da loja"
    if (!emailLimpo) novos.email = "Informe o e-mail do dono"
    else if (!EMAIL_VALIDO.test(emailLimpo)) novos.email = "Informe um e-mail válido"
    setErros(novos)
    setErroGeral(null)
    if (novos.nome || novos.email) return

    setEnviando(true)
    const r = await executar(() => api.POST("/admin/lojas", { body: { nome: nomeLimpo, email: emailLimpo } }))
    setEnviando(false)
    if (r.ok) return onCriada(r.dados.email, r.dados.senha_provisoria)
    if (r.erro.codigo === "email_ja_cadastrado") setErros({ email: "E-mail já cadastrado" })
    else setErroGeral(r.erro.mensagem)
  }

  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nova loja</DialogTitle>
          <DialogDescription>
            Cria a loja e o login do dono. A IA começa desligada até você liberar.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={enviar} noValidate className="flex flex-col gap-4">
          <Campo label="Nome da loja" erro={erros.nome}>
            {(c) => <Input {...c} value={nome} maxLength={120} onChange={(e) => setNome(e.target.value)} />}
          </Campo>
          <Campo label="E-mail do dono" erro={erros.email}>
            {(c) => (
              <Input
                {...c}
                type="email"
                autoComplete="off"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            )}
          </Campo>
          {erroGeral ? (
            <p role="alert" className="text-sm text-danger">
              {erroGeral}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={enviando} onClick={onFechar}>
              Cancelar
            </Button>
            <Button type="submit" disabled={enviando}>
              Criar loja
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
