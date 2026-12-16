"use client"

import { usePathname, useRouter } from "next/navigation"
import {
  createContext,
  Suspense,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { api, registrarAoNaoAutorizado, type Identidade } from "@/lib/api"
import type { components } from "@/lib/api/schema"

import { ehRotaDeLoja, ehRotaPublica, rotaDoVendedor, ROTA_DO_VENDEDOR, urlLogin } from "./volta"

type Cliente = Pick<typeof api, "GET" | "POST">

type CamposDoPapel = "papel" | "vendedor_id" | "nome"
/** Identidade como o login e a troca de senha a entregam: os campos do papel são opcionais (ficam os da sessão). */
export type IdentidadeNova = Omit<Identidade, CamposDoPapel> & Partial<Pick<Identidade, CamposDoPapel>>

/** Linha de `GET /admin/lojas` (a lista que o admin vê). */
export type LojaAdmin = components["schemas"]["LojaAdminSchema"]

/** Onde o admin guarda a loja escolhida (sobrevive ao recarregar a página). */
export const CHAVE_LOJA_ADMIN = "admin.loja"

export type Sessao = {
  /** Lojista: a loja dele. Admin: a loja escolhida ("" se nenhuma). */
  lojaId: string
  lojaNome: string
  email: string
  senhaProvisoria: boolean
  /** Admin: a da loja escolhida. */
  situacaoAgente: NonNullable<Identidade["situacao_agente"]>
  /** `gerente` | `vendedor` do login da loja (sessão antiga sem papel = gerente); `null` no admin geral. */
  papel: Identidade["papel"]
  /** Vendedor ligado ao login (o do vendedor; o do gerente só depois de assumir uma conversa). */
  vendedorId: string | null
  /** Nome de quem está logado (o menu cai no e-mail sem nome). */
  nome: string | null
  /** Login de admin geral (sem loja; vê Lojas e "Qualidade da IA"); lido do servidor, nunca decide acesso sozinho. */
  admin: boolean
  /** Admin: escolhe a loja que vai ver (`null` sai da loja) e lembra no navegador; lojista: não faz nada. */
  escolherLoja: (lojaId: string | null) => void
  /** `GET /admin/lojas` (vazio para o lojista). */
  lojasDoAdmin: LojaAdmin[]
  /** Admin: busca a lista de lojas de novo (e apaga a escolha que não existe mais). */
  recarregarLojas: () => Promise<void>
  /** Atualiza a identidade em memória (login, troca de senha); papel, vendedor e nome que não vêm ficam como estavam. */
  definirIdentidade: (identidade: IdentidadeNova) => void
  /** Busca `/auth/eu` de novo (ex.: depois de enviar o onboarding); em falha mantém a identidade atual. */
  recarregarIdentidade: () => Promise<void>
  /** Encerra a sessão no servidor e volta ao login. */
  sair: () => Promise<void>
}

const SessaoContext = createContext<Sessao | null>(null)

export function useSessao(): Sessao {
  const sessao = useContext(SessaoContext)
  if (!sessao) throw new Error("useSessao precisa estar dentro de <SessaoProvider>.")
  return sessao
}

/** A sessão, ou `null` fora do `SessaoProvider` (telas isoladas, vitrine). */
export function useSessaoOpcional(): Sessao | null {
  return useContext(SessaoContext)
}

/** Vendedor? Fora do provider vale `false`. */
export function useEhVendedor(): boolean {
  return useContext(SessaoContext)?.papel === "vendedor"
}

/** "Resetar conversa" é só do gerente. Fora do `SessaoProvider` (testes de tela, vitrine) vale `true`. */
export function usePodeResetar(): boolean {
  const sessao = useContext(SessaoContext)
  return sessao === null || sessao.papel === "gerente"
}

/**
 * Pode agir na tela (responder, assumir, arrastar card, conectar WhatsApp)? O lojista sim; o admin só consulta
 * (o servidor também recusa). Fora do `SessaoProvider` (testes de tela, vitrine) vale `true`.
 */
export function usePodeAgir(): boolean {
  return useContext(SessaoContext)?.admin !== true
}

/** `anonima`: sessão encerrada/expirada; só volta a buscar `/auth/eu` depois de passar por uma rota pública. */
type Estado = "carregando" | "ok" | "falha" | "anonima"

function Carregando() {
  return (
    <div role="status" aria-label="Carregando" className="flex min-h-screen gap-6 p-6">
      <Skeleton className="h-full min-h-96 w-sidebar" />
      <div className="flex flex-1 flex-col gap-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    </div>
  )
}

/**
 * Guarda de sessão do painel: carrega `GET /auth/eu`, expõe a loja da sessão e redireciona
 * (401/403 → `/login?volta=`; senha provisória → `/conta/senha`). Rotas públicas passam direto.
 * O `Suspense` cobre o `usePathname()` das rotas dinâmicas (Cache Components).
 */
export function SessaoProvider({ children, cliente = api }: { children: ReactNode; cliente?: Cliente }) {
  return (
    <Suspense fallback={null}>
      <Guarda cliente={cliente}>{children}</Guarda>
    </Suspense>
  )
}

function Guarda({ children, cliente }: { children: ReactNode; cliente: Cliente }) {
  const pathname = usePathname()
  const router = useRouter()
  const publica = ehRotaPublica(pathname)
  const [identidade, setIdentidade] = useState<Identidade | null>(null)
  const [estado, setEstado] = useState<Estado>("carregando")
  // `null` = a lista não chegou (falha de rede): a escolha lembrada vale até haver lista para conferir
  const [lojas, setLojas] = useState<LojaAdmin[] | null>(null)
  const [lojaEscolhida, setLojaEscolhida] = useState<string | null>(null)
  // admin: a lista de lojas ainda não chegou (a escolha lembrada só vale depois de conferida com ela)
  const [lojasProntas, setLojasProntas] = useState(false)

  // Depois de encerrar/expirar a sessão só se busca `/auth/eu` de novo após passar por rota pública.
  const passouPorPublica = useRef(false)
  useEffect(() => {
    if (publica) passouPorPublica.current = true
  }, [publica])

  const irParaLogin = useCallback(() => {
    passouPorPublica.current = false
    setLojas(null)
    setLojaEscolhida(null)
    setLojasProntas(false)
    setIdentidade(null)
    setEstado("anonima")
    const busca = typeof window !== "undefined" && window.location.pathname === pathname ? window.location.search : ""
    router.replace(urlLogin(pathname + busca))
  }, [pathname, router])

  useEffect(() => {
    if (publica) return
    return registrarAoNaoAutorizado(irParaLogin)
  }, [publica, irParaLogin])

  useEffect(() => {
    if (publica) return
    if (estado === "anonima" ? !passouPorPublica.current : estado !== "carregando") return
    let ativo = true
    cliente
      .GET("/auth/eu")
      .then(({ data, response }) => {
        if (!ativo) return
        if (data) {
          setIdentidade(data)
          setEstado("ok")
        } else if (response.status === 401 || response.status === 403) {
          irParaLogin()
        } else {
          setEstado("falha")
        }
      })
      .catch(() => {
        if (ativo) setEstado("falha")
      })
    return () => {
      ativo = false
    }
  }, [publica, estado, cliente, irParaLogin])

  const provisoria = identidade?.senha_provisoria === true && pathname !== "/conta/senha"
  useEffect(() => {
    if (!publica && provisoria) router.replace("/conta/senha")
  }, [publica, provisoria, router])

  const ehAdmin = identidade?.admin === true

  useEffect(() => {
    if (publica || !ehAdmin || lojasProntas) return
    let ativo = true
    cliente
      .GET("/admin/lojas")
      .then(({ data }) => data ?? null)
      .catch(() => null)
      .then((lista) => {
        if (!ativo) return
        setLojas(lista)
        setLojaEscolhida(lerEscolha())
        setLojasProntas(true)
      })
    return () => {
      ativo = false
    }
  }, [publica, ehAdmin, lojasProntas, cliente])

  // Loja escolhida que não está mais na lista (foi apagada) deixa de valer e é esquecida no navegador.
  const escolhaValida =
    lojaEscolhida && (lojas === null || lojas.some((l) => l.id === lojaEscolhida)) ? lojaEscolhida : null
  const escolhaPerdida = lojaEscolhida !== null && escolhaValida === null
  useEffect(() => {
    if (escolhaPerdida) apagarEscolha()
  }, [escolhaPerdida])

  const escolherLoja = useCallback(
    (id: string | null) => {
      if (!ehAdmin) return
      setLojaEscolhida(id)
      if (id) guardarEscolha(id)
      else apagarEscolha()
    },
    [ehAdmin],
  )

  const recarregarLojas = useCallback(async () => {
    if (!ehAdmin) return
    try {
      const { data } = await cliente.GET("/admin/lojas")
      if (data) setLojas(data)
    } catch {
      // mantém a lista atual
    }
  }, [ehAdmin, cliente])

  const definirIdentidade = useCallback((nova: IdentidadeNova) => {
    setIdentidade((atual) => ({
      papel: atual?.papel ?? null,
      vendedor_id: atual?.vendedor_id ?? null,
      nome: atual?.nome ?? null,
      ...nova,
    }))
    setEstado("ok")
  }, [])

  const recarregarIdentidade = useCallback(async () => {
    try {
      const { data } = await cliente.GET("/auth/eu")
      if (data) setIdentidade(data)
    } catch {
      // mantém a identidade atual; o próximo carregamento tenta de novo
    }
  }, [cliente])

  const sair = useCallback(async () => {
    try {
      await cliente.POST("/auth/logout")
    } finally {
      passouPorPublica.current = false
      apagarEscolha()
      setLojas(null)
      setLojaEscolhida(null)
      setLojasProntas(false)
      setIdentidade(null)
      setEstado("anonima")
      router.replace("/login")
    }
  }, [cliente, router])

  const valor = useMemo<Sessao | null>(() => {
    if (!identidade) return null
    // admin: a loja é a escolhida na lista; lojista: a dele
    const escolhida = identidade.admin ? lojas?.find((l) => l.id === escolhaValida) : undefined
    return {
      lojaId: identidade.admin ? (escolhaValida ?? "") : (identidade.loja_id ?? ""),
      lojaNome: identidade.admin ? (escolhida?.nome ?? "") : (identidade.loja_nome ?? ""),
      email: identidade.email,
      senhaProvisoria: identidade.senha_provisoria,
      situacaoAgente: identidade.admin
        ? (escolhida?.situacao ?? "liberado")
        : (identidade.situacao_agente ?? "liberado"),
      admin: identidade.admin,
      // login de loja sem papel (sessão de antes dos papéis) é gerente
      papel: identidade.admin ? null : (identidade.papel ?? "gerente"),
      vendedorId: identidade.vendedor_id ?? null,
      nome: identidade.nome ?? null,
      escolherLoja,
      lojasDoAdmin: identidade.admin ? (lojas ?? []) : [],
      recarregarLojas,
      definirIdentidade,
      recarregarIdentidade,
      sair,
    }
  }, [identidade, lojas, escolhaValida, escolherLoja, recarregarLojas, definirIdentidade, recarregarIdentidade, sair])

  // admin sem loja escolhida não abre tela de loja: volta para a lista, com o aviso
  const semLojaEscolhida = valor?.admin === true && lojasProntas && valor.lojaId === "" && ehRotaDeLoja(pathname)
  useEffect(() => {
    if (!publica && !provisoria && semLojaEscolhida) router.replace("/lojas?aviso=escolha-loja")
  }, [publica, provisoria, semLojaEscolhida, router])

  // vendedor em tela que não é dele: vai para Conversas (o servidor recusa de qualquer jeito)
  const foraDoPapel = valor?.papel === "vendedor" && !ehRotaPublica(pathname) && !rotaDoVendedor(pathname)
  useEffect(() => {
    if (!publica && !provisoria && foraDoPapel) router.replace(ROTA_DO_VENDEDOR)
  }, [publica, provisoria, foraDoPapel, router])

  if (publica) {
    // Rotas públicas não leem a sessão, mas o login precisa gravar a identidade ao entrar.
    return (
      <SessaoContext.Provider
        value={valor ?? semIdentidade(definirIdentidade, recarregarIdentidade, sair, escolherLoja, recarregarLojas)}
      >
        {children}
      </SessaoContext.Provider>
    )
  }

  if (estado === "falha") {
    return (
      <div role="alert" className="flex min-h-screen flex-col items-center justify-center gap-3 p-6 text-center">
        <p className="text-sm text-muted-foreground">Não foi possível carregar a sessão.</p>
        <Button variant="outline" onClick={() => setEstado("carregando")}>
          Tentar de novo
        </Button>
      </div>
    )
  }

  if (!valor || provisoria || (valor.admin && !lojasProntas) || semLojaEscolhida || foraDoPapel) return <Carregando />

  return <SessaoContext.Provider value={valor}>{children}</SessaoContext.Provider>
}

function semIdentidade(
  definirIdentidade: Sessao["definirIdentidade"],
  recarregarIdentidade: Sessao["recarregarIdentidade"],
  sair: Sessao["sair"],
  escolherLoja: Sessao["escolherLoja"],
  recarregarLojas: Sessao["recarregarLojas"],
): Sessao {
  return {
    lojaId: "",
    lojaNome: "",
    email: "",
    senhaProvisoria: false,
    situacaoAgente: "liberado",
    admin: false,
    papel: null,
    vendedorId: null,
    nome: null,
    escolherLoja,
    lojasDoAdmin: [],
    recarregarLojas,
    definirIdentidade,
    recarregarIdentidade,
    sair,
  }
}

function lerEscolha(): string | null {
  try {
    return localStorage.getItem(CHAVE_LOJA_ADMIN)
  } catch {
    return null
  }
}

function guardarEscolha(id: string) {
  try {
    localStorage.setItem(CHAVE_LOJA_ADMIN, id)
  } catch {
    // navegador sem armazenamento: a escolha vale só nesta sessão
  }
}

function apagarEscolha() {
  try {
    localStorage.removeItem(CHAVE_LOJA_ADMIN)
  } catch {
    // idem
  }
}
