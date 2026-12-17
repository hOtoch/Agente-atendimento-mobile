"use client"

import {
  Clock,
  CalendarClock,
  Gift,
  ListChecks,
  MessageCircle,
  MessageSquareQuote,
  PlugZap,
  Repeat,
  Store,
  Terminal,
  Undo2,
  Users,
  type LucideIcon,
} from "lucide-react"
import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useCallback, useState, type ReactNode } from "react"

import { BlocoAjuste, type TomEstado } from "@/components/ui/bloco-ajuste"
import { buttonVariants } from "@/components/ui/button"
import { PageHeader } from "@/components/ui/page-header"
import { PainelAjuste } from "@/components/ui/painel-ajuste"
import { Selo, type TomSelo } from "@/components/ui/selo"
import { Skeleton } from "@/components/ui/skeleton"
import { useCarga } from "@/features/qualidade/use-carga"
import type { Cliente } from "@/features/onboarding/grades"
import { useOnboarding } from "@/features/onboarding/use-onboarding"
import { ConexaoWhatsapp } from "@/features/whatsapp/conexao-whatsapp"
import { resumoWhatsapp } from "@/features/whatsapp/resumo"
import { api } from "@/lib/api"
import type { components } from "@/lib/api/schema"
import { cn } from "@/lib/utils"

import { AcessosPainel, AJUDA_ACESSOS } from "./acessos"
import { AJUDA_COMANDOS, ComandosPainel } from "./comandos-cliente"
import { ErpPainel, useResumoErp } from "./erp-config"
import { AJUDA_FOLLOWUP, FollowupPainel } from "./followup-config"
import { AJUDA_INDICACAO, IndicacaoPainel } from "./followup-indicacao"
import { RetornoPainel } from "./followup-retorno"
import { AJUDA_HORARIO_IA, HorarioIaPainel } from "./horario-ia-cartao"
import { AJUDA_HORARIO_LOJA, HorarioLojaPainel } from "./horario-loja-painel"
import { IaLoja } from "./ia-loja"
import { AJUDA_REGRAS_EQUIPE, RegrasPainel } from "./regras-equipe"
import { resumoErp, type Resumo } from "./resumos"
import { useResumoHorarioLoja } from "./use-config-horario-loja"
import {
  useResumoAcessos,
  useResumoComandos,
  useResumoFollowup,
  useResumoHorario,
  useResumoIndicacao,
  useResumoRegras,
  useResumoRetorno,
  type ResumoAjuste,
} from "./use-resumos"

type EstadoPerfilAtendimento = components["schemas"]["EstadoPerfilSchema"]

/** Ids de `?ajuste=` que abrem um painel (Voz da IA e Minha loja são links, não painéis). */
type IdPainel =
  | "horario"
  | "horario-loja"
  | "regras"
  | "followup"
  | "retorno"
  | "indicacao"
  | "erp"
  | "comandos"
  | "acessos"
  | "whatsapp"

const ESTADO_NAO_CARREGOU: Resumo = { estado: "Não carregou", tom: "atencao" }

/** O estado do bloco: carregando (`null`), o resumo, ou "Não carregou" se a leitura falhou. */
function estadoDoBloco(r: ResumoAjuste): Resumo | null {
  if (r.resumo) return r.resumo
  return r.falhou ? ESTADO_NAO_CARREGOU : null
}

/** Voz da IA: o perfil de atendimento da loja em uma palavra ou duas. */
export function resumoVoz(estado: EstadoPerfilAtendimento): Resumo {
  if (estado.ativo && estado.vigente) return { estado: "Em uso", tom: "ok" }
  if (estado.recusada) return { estado: "Recusado pela equipe", tom: "atencao" }
  if (estado.vigente) return { estado: "Desativado", tom: "neutro" }
  return { estado: "Padrão da Power", tom: "neutro" }
}

function useResumoVoz(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useCallback(async () => {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/perfil-atendimento", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? data : null
  }, [cliente, lojaId])
  const carga = useCarga(ler, `voz|${lojaId}`)
  return {
    resumo: carga.dados === null ? null : resumoVoz(carga.dados),
    falhou: carga.status === "erro",
    recarregar: carga.recarregar,
  }
}

/** WhatsApp: a situação da conexão (a leitura é a mesma do painel). */
function useResumoWhatsapp(cliente: Cliente, lojaId: string): ResumoAjuste {
  const ler = useCallback(async () => {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/whatsapp/status", {
      params: { path: { loja_id: lojaId } },
    })
    return response.ok && data ? data.status : null
  }, [cliente, lojaId])
  const carga = useCarga(ler, `whatsapp|${lojaId}`)
  return {
    resumo: carga.dados === null ? null : resumoWhatsapp(carga.dados),
    falhou: carga.status === "erro",
    recarregar: carga.recarregar,
  }
}

