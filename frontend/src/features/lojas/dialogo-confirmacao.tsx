"use client"

import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

/**
 * Confirmação de uma ação da tela Lojas: título, texto, erro (se a última tentativa falhou) e os botões
 * Cancelar / confirmar. Enquanto a chamada está em curso os dois ficam desabilitados.
 */
export function DialogoConfirmacao({
  titulo,
  descricao,
  confirmar,
  destrutivo = false,
  erro,
  enviando,
  onConfirmar,
  onFechar,
  children,
}: {
  titulo: string
  descricao: ReactNode
  confirmar: string
  destrutivo?: boolean
  erro?: string | null
  enviando: boolean
  onConfirmar: () => void
  onFechar: () => void
  children?: ReactNode
}) {
  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{titulo}</DialogTitle>
          <DialogDescription>{descricao}</DialogDescription>
        </DialogHeader>
        {children}
        {erro ? (
          <p role="alert" className="text-sm text-danger">
            {erro}
          </p>
        ) : null}
        <DialogFooter>
          <Button variant="outline" disabled={enviando} onClick={onFechar}>
            Cancelar
          </Button>
          <Button variant={destrutivo ? "destructive" : "default"} disabled={enviando} onClick={onConfirmar}>
            {confirmar}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
