import { User } from "lucide-react"

import { LinhaEixo, SimboloEquador } from "@/components/ui/marca"

type Passo = { quem: "ia" | "time"; titulo: string; frase: string }

const PASSOS: Passo[] = [
  { quem: "ia", titulo: "Atende na hora", frase: "Responde no WhatsApp assim que o cliente chama." },
  { quem: "ia", titulo: "Entende e calcula", frase: "Descobre o que o cliente quer e já passa o valor." },
  { quem: "time", titulo: "Fecha a venda", frase: "O vendedor recebe a conversa pronta para fechar." },
]

/** Três passos sobre a linha do eixo: os dois primeiros são da IA e o último, do time da loja. */
export function ComoFunciona() {
  return (
    <section id="como-funciona" className="border-t border-border py-[5.5rem]">
      <h2 className="font-heading text-[2rem] leading-tight font-semibold">Como funciona</h2>
      <div className="relative mt-10">
        <LinhaEixo className="absolute inset-x-0 top-0" />
        <ol className="flex flex-wrap gap-x-8 gap-y-10 pt-8">
          {PASSOS.map((passo) => (
            <li key={passo.titulo} className="relative flex min-w-0 basis-[16.25rem] grow flex-col gap-2">
              <span
                aria-hidden="true"
                className="absolute -top-[2.4rem] left-0 size-3 rounded-full border-2 border-background bg-foreground"
              />
              <span className="inline-flex items-center gap-1.5 text-xs font-medium tracking-wide uppercase">
                {passo.quem === "ia" ? (
                  <>
                    <SimboloEquador tamanho="xs" />
                    <span className="text-ia">IA</span>
                  </>
                ) : (
                  <>
                    <User className="size-4 text-muted-foreground" />
                    <span className="text-muted-foreground">Seu time</span>
                  </>
                )}
              </span>
              <h3 className="font-heading text-lg font-semibold">{passo.titulo}</h3>
              <p className="text-sm text-muted-foreground">{passo.frase}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
