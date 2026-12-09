"use client"

import { Copy } from "lucide-react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { useToast } from "@/components/ui/toast"

export type SenhaProvisoria = { titulo: string; email: string; senha: string }

/**
 * Mostra a senha provisória uma única vez (loja nova ou senha redefinida). A senha só vive no estado de quem
 * abre este diálogo: ao fechar ela some e não há como ver de novo (o servidor guarda só o hash).
 */
export function DialogoSenha({ dados, onFechar }: { dados: SenhaProvisoria; onFechar: () => void }) {
  const toast = useToast()

  async function copiar() {
    try {
      await navigator.clipboard.writeText(dados.senha)
      toast.sucesso("Senha copiada.")
    } catch {
      toast.erro("Não foi possível copiar a senha.")
    }
  }

  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{dados.titulo}</DialogTitle>
          <DialogDescription>Esta senha só aparece agora, então copie antes de fechar.</DialogDescription>
          <AjudaCampo rotulo="Senha provisória">
            Envie a senha ao dono. No primeiro acesso ele escolhe uma nova.
          </AjudaCampo>
        </DialogHeader>
        <dl className="flex flex-col gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">E-mail</dt>
            <dd className="break-all font-medium">{dados.email}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Senha provisória</dt>
            <dd className="mt-1 flex items-center gap-2">
              <code className="flex-1 break-all rounded-md bg-muted px-2 py-1.5 font-mono text-sm text-foreground">
                {dados.senha}
              </code>
              <Button variant="outline" size="sm" onClick={() => void copiar()}>
                <Copy aria-hidden data-icon="inline-start" />
                Copiar senha
              </Button>
            </dd>
          </div>
        </dl>
      </DialogContent>
    </Dialog>
  )
}
