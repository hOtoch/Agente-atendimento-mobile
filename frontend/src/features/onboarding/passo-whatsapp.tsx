"use client"

import { ConexaoWhatsapp } from "@/features/whatsapp/conexao-whatsapp"

import type { Cliente } from "./grades"

/** Passo "Conectar WhatsApp" do onboarding: a introdução e a tela de conexão (a mesma de Ajustes). */
export function PassoWhatsapp({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">Leia o QR Code com o celular da loja.</p>
      <ConexaoWhatsapp cliente={cliente} lojaId={lojaId} />
    </div>
  )
}
