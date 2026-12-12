import {
  BarChart3,
  Kanban,
  MessageSquare,
  RefreshCw,
  SlidersHorizontal,
  Tag,
  type LucideIcon,
} from "lucide-react"

type Recurso = { icone: LucideIcon; titulo: string; frase: string }

const RECURSOS: Recurso[] = [
  { icone: MessageSquare, titulo: "Conversas", frase: "Todas as conversas da loja num lugar só." },
  { icone: Kanban, titulo: "Funil de vendas", frase: "Cada cliente na etapa certa, do contato à venda." },
  { icone: Tag, titulo: "Preço certo", frase: "Preço, troca e parcelas saem das suas tabelas." },
  { icone: RefreshCw, titulo: "Follow-up", frase: "A IA retoma o cliente que parou de responder." },
  { icone: BarChart3, titulo: "Desempenho", frase: "Veja quanto a IA atendeu e quanto virou venda." },
  { icone: SlidersHorizontal, titulo: "Do seu jeito", frase: "A IA fala com o tom e as regras da sua loja." },
]

/** Seis cartões do painel, três por linha no computador. */
export function PainelResumo() {
  return (
    <section id="painel" className="border-t border-border py-[5.5rem]">
      <h2 className="font-heading text-[2rem] leading-tight font-semibold">Tudo num painel só</h2>
      <ul className="mt-10 flex flex-wrap gap-5">
        {RECURSOS.map(({ icone: Icone, titulo, frase }) => (
          <li
            key={titulo}
            className="flex min-w-0 basis-[18.75rem] grow flex-col gap-3 rounded-xl border border-border bg-card p-6"
          >
            <span className="flex size-10 items-center justify-center rounded-lg bg-muted">
              <Icone aria-hidden="true" className="size-5" />
            </span>
            <h3 className="font-heading text-[1.0625rem] font-semibold">{titulo}</h3>
            <p className="text-sm text-muted-foreground">{frase}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}
