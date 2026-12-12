"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useRef, useState, type FormEvent } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { CampoSenha } from "@/components/ui/campo-senha"
import { Input } from "@/components/ui/input"
import { ArteEixo, Logotipo } from "@/components/ui/marca"
import { VerificacaoHumana, type VerificacaoHumanaRef } from "@/components/ui/verificacao-humana"
import { api } from "@/lib/api"
import { sanitizarVolta, useSessao } from "@/lib/sessao"

type Cliente = Pick<typeof api, "POST">

/** "Muitas tentativas, tente em X min": `Retry-After` em segundos, arredondado para cima (mín. 1). */
function mensagemLimite(retryAfter: string | null): string {
  const segundos = Number(retryAfter)
  if (!retryAfter || !Number.isFinite(segundos) || segundos <= 0) {
    return "Muitas tentativas, tente novamente em instantes"
  }
  return `Muitas tentativas, tente em ${Math.max(1, Math.ceil(segundos / 60))} min`
}

const MENSAGEM_VERIFICACAO = "Não foi possível confirmar que você não é um robô. Tente de novo."

/** O 400 da verificação foge do padrão `{erros: [...]}`: vem `{detail: "verificacao_humana"}` (spec 027). */
function falhouVerificacao(erro: unknown): boolean {
  return typeof erro === "object" && erro !== null && (erro as { detail?: unknown }).detail === "verificacao_humana"
}

export function LoginForm({
  cliente = api,
  siteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY,
}: {
  cliente?: Cliente
  /** Chave pública do Turnstile; sem ela o login funciona sem a verificação. */
  siteKey?: string
}) {
  const router = useRouter()
  const params = useSearchParams()
  const { definirIdentidade } = useSessao()
  const [email, setEmail] = useState("")
  const [senha, setSenha] = useState("")
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [token, setToken] = useState<string | null>(null)
  const verificacao = useRef<VerificacaoHumanaRef>(null)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (!email.trim() || !senha) {
      setErro("Informe e-mail e senha")
      return
    }
    if (siteKey && !token) return
    setEnviando(true)
    setErro(null)
    try {
      const { data, error, response } = await cliente.POST("/auth/login", {
        body: { email: email.trim(), senha, ...(siteKey && token ? { turnstile_token: token } : {}) },
      })
      if (data) {
        definirIdentidade(data)
        const volta = params.get("volta")
        // admin sem rota pedida cai na tela Lojas (sem loja escolhida o kanban o mandaria para lá de qualquer jeito)
        router.replace(data.admin && !volta ? "/lojas" : sanitizarVolta(volta))
        return
      }
      // o token é de uso único: qualquer falha pede outro ao widget
      verificacao.current?.reiniciar()
      setErro(
        response.status === 429
          ? mensagemLimite(response.headers.get("Retry-After"))
          : response.status === 401
            ? "E-mail ou senha incorretos"
            : response.status === 400 && falhouVerificacao(error)
              ? MENSAGEM_VERIFICACAO
              : "Não foi possível entrar. Tente novamente.",
      )
    } catch {
      verificacao.current?.reiniciar()
      setErro("Não foi possível entrar. Tente novamente.")
    } finally {
      setEnviando(false)
    }
  }

  return (
    // Escopo escuro local: a tela é Deep Space nos dois temas (spec 018). Duas colunas a partir de `lg` (spec 030).
    <main className="dark flex min-h-screen overflow-hidden bg-background text-foreground">
      <div
        data-slot="coluna-marca"
        className="hidden flex-1 flex-col justify-between px-12 pb-12 pt-10 lg:flex"
      >
        <Link href="/" className="w-fit">
          <Logotipo tamanho="md" />
        </Link>
        <ArteEixo className="mx-auto max-w-180" />
        <div className="flex flex-col gap-3">
          <p className="font-heading text-4xl font-semibold leading-tight">Inteligência no seu eixo.</p>
          {/* texto-longo-ok: frase da marca em duas orações, aprovada na spec 030 */}
          <p className="text-base text-muted-foreground">A IA atende. Seu vendedor fecha.</p>
        </div>
      </div>
      <div
        data-slot="coluna-formulario"
        className="flex w-full flex-col items-center justify-center bg-card px-8 py-12 lg:w-110 lg:shrink-0 lg:border-l lg:border-border"
      >
        <div className="flex w-full max-w-90 flex-col gap-7">
          <Link href="/" className="w-fit lg:hidden">
            <Logotipo tamanho="md" />
          </Link>
          <form onSubmit={enviar} noValidate className="flex w-full flex-col gap-4">
            <div>
              <h1 className="font-heading text-3xl font-semibold">Entrar</h1>
              <p className="mt-1 text-sm text-muted-foreground">Acesse o painel de atendimento da loja.</p>
            </div>
            <Campo label="E-mail">
              {(c) => (
                <Input
                  {...c}
                  type="email"
                  autoComplete="username"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              )}
            </Campo>
            <CampoSenha label="Senha" value={senha} onChange={setSenha} />
            {erro ? (
              <p role="alert" className="text-sm text-danger">
                {erro}
              </p>
            ) : null}
            <VerificacaoHumana ref={verificacao} siteKey={siteKey} onToken={setToken} tema="dark" />
            <Button type="submit" disabled={enviando || (!!siteKey && !token)}>
              Entrar
            </Button>
          </form>
        </div>
      </div>
    </main>
  )
}
