"use client"

import { useEffect, useState } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"

import { errosPorCampo } from "./formulario"
import type { Cliente } from "./grades"
import { useRegistrarSalvar, type RegistrarSalvar } from "./salvar-aba"

type Dados = {
  aceita_pix: boolean
  aceita_debito: boolean
  aceita_credito: boolean
  aceita_entrada_mais_credito: boolean
  chave_pix_tipo?: string | null
  chave_pix?: string | null
  chave_pix_favorecido?: string | null
  moedas?: string[]
}

type Form = {
  aceita_pix: boolean
  aceita_debito: boolean
  aceita_credito: boolean
  chave_pix_tipo: string
  chave_pix: string
  chave_pix_favorecido: string
  moedas: string[]
}

const SEM_CHAVE = "nenhuma"

type Forma = "pix" | "debito" | "credito"

const OPCOES_FORMAS: OpcaoGrupo[] = [
  { valor: "pix", rotulo: "Pix" },
  { valor: "debito", rotulo: "Débito" },
  { valor: "credito", rotulo: "Cartão de crédito" },
]

function formasMarcadas(f: Form): Forma[] {
  const marcadas: Forma[] = []
  if (f.aceita_pix) marcadas.push("pix")
  if (f.aceita_debito) marcadas.push("debito")
  if (f.aceita_credito) marcadas.push("credito")
  return marcadas
}

/** Moedas extras aceitas; o real é sempre aceito e não entra na lista. Ordem fixa para o PUT. */
const OPCOES_MOEDAS: OpcaoGrupo[] = [
  { valor: "dolar", rotulo: "Dólar" },
  { valor: "guarani", rotulo: "Guarani" },
  { valor: "peso", rotulo: "Peso" },
]

const TIPOS_CHAVE = [
  { value: SEM_CHAVE, label: "Não informada" },
  { value: "cpf", label: "CPF" },
  { value: "cnpj", label: "CNPJ" },
  { value: "email", label: "E-mail" },
  { value: "telefone", label: "Telefone" },
  { value: "aleatoria", label: "Chave aleatória" },
]

const DICAS_CHAVE: Record<string, string> = {
  cpf: "11 dígitos, com ou sem pontuação.",
  cnpj: "14 caracteres, com ou sem pontuação.",
  email: "Ex.: pix@loja.com.br.",
  telefone: "Com DDD, ex.: (11) 91234-5678.",
  aleatoria: "Código no formato 8-4-4-4-12 gerado pelo banco.",
}

function paraForm(d: Dados): Form {
  return {
    aceita_pix: d.aceita_pix,
    aceita_debito: d.aceita_debito,
    aceita_credito: d.aceita_credito,
    chave_pix_tipo: d.chave_pix_tipo ?? SEM_CHAVE,
    chave_pix: d.chave_pix ?? "",
    chave_pix_favorecido: d.chave_pix_favorecido ?? "",
    moedas: d.moedas ?? [],
  }
}

/** Texto em branco vira `null`: os três campos da chave vazios = sem chave cadastrada. */
function ouNulo(texto: string): string | null {
  return texto.trim() === "" ? null : texto.trim()
}

function paraCorpo(f: Form) {
  return {
    aceita_pix: f.aceita_pix,
    aceita_debito: f.aceita_debito,
    aceita_credito: f.aceita_credito,
    chave_pix_tipo: f.chave_pix_tipo === SEM_CHAVE ? null : f.chave_pix_tipo,
    chave_pix: ouNulo(f.chave_pix),
    chave_pix_favorecido: ouNulo(f.chave_pix_favorecido),
    moedas: OPCOES_MOEDAS.map((o) => o.valor).filter((m) => f.moedas.includes(m)),
  }
}

