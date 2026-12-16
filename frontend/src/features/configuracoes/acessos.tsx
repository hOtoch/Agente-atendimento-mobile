"use client"

import { Copy } from "lucide-react"
import { useId, useState, type FormEvent, type ReactNode } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { Selo } from "@/components/ui/selo"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"

import {
  darAcesso,
  gerentesAtivos,
  linhasDosVendedores,
  redefinirSenha,
  tirarAcesso,
  useEquipe,
  type Acesso,
  type LinhaVendedor,
  type Resultado,
} from "./use-acessos"

/** Explicação do "?" (o título do painel a mostra ao lado do nome). */
export const AJUDA_ACESSOS =
  "Cada vendedor entra com o próprio login e vê só as conversas dele. O gerente vê tudo. A senha provisória aparece uma vez, e a pessoa troca no primeiro acesso."

const MOTIVO_ULTIMO_GERENTE = "A loja precisa de ao menos um gerente."

type Papel = "vendedor" | "gerente"

type Dialogo =
  | { tipo: "dar"; linha: LinhaVendedor }
  | { tipo: "gerente" }
  | { tipo: "tirar"; acesso: Acesso; nome: string }
  | { tipo: "senha"; email: string; senha: string }

/** Senha provisória: só vive neste estado. Ao fechar o diálogo ela some e o servidor não a mostra de novo. */
function DialogoSenhaProvisoria({ email, senha, onFechar }: { email: string; senha: string; onFechar: () => void }) {
  const toast = useToast()
  async function copiar() {
    try {
      await navigator.clipboard.writeText(senha)
      toast.sucesso("Senha copiada.")
    } catch {
      toast.erro("Não foi possível copiar a senha.")
    }
  }
  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Senha provisória</DialogTitle>
          <DialogDescription>A senha some ao fechar, então copie antes.</DialogDescription>
        </DialogHeader>
        <dl className="flex flex-col gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">E-mail</dt>
            <dd className="break-all font-medium">{email}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Senha</dt>
            <dd className="mt-1 flex items-center gap-2">
              <code className="flex-1 break-all rounded-md bg-muted px-2 py-1.5 font-mono text-sm text-foreground">
                {senha}
              </code>
              <Button variant="outline" size="sm" onClick={() => void copiar()}>
                <Copy aria-hidden data-icon="inline-start" />
                Copiar
              </Button>
            </dd>
          </div>
        </dl>
      </DialogContent>
    </Dialog>
  )
}

const OPCOES_PAPEL = [
  { valor: "vendedor", rotulo: "Vendedor" },
  { valor: "gerente", rotulo: "Gerente" },
]
const DICA_PAPEL: Record<Papel, string> = {
  vendedor: "Vê só as conversas dele.",
  gerente: "Vê tudo e entra no rodízio como vendedor.",
}

type DadosForm = { email: string; nome: string; papel: Papel }

