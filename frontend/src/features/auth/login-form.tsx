"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { useRef, useState, type FormEvent } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { CampoSenha } from "@/components/ui/campo-senha"
import { Input } from "@/components/ui/input"
import { Horizonte, Logotipo } from "@/components/ui/marca"
import { VerificacaoHumana, type VerificacaoHumanaRef } from "@/components/ui/verificacao-humana"
import { api } from "@/lib/api"
import { ROTA_DO_VENDEDOR, sanitizarVolta, useSessao } from "@/lib/sessao"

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
        // vendedor sem rota pedida cai em Conversas; admin sem rota pedida cai na tela Lojas (sem loja escolhida o kanban o mandaria para lá de qualquer jeito)
        router.replace(data.admin && !volta ? "/lojas" : data.papel === "vendedor" && !volta ? ROTA_DO_VENDEDOR : sanitizarVolta(volta))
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
    // Escopo escuro local: a tela é preta nos dois temas (spec 018).
    <main className="dark relative flex min-h-screen items-center justify-center overflow-hidden bg-background p-6 text-foreground">
      {/* Arco mais largo que a tela e deslocado para baixo: só o topo aparece, abaixo do formulário. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute bottom-0 left-1/2 w-[160%] -translate-x-1/2 translate-y-[60%]"
      >
        <Horizonte />
      </div>
      <div className="relative flex w-full max-w-sm flex-col gap-8">
        <div className="flex flex-col items-center gap-3 text-center">
          <Logotipo tamanho="lg" registro />
          <p className="text-balance text-sm text-muted-foreground">Inteligência de negócio através de IA.</p>
        </div>
        <form onSubmit={enviar} noValidate className="flex w-full flex-col gap-4">
          <div>
            <h1 className="font-heading text-xl font-semibold">Entrar</h1>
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
    </main>
  )
}
