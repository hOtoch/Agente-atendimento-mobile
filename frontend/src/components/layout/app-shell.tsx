"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Bell, BellOff, BellRing, KeyRound, LogOut, Menu, Moon, PanelLeftClose, PanelLeftOpen, Sun } from "lucide-react"
import { Fragment, Suspense, useState, type ReactNode } from "react"

import { usePendentes } from "@/features/apontamentos-admin/use-pendentes"
import { Button } from "@/components/ui/button"
import { Logotipo } from "@/components/ui/marca"
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { ehRotaPublica, useSessao } from "@/lib/sessao"
import { useTema } from "@/lib/tema"
import { cn } from "@/lib/utils"

import { AvisoSituacao } from "./aviso-situacao"
import { FaixaAdmin } from "./faixa-admin"
import { SeletorLoja } from "./seletor-loja"
import { itensDoMenu } from "./nav-items"
import { PendenciasProvider, usePendencias } from "./pendencias-provider"
import { useBarraRecolhida } from "./use-barra-recolhida"

/**
 * `usePathname()` só resolve em runtime em rotas dinâmicas; o Suspense permite
 * pré-renderizar o restante sem bloquear o build (Cache Components).
 */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={null}>
      <Casca>{children}</Casca>
    </Suspense>
  )
}