/** Minha loja: quantos passos do onboarding já estão completos. */
export function resumoLoja(concluidas: number, total: number): Resumo {
  return concluidas >= total
    ? { estado: "Completa", tom: "ok" }
    : { estado: `${concluidas} de ${total} passos`, tom: "atencao" }
}

function useResumoLoja(cliente: Cliente, lojaId: string): ResumoAjuste {
  const { estado, falha, recarregar } = useOnboarding(cliente, lojaId)
  return {
    resumo: estado ? resumoLoja(estado.concluidas, estado.total) : null,
    falhou: falha && !estado,
    recarregar,
  }
}

const TOM_SELO: Record<Exclude<TomEstado, "neutro">, TomSelo> = { ok: "sucesso", atencao: "aviso", erro: "perigo" }

/** Bloco que leva a outra tela (Voz da IA, Minha loja): mesmo visual do botão, mas é um link. */
function BlocoLink({
  icone: Icone,
  nome,
  resumo,
  href,
}: {
  icone: LucideIcon
  nome: string
  resumo: Resumo | null
  href: string
}) {
  return (
    <Link
      href={href}
      data-slot="bloco-ajuste"
      aria-label={resumo === null ? nome : `${nome}, ${resumo.estado}`}
      className={cn(
        "flex w-full flex-col items-start gap-3 rounded-xl border border-border bg-card p-4 text-left text-card-foreground transition-colors outline-none",
        "hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring",
      )}
    >
      <span aria-hidden="true" className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground">
        <Icone className="size-5" />
      </span>
      <span className="flex flex-col gap-1">
        <span className="font-heading text-sm font-medium text-foreground">{nome}</span>
        {resumo === null ? (
          <Skeleton className="h-4 w-20" />
        ) : resumo.tom === "neutro" ? (
          <span className="text-sm text-muted-foreground">{resumo.estado}</span>
        ) : (
          <Selo tom={TOM_SELO[resumo.tom]}>{resumo.estado}</Selo>
        )}
      </span>
    </Link>
  )
}

function Grupo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <section role="group" aria-label={rotulo} className="flex flex-col gap-3">
      <h2 className="font-heading text-sm font-semibold text-muted-foreground">{rotulo}</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{children}</div>
    </section>
  )
}

const AJUDA_ERP = "A chave fica guardada com segurança e nunca é mostrada de novo. Estoque e preços vêm do Mercado Phone."

const IDS_PAINEL: readonly IdPainel[] = [
  "horario",
  "horario-loja",
  "regras",
  "followup",
  "retorno",
  "indicacao",
  "erp",
  "comandos",
  "acessos",
  "whatsapp",
]

function idDaUrl(valor: string | null): IdPainel | null {
  return IDS_PAINEL.find((id) => id === valor) ?? null
}

/**
 * Tela Ajustes: a grade em 3 grupos (Sua IA, Atendimento, Loja e sistema; Equipe e acessos fica em Loja e sistema). Cada bloco mostra o estado do
 * ajuste e abre o painel dele; Voz da IA e Minha loja levam para outra tela. `?ajuste=<id>` abre o painel.
 */
