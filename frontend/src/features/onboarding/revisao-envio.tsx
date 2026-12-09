"use client"

import { Check, Clock, Hourglass } from "lucide-react"
import Link from "next/link"
import { useState, type ReactNode } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Button, buttonVariants } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { useSessao } from "@/lib/sessao/sessao"
import { cn } from "@/lib/utils"

import { errosDoCorpo, type Cliente } from "./grades"
import { passoPorId, type EstadoAba, type EstadoOnboarding, type IdPasso } from "./passos"

function Grupo({ titulo, icone, children }: { titulo: string; icone: ReactNode; children: ReactNode }) {
  return (
    <section aria-label={titulo} className="flex flex-col gap-2">
      <h3 className="flex items-center gap-2 font-heading text-sm font-semibold">
        {icone}
        {titulo}
      </h3>
      <ul className="flex flex-col gap-1 text-sm">{children}</ul>
    </section>
  )
}

function tituloDaAba(aba: IdPasso): string {
  return passoPorId(aba)?.titulo ?? aba
}

/** Cartão que fecha o fluxo: depende da situação do agente (só `aguardando_onboarding` ainda envia). */
function CartaoEnviado({ situacao }: { situacao: EstadoOnboarding["situacao"] }) {
  const textos: Record<string, { titulo: string; resumo: string; ajuda?: string }> = {
    aguardando_liberacao: {
      titulo: "Recebemos suas respostas",
      resumo: "A EquAItor entra em contato para marcar a reunião.",
      ajuda:
        "A IA começa a atender depois da reunião com a nossa equipe. Até lá, você pode testar tudo no Simulador.",
    },
    liberado: {
      titulo: "O atendimento da IA está liberado",
      resumo: "A IA já atende os clientes da loja.",
      ajuda: "As respostas foram recebidas.",
    },
    suspenso: {
      titulo: "O atendimento da IA está pausado",
      resumo: "Fale com a equipe EquAItor para retomar.",
      ajuda: "As respostas foram recebidas. Fale com a equipe EquAItor para retomar o atendimento.",
    },
  }
  const t = textos[situacao]
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h3 className="flex items-center gap-2">
            <Check aria-hidden="true" className="size-5 text-success" />
            {t.titulo}
          </h3>
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-1 text-sm text-muted-foreground">
        <p>{t.resumo}</p>
        {t.ajuda ? <AjudaCampo rotulo={t.titulo}>{t.ajuda}</AjudaCampo> : null}
      </CardContent>
    </Card>
  )
}

/**
 * Última aba: resumo do que está completo, adiado e pendente, atalho para o Simulador e o envio.
 * O botão só habilita quando a API diz `pode_enviar`; a API recusa o envio incompleto do mesmo jeito.
 */
export function RevisaoEnvio({
  estado,
  cliente,
  lojaId,
  aoAtualizar,
  aoIrParaAba,
}: {
  estado: EstadoOnboarding
  cliente: Cliente
  lojaId: string
  aoAtualizar: (estado: EstadoOnboarding) => void
  aoIrParaAba: (aba: IdPasso) => void
}) {
  const { recarregarIdentidade } = useSessao()
  const [enviando, setEnviando] = useState(false)
  const [erros, setErros] = useState<string[]>([])

  const abas = estado.abas.filter((a) => a.aba !== "revisao")
  const completas = abas.filter((a) => a.completa && !a.adiada)
  const adiadas = abas.filter((a) => a.adiada)
  // Aba opcional nunca é pendência (o dono pode pular).
  const pendentes = abas.filter((a) => !a.completa && !passoPorId(a.aba)?.opcional)
  const aguardandoEnvio = estado.situacao === "aguardando_onboarding"

  async function enviar() {
    setEnviando(true)
    setErros([])
    try {
      const { data, error, response } = await cliente.POST("/lojas/{loja_id}/onboarding/enviar", {
        params: { path: { loja_id: lojaId } },
      })
      if (response.ok && data) {
        aoAtualizar(data)
        // O aviso do topo lê a situação da sessão: passa para "Aguardando liberação" sem recarregar a página.
        await recarregarIdentidade()
        return
      }
      const lista = errosDoCorpo(error)
      setErros(lista ? lista.map((e) => e.mensagem) : ["Não foi possível enviar. Tente de novo."])
    } catch {
      setErros(["Não foi possível enviar. Verifique a conexão e tente de novo."])
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      {!aguardandoEnvio ? <CartaoEnviado situacao={estado.situacao} /> : null}

      <Card>
        <CardHeader>
          <CardTitle>Resumo</CardTitle>
          <CardDescription>Clique numa aba pendente para voltar e completar.</CardDescription>
          <AjudaCampo rotulo="Resumo">O que ficou para a reunião a gente vê juntos.</AjudaCampo>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {completas.length > 0 ? (
            <Grupo titulo="Completas" icone={<Check aria-hidden="true" className="size-4 text-success" />}>
              {completas.map((a) => (
                <li key={a.aba}>{tituloDaAba(a.aba)}</li>
              ))}
            </Grupo>
          ) : null}
          {adiadas.length > 0 ? (
            <Grupo titulo="Para a reunião" icone={<Clock aria-hidden="true" className="size-4 text-muted-foreground" />}>
              {adiadas.map((a) => (
                <li key={a.aba}>{tituloDaAba(a.aba)}</li>
              ))}
            </Grupo>
          ) : null}
          {pendentes.length > 0 ? (
            <Grupo titulo="Pendentes" icone={<Hourglass aria-hidden="true" className="size-4 text-warning-foreground" />}>
              {pendentes.map((a: EstadoAba) => (
                <li key={a.aba} className="flex flex-col">
                  <button
                    type="button"
                    onClick={() => aoIrParaAba(a.aba)}
                    className="w-fit rounded-sm text-left font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    {tituloDaAba(a.aba)}
                  </button>
                  {a.pendencias[0] ? <span className="text-xs text-muted-foreground">{a.pendencias[0]}</span> : null}
                </li>
              ))}
            </Grupo>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Teste a IA antes de enviar</CardTitle>
          <CardDescription>Converse como cliente e confira preço, troca e tom.</CardDescription>
          <AjudaCampo rotulo="Teste a IA antes de enviar">
            Use o Simulador, com as regras que você preencheu.
          </AjudaCampo>
        </CardHeader>
        <CardContent>
          <Link href="/simulador" className={cn(buttonVariants({ variant: "outline" }))}>
            Testar no Simulador
          </Link>
        </CardContent>
      </Card>

      {aguardandoEnvio ? (
        <Card>
          <CardHeader>
            <CardTitle>Enviar para a nossa equipe</CardTitle>
            <CardDescription>Depois do envio a equipe entra em contato para a reunião.</CardDescription>
            <AjudaCampo rotulo="Enviar para a nossa equipe">Você ainda poderá ajustar as respostas.</AjudaCampo>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {!estado.pode_enviar && estado.pendencias_envio.length > 0 ? (
              <div className="flex flex-col gap-1">
                <p className="text-sm font-medium">
                  O que falta para enviar
                </p>
                <ul aria-label="O que falta" className="list-disc pl-5 text-sm text-warning-foreground">
                  {estado.pendencias_envio.map((p) => (
                    <li key={p}>{p}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            {erros.length > 0 ? (
              <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
                {erros.map((e, i) => (
                  <p key={i}>{e}</p>
                ))}
              </div>
            ) : null}
            <div>
              <Button onClick={() => void enviar()} disabled={!estado.pode_enviar || enviando}>
                {enviando ? "Enviando…" : "Enviar onboarding"}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
