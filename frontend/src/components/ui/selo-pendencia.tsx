import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

/** A pendência humana de uma conversa, como a API devolve no card (`CardLead.pendencia`). */
export type PendenciaSelo = {
  nova: boolean
  nao_vistas: number
  aguardando_sem_vendedor: boolean
  nova_do_vendedor: boolean
}

function primeiroNome(nome: string | null | undefined): string {
  return nome?.trim().split(/\s+/)[0] || "vendedor"
}

/**
 * Selos de "precisa de um humano" da Lista de conversas: Nova, contador de mensagens não vistas (como no
 * WhatsApp), "Nova (Ana)" para o gerente e "Sem vendedor". Sempre com texto: nunca só a cor.
 * Sem pendência não desenha nada.
 */
export function SeloPendencia({
  pendencia,
  vendedorNome,
  className,
}: {
  pendencia: PendenciaSelo
  /** Nome do vendedor dono da conversa, para o "Nova (Ana)" do gerente. */
  vendedorNome?: string | null
  className?: string
}) {
  const { nova, nao_vistas, aguardando_sem_vendedor, nova_do_vendedor } = pendencia
  const mostraNovaDoVendedor = nova_do_vendedor && !nova
  if (!nova && nao_vistas <= 0 && !aguardando_sem_vendedor && !mostraNovaDoVendedor) return null

  return (
    <span data-slot="selo-pendencia" className={cn("inline-flex shrink-0 items-center gap-1", className)}>
      {aguardando_sem_vendedor ? <Badge variant="warning">Sem vendedor</Badge> : null}
      {nova ? <Badge variant="warning">Nova</Badge> : null}
      {mostraNovaDoVendedor ? <Badge variant="outline">Nova ({primeiroNome(vendedorNome)})</Badge> : null}
      {nao_vistas > 0 ? (
        <span
          role="img"
          aria-label={nao_vistas === 1 ? "1 mensagem não vista" : `${nao_vistas} mensagens não vistas`}
          className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-primary px-1.5 text-xs font-semibold tabular-nums text-primary-foreground"
        >
          <span aria-hidden="true">{nao_vistas > 99 ? "99+" : nao_vistas}</span>
        </span>
      ) : null}
    </span>
  )
}
