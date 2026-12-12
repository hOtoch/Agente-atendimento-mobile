import { SimboloEquador } from "@/components/ui/marca"
import { cn } from "@/lib/utils"

type Fala = { lado: "cliente" | "ia"; texto: string }

// texto-longo-ok: conversa de exemplo da landing
const FALAS: Fala[] = [
  { lado: "cliente", texto: "Oi, tem iPhone 15 de 128?" },
  { lado: "ia", texto: "Tem sim. No Pix sai por R$ 4.299,00. Quer dar seu usado na troca?" },
  { lado: "cliente", texto: "Tenho um iPhone 12, com a tela boa." },
  { lado: "ia", texto: "Com o seu iPhone 12 na troca, fica R$ 2.899,00 no Pix." },
]

/**
 * Conversa de exemplo da abertura (valores ilustrativos). Mostra só o preço do aparelho e o valor
 * final com a troca: nunca quanto vale o usado, igual ao padrão das lojas. Os balões são simples,
 * só com tokens (o `MessageBubble` do painel traz horário e mídia que aqui não servem).
 */
export function ConversaExemplo({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "flex w-full max-w-[28.75rem] flex-col gap-4 rounded-2xl border border-border bg-card p-5",
        className,
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-muted-foreground">Conversa no WhatsApp</span>
        <span className="inline-flex items-center gap-1.5 font-medium text-ia">
          <SimboloEquador tamanho="xs" />
          IA atendendo
        </span>
      </div>
      <ul className="flex flex-col gap-3">
        {FALAS.map((fala) => (
          <li
            key={fala.texto}
            data-lado={fala.lado}
            className={cn(
              "max-w-[80%] rounded-2xl px-3.5 py-2.5 text-sm break-words",
              fala.lado === "ia"
                ? "self-end rounded-br-sm bg-ia-muted text-foreground"
                : "self-start rounded-bl-sm bg-muted text-foreground",
            )}
          >
            {fala.texto}
          </li>
        ))}
      </ul>
      <div className="flex flex-col gap-1 rounded-xl border border-border bg-background p-4">
        <p className="font-heading text-sm font-semibold">Passamos este cliente para você</p>
        <p className="text-xs text-muted-foreground">Venda pronta para o vendedor fechar</p>
      </div>
    </div>
  )
}