export function Configuracoes({
  lojaId,
  cliente = api,
}: {
  lojaId: string
  cliente?: Cliente
}) {
  const pathname = usePathname()
  const router = useRouter()
  const parametro = useSearchParams().get("ajuste")
  const ajusteDaUrl = idDaUrl(parametro)
  const [aberto, setAberto] = useState<IdPainel | null>(ajusteDaUrl)
  const [urlVista, setUrlVista] = useState(ajusteDaUrl)
  const temParametro = parametro !== null

  // `?ajuste=` mudou por fora (ex.: link do Onboarding): acompanha.
  if (ajusteDaUrl !== urlVista) {
    setUrlVista(ajusteDaUrl)
    if (ajusteDaUrl) setAberto(ajusteDaUrl)
  }

  const voz = useResumoVoz(cliente, lojaId)
  const horario = useResumoHorario(cliente, lojaId)
  const horarioLoja = useResumoHorarioLoja(cliente, lojaId)
  const regras = useResumoRegras(cliente, lojaId)
  const followup = useResumoFollowup(cliente, lojaId)
  const retorno = useResumoRetorno(cliente, lojaId)
  const indicacao = useResumoIndicacao(cliente, lojaId)
  const erp = useResumoErp(cliente, lojaId)
  const loja = useResumoLoja(cliente, lojaId)
  const comandos = useResumoComandos(cliente, lojaId)
  const acessos = useResumoAcessos(cliente, lojaId)
  const whatsapp = useResumoWhatsapp(cliente, lojaId)
  const resumos: Record<IdPainel, { recarregar: () => void }> = {
    horario,
    "horario-loja": horarioLoja,
    regras,
    followup,
    retorno,
    indicacao,
    erp,
    comandos,
    acessos,
    whatsapp,
  }

  const fechar = useCallback(() => {
    setAberto(null)
    if (temParametro) router.replace(pathname, { scroll: false })
  }, [pathname, router, temParametro])

  const resumoDoErp: ResumoAjuste = {
    resumo: erp.estado ? resumoErp(erp.estado) : null,
    falhou: erp.falhou && erp.estado === null,
    recarregar: erp.recarregar,
  }

  function bloco(id: IdPainel, icone: LucideIcon, nome: string, resumo: ResumoAjuste) {
    const estado = estadoDoBloco(resumo)
    return (
      <BlocoAjuste
        icone={icone}
        nome={nome}
        estado={estado?.estado ?? null}
        tom={estado?.tom}
        onAbrir={() => setAberto(id)}
      />
    )
  }

  const props = (id: IdPainel) => ({ cliente, lojaId, onSalvo: resumos[id].recarregar })
  const paineis: Record<IdPainel, { titulo: string; ajuda?: ReactNode; conteudo: ReactNode }> = {
    horario: { titulo: "Horário da IA", ajuda: AJUDA_HORARIO_IA, conteudo: <HorarioIaPainel {...props("horario")} /> },
    "horario-loja": {
      titulo: "Horário da loja",
      ajuda: AJUDA_HORARIO_LOJA,
      conteudo: <HorarioLojaPainel {...props("horario-loja")} />,
    },
    regras: { titulo: "Regras da equipe", ajuda: AJUDA_REGRAS_EQUIPE, conteudo: <RegrasPainel {...props("regras")} /> },
    followup: { titulo: "Follow-up automático", ajuda: AJUDA_FOLLOWUP, conteudo: <FollowupPainel {...props("followup")} /> },
    retorno: { titulo: "Se o vendedor não responder", conteudo: <RetornoPainel {...props("retorno")} /> },
    indicacao: { titulo: "Programa de indicação", ajuda: AJUDA_INDICACAO, conteudo: <IndicacaoPainel {...props("indicacao")} /> },
    erp: { titulo: "Conexão com o ERP", ajuda: AJUDA_ERP, conteudo: <ErpPainel {...props("erp")} /> },
    comandos: { titulo: "Comandos de teste", ajuda: AJUDA_COMANDOS, conteudo: <ComandosPainel {...props("comandos")} /> },
    acessos: { titulo: "Equipe e acessos", ajuda: AJUDA_ACESSOS, conteudo: <AcessosPainel {...props("acessos")} /> },
    whatsapp: {
      titulo: "WhatsApp",
      conteudo: <ConexaoWhatsapp cliente={cliente} lojaId={lojaId} onMudou={whatsapp.recarregar} />,
    },
  }
  const painel = aberto ? paineis[aberto] : null

  return (
    <div className="flex flex-col gap-8">
      <PageHeader title="Ajustes" description="Preferências e regras da loja.">
        <div className="flex flex-wrap items-center justify-end gap-4">
          <IaLoja cliente={cliente} lojaId={lojaId} />
          <Link href="/simulador" className={cn(buttonVariants({ variant: "outline" }), "shrink-0")}>
            Testar a IA
          </Link>
        </div>
      </PageHeader>
      <Grupo rotulo="Sua IA">
        <BlocoLink icone={MessageSquareQuote} nome="Voz da IA" resumo={estadoDoBloco(voz)} href="/configuracoes/atendimento" />
        {bloco("horario", Clock, "Horário da IA", horario)}
        {bloco("regras", ListChecks, "Regras da equipe", regras)}
      </Grupo>
      <Grupo rotulo="Atendimento">
        {bloco("followup", Repeat, "Follow-up automático", followup)}
        {bloco("retorno", Undo2, "Se o vendedor não responder", retorno)}
        {bloco("indicacao", Gift, "Programa de indicação", indicacao)}
      </Grupo>
      <Grupo rotulo="Loja e sistema">
        {bloco("acessos", Users, "Equipe e acessos", acessos)}
        {bloco("horario-loja", CalendarClock, "Horário da loja", horarioLoja)}
        {bloco("erp", PlugZap, "Conexão com o ERP", resumoDoErp)}
        {bloco("whatsapp", MessageCircle, "WhatsApp", whatsapp)}
        <BlocoLink icone={Store} nome="Minha loja" resumo={estadoDoBloco(loja)} href="/onboarding" />
        {bloco("comandos", Terminal, "Comandos de teste", comandos)}
      </Grupo>
      {painel ? (
        <PainelAjuste aberto aoFechar={fechar} titulo={painel.titulo} ajuda={painel.ajuda}>
          {painel.conteudo}
        </PainelAjuste>
      ) : null}
    </div>
  )
}
