import type { ReactNode } from "react"

import { Badge } from "@/components/ui/badge"
import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"

import { formatarInteiro } from "../desempenho/formatar"
import { formatarDia, ROTULO_METRICA } from "./formatar"
import { useDetalhe, type ItemViolacao } from "./use-qualidade"

type Trecho = NonNullable<ReturnType<typeof useDetalhe>["dados"]>["trecho"]
type Ferramenta = NonNullable<Trecho>["ferramentas"][number]

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeZone: "America/Sao_Paulo" })

function json(valor: unknown): string {
  return JSON.stringify(valor, null, 2)
}

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-heading text-sm font-semibold">{titulo}</h3>
      {children}
    </section>
  )
}

function Fala({ quem, children }: { quem: "cliente" | "ia"; children: string }) {
  return (
    <p
      className={
        quem === "ia"
          ? "rounded-lg border border-ia/40 bg-ia-muted px-3 py-2 text-sm whitespace-pre-wrap"
          : "rounded-lg bg-muted px-3 py-2 text-sm whitespace-pre-wrap"
      }
    >
      {children}
    </p>
  )
}

/** Saída grande vem como `{truncado: true, tamanho_bytes, previa}`: mostra o começo e o tamanho. */
function ResultadoDaFerramenta({ saida }: { saida: Ferramenta["saida"] }) {
  if (saida === null || saida === undefined) {
    return <p className="text-sm text-muted-foreground">Sem resultado registrado.</p>
  }
  if (saida.truncado === true) {
    const tamanho = typeof saida.tamanho_bytes === "number" ? formatarInteiro(saida.tamanho_bytes) : "?"
    return (
      <div className="flex flex-col gap-1">
        <p className="text-xs text-muted-foreground">{`Resultado grande (${tamanho} bytes): só o começo.`}</p>
        <BlocoLeitura titulo="Resultado (prévia)">{String(saida.previa ?? "")}</BlocoLeitura>
      </div>
    )
  }
  return <BlocoLeitura titulo="Resultado">{json(saida)}</BlocoLeitura>
}

function FerramentaChamada({ f }: { f: Ferramenta }) {
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm font-medium">{f.nome ?? "(sem nome)"}</span>
        {f.recusa ? <Badge variant="warning">Recusada</Badge> : null}
        {f.erro ? <Badge variant="danger">Com erro</Badge> : null}
      </div>
      {f.entrada ? <BlocoLeitura titulo="Entrada">{json(f.entrada)}</BlocoLeitura> : null}
      <ResultadoDaFerramenta saida={f.saida} />
    </li>
  )
}

/**
 * Gaveta com o trecho anonimizado de uma violação e o botão "Não é erro" / "Desfazer".
 * A marcação vem de `item` (lista, já com a mudança otimista); o trecho é buscado ao abrir.
 */
export function DetalheViolacao({
  item,
  pendente,
  aoFechar,
  aoAlternar,
}: {
  item: ItemViolacao | null
  pendente: boolean
  aoFechar: () => void
  aoAlternar: (id: string, marcar: boolean) => void
}) {
  const { status, dados } = useDetalhe(item?.id ?? null)
  const marca = item?.nao_e_erro ?? null
  const trecho = dados?.trecho ?? null

  return (
    <Sheet open={item !== null} onOpenChange={(aberto) => (aberto ? undefined : aoFechar())}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>Detalhe da violação</SheetTitle>
          <SheetDescription>
            {item ? `${formatarDia(item.dia)} · ${item.loja_nome} · ${ROTULO_METRICA[item.metrica]}` : ""}
          </SheetDescription>
        </SheetHeader>
        {item ? (
          <div className="flex flex-col gap-5 p-4 pt-0">
            <Bloco titulo="Motivo">
              <p className="text-sm">{item.motivo}</p>
              <p className="font-mono text-xs text-muted-foreground">{item.checagem}</p>
            </Bloco>

            <div className="flex flex-col gap-2 rounded-lg border border-border p-3">
              {marca ? (
                <>
                  <p className="text-sm text-muted-foreground">Marcada como “não é erro”, fora dos percentuais.</p>
                  <p className="text-xs text-muted-foreground">
                    {`${marca.por_email ? `Por ${marca.por_email} em` : "Em"} ${FORMATO_DATA.format(new Date(marca.em))}`}
                  </p>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">Se a IA agiu certo, marque: sai dos percentuais.</p>
              )}
              <Button
                variant={marca ? "outline" : "default"}
                disabled={pendente}
                className="w-fit"
                onClick={() => aoAlternar(item.id, !marca)}
              >
                {marca ? "Desfazer" : "Não é erro"}
              </Button>
            </div>

            {status === "carregando" ? (
              <Skeleton aria-label="Carregando trecho" className="h-40" />
            ) : status === "erro" ? (
              <p className="text-sm text-danger">Não foi possível carregar o trecho da conversa.</p>
            ) : trecho === null ? (
              <p className="text-sm text-muted-foreground">O trecho não está mais disponível para esta violação.</p>
            ) : (
              <>
                <Bloco titulo="Cliente">
                  {trecho.cliente.map((m, i) => (
                    <Fala key={i} quem="cliente">
                      {m}
                    </Fala>
                  ))}
                </Bloco>
                {trecho.resposta_anterior ? (
                  <Bloco titulo="Resposta anterior da IA">
                    <Fala quem="ia">{trecho.resposta_anterior}</Fala>
                  </Bloco>
                ) : null}
                <Bloco titulo="Respostas da IA neste turno">
                  {trecho.respostas.map((m, i) => (
                    <Fala key={i} quem="ia">
                      {m}
                    </Fala>
                  ))}
                </Bloco>
                {trecho.ferramentas.length > 0 ? (
                  <Bloco titulo="Ferramentas">
                    <ul className="flex flex-col gap-2">
                      {trecho.ferramentas.map((f, i) => (
                        <FerramentaChamada key={i} f={f} />
                      ))}
                    </ul>
                  </Bloco>
                ) : null}
              </>
            )}
          </div>
        ) : null}
      </SheetContent>
    </Sheet>
  )
}