export function PassoPagamento({
  cliente,
  lojaId,
  aoSalvar,
  registrarSalvar,
}: {
  cliente: Cliente
  lojaId: string
  aoSalvar: () => void
  /** No onboarding em abas o rodapé salva (some o botão Salvar do passo). */
  registrarSalvar?: RegistrarSalvar
}) {
  const toast = useToast()
  const [form, setForm] = useState<Form | null>(null)
  const [entradaMaisCartao, setEntradaMaisCartao] = useState(false)
  const [erros, setErros] = useState<Record<string, string>>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/pagamento", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) {
          setFalha("Não foi possível carregar as formas de pagamento.")
          return
        }
        setForm(paraForm(data))
        setEntradaMaisCartao(data.aceita_entrada_mais_credito)
      })
      .catch(() => ativo && setFalha("Não foi possível carregar as formas de pagamento."))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  function alterar<K extends keyof Form>(campo: K, valor: Form[K]) {
    setForm((atual) => (atual ? { ...atual, [campo]: valor } : atual))
    setErros((atual) => {
      if (!(campo in atual)) return atual
      const resto = { ...atual }
      delete resto[campo]
      return resto
    })
  }

  async function salvar(): Promise<boolean> {
    if (!form) return true
    setSalvando(true)
    try {
      const { data, response, error } = await cliente.PUT("/lojas/{loja_id}/config/pagamento", {
        params: { path: { loja_id: lojaId } },
        body: paraCorpo(form),
      })
      if (response.ok && data) {
        setForm(paraForm(data))
        setEntradaMaisCartao(data.aceita_entrada_mais_credito)
        setErros({})
        setGerais([])
        toast.sucesso("Formas de pagamento: salvo.")
        aoSalvar()
        return true
      }
      const r = errosPorCampo(error)
      setErros(r.campos)
      setGerais(r.gerais)
      toast.erro("Corrija os campos destacados e salve de novo.")
      return false
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
      return false
    } finally {
      setSalvando(false)
    }
  }

  const pixSemChave =
    form !== null && form.aceita_pix && form.chave_pix.trim() === "" && form.chave_pix_tipo === SEM_CHAVE

  useRegistrarSalvar(registrarSalvar, "pagamento", salvar)
  const { aberta: ajudaAberta, textoId: ajudaId, alternar: alternarAjuda } = useAjuda()

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <p className="text-sm text-muted-foreground">A IA só oferece as formas ligadas aqui e recusa as demais.</p>
          <AjudaBotao rotulo="Formas de pagamento" aberta={ajudaAberta} textoId={ajudaId} aoAlternar={alternarAjuda} />
        </div>
        <AjudaTexto id={ajudaId} aberta={ajudaAberta}>
          A chave Pix fica guardada no sistema e só é passada ao cliente quando ele escolhe pagar no Pix.
        </AjudaTexto>
      </div>
      {falha ? (
        <p role="alert" className="text-sm text-danger">
          {falha}
        </p>
      ) : form === null ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
        </div>
      ) : (
        <>
          <CartaoPergunta
            titulo="Formas aceitas"
            dica="Marque todas as que a loja aceita."
            ajuda={
              <>
                Crédito: parcelado, até o máximo das regras de preço. Entrada + cartão:{" "}
                {entradaMaisCartao ? "aceita" : "não aceita"} (definido em Regras de preço; exige o crédito ligado).
              </>
            }
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="varias"
                opcoes={OPCOES_FORMAS}
                valor={formasMarcadas(form)}
                onChange={(formas) => {
                  alterar("aceita_pix", formas.includes("pix"))
                  alterar("aceita_debito", formas.includes("debito"))
                  alterar("aceita_credito", formas.includes("credito"))
                }}
              />
            )}
          </CartaoPergunta>

          <CartaoPergunta
            titulo="Moedas aceitas"
            dica="Real: sempre aceito; marque as outras moedas que a loja recebe em dinheiro."
            erro={erros.moedas}
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="varias"
                opcoes={OPCOES_MOEDAS}
                valor={form.moedas}
                onChange={(m) => alterar("moedas", m)}
              />
            )}
          </CartaoPergunta>

          <CartaoPergunta titulo="Tipo da chave" erro={erros.chave_pix_tipo}>
            {(p) => (
              <SeletorCampo
                controle={{ ...p, id: "chave-pix-tipo" }}
                valor={form.chave_pix_tipo}
                itens={TIPOS_CHAVE}
                aoMudar={(v) => alterar("chave_pix_tipo", v)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Chave Pix"
            dica={DICAS_CHAVE[form.chave_pix_tipo]}
            erro={erros.chave_pix}
          >
            {(p) => (
              <Input
                {...p}
                className="font-mono"
                value={form.chave_pix}
                onChange={(e) => alterar("chave_pix", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Favorecido"
            dica="Nome de quem recebe o Pix."
            erro={erros.chave_pix_favorecido}
          >
            {(p) => (
              <Input
                {...p}
                value={form.chave_pix_favorecido}
                onChange={(e) => alterar("chave_pix_favorecido", e.target.value)}
              />
            )}
          </CartaoPergunta>

          {pixSemChave ? (
            <p className="text-xs text-warning-foreground">
              Cadastre a chave Pix: sem ela a IA não consegue passar os dados do Pix ao cliente.
            </p>
          ) : null}
          {gerais.length > 0 ? (
            <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
              {gerais.map((g, i) => (
                <p key={i}>{g}</p>
              ))}
            </div>
          ) : null}
          {registrarSalvar ? null : (
            <div>
              <Button onClick={() => void salvar()} disabled={salvando}>
                {salvando ? "Salvando…" : "Salvar"}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