function Casca({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  const { lojaId } = useSessao()

  // Rotas públicas (login): sem sidebar nem padding do painel.
  if (ehRotaPublica(pathname)) {
    return <div className="min-h-screen bg-background text-foreground">{children}</div>
  }

  return (
    <PendenciasProvider>
      <div className="flex min-h-screen flex-col bg-background text-foreground lg:flex-row">
        <BarraSuperiorCelular />
        <BarraLateral />
        <main className="min-w-0 max-w-full flex-1 p-4 lg:p-6">
          <FaixaAdmin />
          <AvisoSituacao />
          {/* A tela é montada de novo quando o admin troca de loja: nenhum estado da loja anterior
              (formulário carregado, falha) fica na tela nem vai num PUT para a loja nova. */}
          <Fragment key={lojaId}>{children}</Fragment>
        </main>
      </div>
    </PendenciasProvider>
  )
}

/**
 * Computador (≥ lg): presa à altura da tela, para o rodapé com Sair ficar visível em páginas longas.
 * Barra, topo do celular e sheet do menu vivem sempre no preto: a classe `dark` no próprio
 * contêiner resolve os tokens para o tema escuro, qualquer que seja o tema da página (spec 018).
 * Só o shell e o login usam esse escopo; conteúdo de página nunca.
 */
function BarraLateral() {
  const { recolhida, alternar } = useBarraRecolhida()
  return (
    <aside
      className={cn(
        "dark sticky top-0 hidden h-screen shrink-0 flex-col overflow-x-hidden overflow-y-auto border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200 lg:flex",
        recolhida ? "w-sidebar-recolhida" : "w-sidebar",
      )}
    >
      <ConteudoBarra recolhida={recolhida} alternarBarra={alternar} />
    </aside>
  )
}

/** Celular (< lg): barra superior com o logo e o botão que abre a navegação num painel lateral. */
function BarraSuperiorCelular() {
  const [aberto, setAberto] = useState(false)
  const { total } = usePendencias()
  return (
    <header className="dark sticky top-0 z-40 flex h-14 shrink-0 items-center justify-between border-b border-sidebar-border bg-sidebar px-4 text-sidebar-foreground lg:hidden">
      <Logotipo descritor="Atendimento" />
      <Sheet open={aberto} onOpenChange={setAberto}>
        <SheetTrigger
          render={<Button variant="ghost" size="icon" className="relative" aria-label="Abrir menu" title="Abrir menu" />}
        >
          <Menu aria-hidden />
          {total > 0 ? (
            <span
              aria-hidden
              className="absolute top-0.5 right-0.5 rounded-full bg-sidebar-primary px-1 text-xs font-semibold text-sidebar-primary-foreground"
            >
              {total}
            </span>
          ) : null}
        </SheetTrigger>
        <SheetContent
          side="left"
          className="dark gap-0 overflow-y-auto bg-sidebar text-sidebar-foreground"
        >
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <ConteudoBarra recolhida={false} aoNavegar={() => setAberto(false)} />
        </SheetContent>
      </Sheet>
    </header>
  )
}

function ConteudoBarra({
  recolhida,
  alternarBarra,
  aoNavegar,
}: {
  recolhida: boolean
  /** Só no computador: o botão de recolher não existe no menu do celular. */
  alternarBarra?: () => void
  aoNavegar?: () => void
}) {
  const pathname = usePathname()
  const { admin, lojaId, situacaoAgente, papel } = useSessao()
  const aguardandoOnboarding = !admin && situacaoAgente === "aguardando_onboarding"
  const pendentes = usePendentes(admin, pathname)
  const { total: precisamDeVoce } = usePendencias()
  return (
    <>
      <div className={cn("flex flex-col gap-1 py-4", recolhida ? "items-center px-1" : "px-4")}>
        <Logotipo compacto={recolhida} descritor="Atendimento" />
        {recolhida ? null : admin ? <SeletorLoja /> : <LojaDaSessao />}
      </div>
      <nav aria-label="Principal" className="flex flex-col gap-1 px-2">
        {itensDoMenu({ admin, temLoja: lojaId !== "", aguardandoOnboarding, papel }).map(({ label, href, icon: Icon, contador, pendenciasDeConversas }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`)
          return (
            <ItemDeMenu
              key={href}
              href={href}
              label={label}
              icon={<Icon aria-hidden className="size-4 shrink-0" />}
              recolhida={recolhida}
              active={active}
              pendentes={contador ? pendentes : pendenciasDeConversas ? precisamDeVoce : null}
              textoPendentes={pendenciasDeConversas ? textoPrecisamDeVoce : undefined}
              onClick={aoNavegar}
            />
          )
        })}
      </nav>
      <Conta recolhida={recolhida} alternarBarra={alternarBarra} aoNavegar={aoNavegar} />
    </>
  )
}

function textoPrecisamDeVoce(n: number): string {
  return n === 1 ? "1 precisa de você" : `${n} precisam de você`
}

const CLASSE_ITEM =
  "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"

function ItemDeMenu({
  href,
  label,
  icon,
  recolhida,
  active,
  pendentes,
  textoPendentes = (n) => `${n} pendentes`,
  onClick,
}: {
  href: string
  label: string
  icon: ReactNode
  recolhida: boolean
  active?: boolean
  /** Total do contador (só o item da fila do admin); sem número ou zero, não mostra nada. */
  pendentes?: number | null
  /** Frase do número para quem usa leitor de tela e para o link da barra recolhida. */
  textoPendentes?: (n: number) => string
  onClick?: () => void
}) {
  const aviso = pendentes ? textoPendentes(pendentes) : null
  const nomeRecolhido = aviso ? `${label}, ${aviso}` : label
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      aria-label={recolhida ? nomeRecolhido : undefined}
      title={recolhida ? nomeRecolhido : undefined}
      onClick={onClick}
      className={cn(
        CLASSE_ITEM,
        recolhida && "relative justify-center px-0",
        active && "bg-sidebar-accent text-sidebar-accent-foreground",
      )}
    >
      {icon}
      {recolhida ? null : label}
      {pendentes ? (
        <span
          aria-hidden
          className={cn(
            "rounded-full bg-sidebar-primary px-1.5 text-xs font-semibold text-sidebar-primary-foreground",
            recolhida ? "absolute top-0.5 right-0.5 px-1" : "ml-auto",
          )}
        >
          {pendentes}
        </span>
      ) : null}
      {pendentes && !recolhida ? <span className="sr-only">{aviso}</span> : null}
    </Link>
  )
}

function LojaDaSessao() {
  const { lojaNome } = useSessao()
  // Enquanto a sessão carrega o nome vem vazio: o espaço fica reservado para o layout não pular.
  if (!lojaNome) return <Skeleton className="mt-1 h-5 w-32" />
  return (
    <div title={lojaNome} className="mt-1 truncate text-sm text-muted-foreground">
      {lojaNome}
    </div>
  )
}

function Conta({
  recolhida,
  alternarBarra,
  aoNavegar,
}: {
  recolhida: boolean
  alternarBarra?: () => void
  aoNavegar?: () => void
}) {
  const { sair, nome, email } = useSessao()
  const quem = nome ?? email
  const { tema, alternar } = useTema()
  const rotuloTema = tema === "escuro" ? "Tema claro" : "Tema escuro"
  const rotuloBarra = recolhida ? "Expandir menu" : "Recolher menu"
  const classeBotao = cn("justify-start px-3", recolhida && "justify-center px-0")
  const { disponivel, silenciado, alternarSilencio, permissao, ativarAvisos } = usePendencias()

  return (
    <div className="mt-auto flex flex-col gap-1 border-t border-sidebar-border p-2">
      {recolhida || !quem ? null : (
        <p title={quem} className="truncate px-3 py-1 text-sm text-muted-foreground">
          {quem}
        </p>
      )}
      <ItemDeMenu
        href="/conta/senha"
        label="Trocar senha"
        icon={<KeyRound aria-hidden className="size-4 shrink-0" />}
        recolhida={recolhida}
        onClick={aoNavegar}
      />
      <Button
        variant="ghost"
        className={classeBotao}
        aria-label={recolhida ? rotuloTema : undefined}
        title={recolhida ? rotuloTema : undefined}
        onClick={alternar}
      >
        {tema === "escuro" ? <Sun aria-hidden /> : <Moon aria-hidden />}
        {recolhida ? null : rotuloTema}
      </Button>
      {disponivel && permissao === "default" ? (
        <Button
          variant="ghost"
          className={classeBotao}
          aria-label={recolhida ? "Ativar avisos" : undefined}
          title={recolhida ? "Ativar avisos" : "Mostra uma notificação quando uma conversa precisar de você"}
          onClick={() => void ativarAvisos()}
        >
          <BellRing aria-hidden />
          {recolhida ? null : "Ativar avisos"}
        </Button>
      ) : null}
      {disponivel ? (
        <Button
          variant="ghost"
          className={classeBotao}
          aria-label={recolhida ? (silenciado ? "Tirar do silêncio" : "Silenciar") : undefined}
          title={recolhida ? (silenciado ? "Tirar do silêncio" : "Silenciar") : "Sem som nem notificação; o número continua no menu"}
          onClick={alternarSilencio}
        >
          {silenciado ? <Bell aria-hidden /> : <BellOff aria-hidden />}
          {recolhida ? null : silenciado ? "Tirar do silêncio" : "Silenciar"}
        </Button>
      ) : null}
      <Button
        variant="ghost"
        className={classeBotao}
        aria-label={recolhida ? "Sair" : undefined}
        title={recolhida ? "Sair" : undefined}
        onClick={() => void sair()}
      >
        <LogOut aria-hidden />
        {recolhida ? null : "Sair"}
      </Button>
      {alternarBarra ? (
        <Button
          variant="ghost"
          className={classeBotao}
          aria-label={rotuloBarra}
          title={rotuloBarra}
          onClick={alternarBarra}
        >
          {recolhida ? <PanelLeftOpen aria-hidden /> : <PanelLeftClose aria-hidden />}
          {recolhida ? null : rotuloBarra}
        </Button>
      ) : null}
    </div>
  )
}