/** Formulário de "Dar acesso" (e-mail e papel) ou "Criar gerente" (nome e e-mail). */
function DialogoForm({
  titulo,
  enviar,
  pedirNome,
  pedirPapel,
  onSucesso,
  onFechar,
}: {
  titulo: string
  enviar: (dados: DadosForm) => Promise<Resultado<{ email: string; senha: string }>>
  pedirNome?: boolean
  pedirPapel?: boolean
  onSucesso: (email: string, senha: string) => void
  onFechar: () => void
}) {
  const [email, setEmail] = useState("")
  const [nome, setNome] = useState("")
  const [papel, setPapel] = useState<Papel>("vendedor")
  const [erroEmail, setErroEmail] = useState<string>()
  const [erroNome, setErroNome] = useState<string>()
  const [erroGeral, setErroGeral] = useState<string>()
  const [enviando, setEnviando] = useState(false)

  async function submeter(e: FormEvent) {
    e.preventDefault()
    const emailLimpo = email.trim()
    const invalidoEmail = !emailLimpo.includes("@") || /\s/.test(emailLimpo)
    const semNome = Boolean(pedirNome) && nome.trim() === ""
    setErroEmail(invalidoEmail ? "Informe um e-mail válido." : undefined)
    setErroNome(semNome ? "Informe o nome." : undefined)
    setErroGeral(undefined)
    if (invalidoEmail || semNome) return
    setEnviando(true)
    const r = await enviar({ email: emailLimpo, nome: nome.trim(), papel })
    setEnviando(false)
    if (r.ok) return onSucesso(r.dados.email, r.dados.senha)
    if (r.campo === "email") setErroEmail(r.erro)
    else setErroGeral(r.erro)
  }

  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{titulo}</DialogTitle>
        </DialogHeader>
        <form onSubmit={(e) => void submeter(e)} noValidate className="flex flex-col gap-4">
          {pedirNome ? (
            <Campo label="Nome" erro={erroNome}>
              {(c) => <Input {...c} value={nome} autoComplete="off" onChange={(e) => setNome(e.target.value)} />}
            </Campo>
          ) : null}
          <Campo label="E-mail" erro={erroEmail}>
            {(c) => (
              <Input {...c} type="email" value={email} autoComplete="off" onChange={(e) => setEmail(e.target.value)} />
            )}
          </Campo>
          {pedirPapel ? (
            <div className="flex flex-col gap-2">
              <GrupoOpcoes
                modo="unica"
                rotulo="Papel"
                opcoes={OPCOES_PAPEL}
                valor={papel}
                onChange={(v) => setPapel(v as Papel)}
              />
              <p className="text-xs text-muted-foreground">{DICA_PAPEL[papel]}</p>
            </div>
          ) : null}
          {erroGeral ? (
            <p role="alert" className="text-sm text-danger">
              {erroGeral}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onFechar}>
              Cancelar
            </Button>
            <Button type="submit" disabled={enviando}>
              {titulo.startsWith("Criar") ? "Criar gerente" : "Dar acesso"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DialogoTirar({
  nome,
  tirar,
  onTirado,
  onFechar,
}: {
  nome: string
  tirar: () => Promise<Resultado<null>>
  onTirado: () => void
  onFechar: () => void
}) {
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string>()
  async function confirmar() {
    setEnviando(true)
    const r = await tirar()
    setEnviando(false)
    if (r.ok) onTirado()
    else setErro(r.erro)
  }
  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{`Tirar o acesso de ${nome}?`}</DialogTitle>
          <DialogDescription>A pessoa perde o acesso na hora.</DialogDescription>
        </DialogHeader>
        {erro ? (
          <p role="alert" className="text-sm text-danger">
            {erro}
          </p>
        ) : null}
        <DialogFooter>
          <Button variant="outline" onClick={onFechar}>
            Cancelar
          </Button>
          <Button variant="destructive" disabled={enviando} onClick={() => void confirmar()}>
            Tirar acesso
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Uma linha da lista: nome, estado e as ações. */
function LinhaAcesso({
  nome,
  estado,
  acoes,
}: {
  nome: string
  estado: ReactNode
  acoes: ReactNode
}) {
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border bg-card p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-1">
          <span data-nome className="text-sm font-medium text-foreground">
            {nome}
          </span>
          <div className="flex min-w-0 flex-wrap items-center gap-2 break-all">{estado}</div>
        </div>
        <div className="flex flex-wrap items-center gap-2">{acoes}</div>
      </div>
    </li>
  )
}

/** Botão "Tirar acesso": o último gerente ativo fica desabilitado, com o motivo ligado ao botão. */
function BotaoTirar({ nome, ultimoGerente, onClick }: { nome: string; ultimoGerente: boolean; onClick: () => void }) {
  const motivoId = useId()
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        aria-label={`Tirar acesso de ${nome}`}
        disabled={ultimoGerente}
        aria-describedby={ultimoGerente ? motivoId : undefined}
        onClick={onClick}
      >
        Tirar acesso
      </Button>
      {ultimoGerente ? (
        <p id={motivoId} className="basis-full text-xs text-muted-foreground">
          {MOTIVO_ULTIMO_GERENTE}
        </p>
      ) : null}
    </>
  )
}

/**
 * Painel do ajuste "Equipe e acessos": o estado do acesso de cada vendedor ativo (dar, redefinir senha, tirar)
 * e os gerentes (criar, tirar). A senha provisória aparece uma vez, num diálogo.
 */
export function AcessosPainel({
  cliente,
  lojaId,
  onSalvo,
}: {
  cliente: Cliente
  lojaId: string
  onSalvo?: () => void
}) {
  const toast = useToast()
  const { equipe, status, recarregar } = useEquipe(cliente, lojaId)
  const [dialogo, setDialogo] = useState<Dialogo | null>(null)

  function mudou() {
    recarregar()
    onSalvo?.()
  }

  function senhaMostrada(email: string, senha: string) {
    mudou()
    setDialogo({ tipo: "senha", email, senha })
  }

  async function redefinir(acesso: Acesso) {
    const r = await redefinirSenha(cliente, lojaId, acesso.usuario_id)
    if (r.ok) senhaMostrada(acesso.email, r.dados.senha)
    else toast.erro(r.erro)
  }

  if (equipe === null) {
    return status === "erro" ? (
      <div className="flex flex-col items-start gap-3">
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar a equipe.
        </p>
        <Button variant="outline" size="sm" onClick={recarregar}>
          Tentar de novo
        </Button>
      </div>
    ) : (
      <Skeleton aria-busy="true" className="h-24 w-full" />
    )
  }

  const ultimoGerente = gerentesAtivos(equipe.acessos).length <= 1
  const gerentes = gerentesAtivos(equipe.acessos)
  const linhas = linhasDosVendedores(equipe)

  const estadoDoVendedor = (l: LinhaVendedor): ReactNode => {
    if (l.situacao === "com" && l.acesso) {
      return (
        <>
          <Selo tom="sucesso">{l.acesso.email}</Selo>
          {l.acesso.papel === "gerente" ? <Badge variant="outline">Gerente</Badge> : null}
        </>
      )
    }
    return l.situacao === "tirado" ? <Selo tom="aviso">Acesso tirado</Selo> : <Selo tom="neutro">Sem acesso</Selo>
  }

  const pedirTirar = (acesso: Acesso, nome: string) => setDialogo({ tipo: "tirar", acesso, nome })

  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="acessos-vendedores" className="flex flex-col gap-3">
        <h3 id="acessos-vendedores" className="font-heading text-sm font-semibold">
          Vendedores
        </h3>
        {linhas.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum vendedor ativo em Minha loja.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {linhas.map((l) => {
              const nome = l.vendedor.nome
              const acesso = l.situacao === "com" ? l.acesso : null
              return (
                <LinhaAcesso
                  key={l.vendedor.id}
                  nome={nome}
                  estado={estadoDoVendedor(l)}
                  acoes={
                    acesso ? (
                      <>
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={`Redefinir senha de ${nome}`}
                          onClick={() => void redefinir(acesso)}
                        >
                          Redefinir senha
                        </Button>
                        <BotaoTirar
                          nome={nome}
                          ultimoGerente={acesso.papel === "gerente" && ultimoGerente}
                          onClick={() => pedirTirar(acesso, nome)}
                        />
                      </>
                    ) : (
                      <Button size="sm" aria-label={`Dar acesso a ${nome}`} onClick={() => setDialogo({ tipo: "dar", linha: l })}>
                        Dar acesso
                      </Button>
                    )
                  }
                />
              )
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="acessos-gerentes" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <h3 id="acessos-gerentes" className="font-heading text-sm font-semibold">
            Gerentes
          </h3>
          <Button variant="outline" size="sm" onClick={() => setDialogo({ tipo: "gerente" })}>
            Criar gerente
          </Button>
        </div>
        <ul className="flex flex-col gap-2">
          {gerentes.map((g) => {
            const nome = g.nome ?? g.email
            return (
              <LinhaAcesso
                key={g.usuario_id}
                nome={nome}
                estado={g.nome ? <span className="text-sm text-muted-foreground">{g.email}</span> : null}
                acoes={
                  <>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`Redefinir senha de ${nome}`}
                      onClick={() => void redefinir(g)}
                    >
                      Redefinir senha
                    </Button>
                    <BotaoTirar nome={nome} ultimoGerente={ultimoGerente} onClick={() => pedirTirar(g, nome)} />
                  </>
                }
              />
            )
          })}
        </ul>
      </section>

      {dialogo?.tipo === "dar" ? (
        <DialogoForm
          titulo={`Dar acesso a ${dialogo.linha.vendedor.nome}`}
          pedirPapel
          enviar={async ({ email, papel }) => {
            const r = await darAcesso(cliente, lojaId, { email, papel, vendedor_id: dialogo.linha.vendedor.id })
            return r.ok ? { ok: true, dados: { email: r.dados.acesso.email, senha: r.dados.senha } } : r
          }}
          onSucesso={senhaMostrada}
          onFechar={() => setDialogo(null)}
        />
      ) : null}
      {dialogo?.tipo === "gerente" ? (
        <DialogoForm
          titulo="Criar gerente"
          pedirNome
          enviar={async ({ email, nome }) => {
            const r = await darAcesso(cliente, lojaId, { email, papel: "gerente", nome })
            return r.ok ? { ok: true, dados: { email: r.dados.acesso.email, senha: r.dados.senha } } : r
          }}
          onSucesso={senhaMostrada}
          onFechar={() => setDialogo(null)}
        />
      ) : null}
      {dialogo?.tipo === "tirar" ? (
        <DialogoTirar
          nome={dialogo.nome}
          tirar={() => tirarAcesso(cliente, lojaId, dialogo.acesso.usuario_id)}
          onTirado={() => {
            mudou()
            setDialogo(null)
          }}
          onFechar={() => setDialogo(null)}
        />
      ) : null}
      {dialogo?.tipo === "senha" ? (
        <DialogoSenhaProvisoria email={dialogo.email} senha={dialogo.senha} onFechar={() => setDialogo(null)} />
      ) : null}
    </div>
  )
}
