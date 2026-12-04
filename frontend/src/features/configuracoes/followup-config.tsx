"use client"

import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Campo, type CampoControle } from "@/components/ui/campo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { useToast } from "@/components/ui/toast"
import { errosPorCampo } from "@/features/onboarding/formulario"
import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"
import type { components } from "@/lib/api/schema"

import {
  corpoParaForm,
  ETAPAS_FOLLOWUP,
  ETAPAS_TEXTO,
  formParaCorpo,
  validarForm,
  type ChaveEtapa,
  type ChaveTexto,
  type ErrosFollowup,
  type FormFollowup,
} from "./followup"

const LIGADO = [
  { value: "nao", label: "Desligado" },
  { value: "sim", label: "Ligado" },
]

type CampoSimples =
  | "max_tentativas"
  | "intervalo_horas"
  | "hora_inicio"
  | "hora_fim"
  | "max_dias_parado"
  | "recontato_antecedencia_dias"
  | "retorno_ia_minutos"

const INDICACAO_MAX = 500

function SeletorLigado({
  controle,
  valor,
  aoMudar,
}: {
  controle: CampoControle
  valor: string
  aoMudar: (valor: "sim" | "nao") => void
}) {
  return (
    <Select value={valor} items={LIGADO} onValueChange={(v) => aoMudar(v === "sim" ? "sim" : "nao")}>
      <SelectTrigger
        id={controle.id}
        aria-labelledby={controle["aria-labelledby"]}
        aria-describedby={controle["aria-describedby"]}
        className="w-full"
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {LIGADO.map((i) => (
          <SelectItem key={i.value} value={i.value}>
            {i.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

export function FollowupConfig({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const toast = useToast()
  const [form, setForm] = useState<FormFollowup | null>(null)
  const [erros, setErros] = useState<ErrosFollowup>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    const erroCarga = "Não foi possível carregar a configuração de follow-up."
    cliente
      .GET("/lojas/{loja_id}/config/followup", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) setFalha(erroCarga)
        else setForm(corpoParaForm(data))
      })
      .catch(() => ativo && setFalha(erroCarga))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  function limpar(campo: keyof ErrosFollowup) {
    setErros((atual) => {
      const resto = { ...atual }
      delete resto[campo]
      return resto
    })
  }

  function alterar(campo: CampoSimples, valor: string) {
    setForm((atual) => (atual ? { ...atual, [campo]: valor } : atual))
    limpar(campo)
  }

  function alterarHoras(chave: ChaveEtapa, valor: string) {
    setForm((atual) => (atual ? { ...atual, horas: { ...atual.horas, [chave]: valor } } : atual))
    limpar("horas_por_etapa")
  }

  function alterarTexto(chave: ChaveTexto, valor: string) {
    setForm((atual) => (atual ? { ...atual, textos: { ...atual.textos, [chave]: valor } } : atual))
    limpar(`textos_etapas.${chave}`)
  }

  async function salvar() {
    if (!form) return
    const locais = validarForm(form)
    setErros(locais)
    setGerais([])
    if (Object.keys(locais).length > 0) {
      toast.erro("Corrija os campos destacados e salve de novo.")
      return
    }
    setSalvando(true)
    try {
      const { response, error } = await cliente.PUT("/lojas/{loja_id}/config/followup", {
        params: { path: { loja_id: lojaId } },
        body: formParaCorpo(form),
      })
      if (response.ok) {
        toast.sucesso("Follow-up automático: salvo.")
      } else {
        const r = errosPorCampo(error)
        const textos = (errosDoCorpo(error) ?? []).filter((e) => /^textos_etapas\.\w+$/.test(e.caminho))
        setErros({
          ...(r.campos as ErrosFollowup),
          ...Object.fromEntries(textos.map((e) => [e.caminho, e.mensagem])),
        })
        setGerais(r.gerais.filter((g) => !textos.some((e) => e.mensagem === g)))
        toast.erro("Corrija os campos destacados e salve de novo.")
      }
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
    } finally {
      setSalvando(false)
    }
  }

  const numero = (
    campo: CampoSimples,
    rotulo: string,
    dica?: string,
    tipo: "number" | "time" = "number",
    minimo = 1,
  ) =>
    form ? (
      <Campo label={rotulo} dica={dica} erro={erros[campo]}>
        {(p) => (
          <Input
            {...p}
            type={tipo}
            inputMode={tipo === "number" ? "numeric" : undefined}
            min={tipo === "number" ? minimo : undefined}
            value={form[campo]}
            onChange={(e) => alterar(campo, e.target.value)}
          />
        )}
      </Campo>
    ) : null

  return (
    <>
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>Follow-up automático</h2>
        </CardTitle>
        <CardDescription>
          A IA retoma a conversa com o lead que parou de responder, uma mensagem por vez, só no
          horário comercial: uma reabordagem leve, depois a pergunta de preocupação e, por fim, o
          encerramento que deixa a porta aberta. Leads com o vendedor não recebem follow-up da IA.
          Nenhuma dessas mensagens fala de valores.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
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
            <Campo label="Follow-up automático" className="sm:max-w-xs">
              {(p) => (
                <SeletorLigado
                  controle={p}
                  valor={form.ligado}
                  aoMudar={(v) => setForm((atual) => (atual ? { ...atual, ligado: v } : atual))}
                />
              )}
            </Campo>
            <fieldset className="flex flex-col gap-2">
              <legend className="text-sm font-medium">Horas parado até o primeiro follow-up</legend>
              <p className="text-xs text-muted-foreground">
                Deixe vazio para não fazer follow-up naquela etapa.
              </p>
              <div className="grid gap-4 sm:grid-cols-3">
                {ETAPAS_FOLLOWUP.map(({ chave, rotulo }) => (
                  <Campo key={chave} label={`${rotulo} (horas)`}>
                    {(p) => (
                      <Input
                        {...p}
                        type="number"
                        inputMode="numeric"
                        min={1}
                        aria-invalid={erros.horas_por_etapa ? true : undefined}
                        value={form.horas[chave]}
                        onChange={(e) => alterarHoras(chave, e.target.value)}
                      />
                    )}
                  </Campo>
                ))}
              </div>
              {erros.horas_por_etapa ? (
                <p className="text-xs text-danger">{erros.horas_por_etapa}</p>
              ) : null}
            </fieldset>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {numero("max_tentativas", "Máximo de tentativas", "De 1 a 5 por lead.")}
              {numero("intervalo_horas", "Intervalo entre tentativas (horas)")}
              {numero("max_dias_parado", "Parar após (dias parado)", "Lead mais antigo que isso não recebe.")}
              {numero("hora_inicio", "Início do horário comercial", "Horário de Brasília.", "time")}
              {numero("hora_fim", "Fim do horário comercial", undefined, "time")}
            </div>
            <fieldset className="flex flex-col gap-3">
              <legend className="text-sm font-medium">Mensagens da sequência</legend>
              <p className="text-xs text-muted-foreground">
                Opcional. Preenchido, a IA envia exatamente este texto naquela etapa; vazio, ela
                redige sozinha, no tom da loja.
              </p>
              {ETAPAS_TEXTO.map(({ chave, rotulo }) => (
                <Campo key={chave} label={rotulo} erro={erros[`textos_etapas.${chave}`]}>
                  {(p) => (
                    <Textarea
                      {...p}
                      rows={2}
                      value={form.textos[chave]}
                      onChange={(e) => alterarTexto(chave, e.target.value)}
                    />
                  )}
                </Campo>
              ))}
            </fieldset>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {numero(
                "recontato_antecedencia_dias",
                "Avisar do recontato com antecedência (dias)",
                "Compra distante ou data combinada: a IA procura o cliente esse tanto de dias antes.",
                "number",
                0,
              )}
            </div>
            <div className="flex flex-col gap-3 sm:max-w-md">
              <Campo
                label="Se o vendedor não responder, a IA volta a atender depois de (minutos)"
                dica="De 2 a 60 minutos, contados da primeira mensagem do cliente que ficou sem resposta do vendedor."
                erro={erros.retorno_ia_minutos}
              >
                {(p) => (
                  <Input
                    {...p}
                    type="number"
                    inputMode="numeric"
                    min={2}
                    max={60}
                    disabled={form.ia_nunca_volta}
                    value={form.retorno_ia_minutos}
                    onChange={(e) => alterar("retorno_ia_minutos", e.target.value)}
                  />
                )}
              </Campo>
              <Checkbox
                rotulo="A IA nunca volta sozinha"
                descricao="O lead fica com o vendedor até alguém devolver a conversa à IA."
                checked={form.ia_nunca_volta}
                onCheckedChange={(marcada) => {
                  setForm((atual) => (atual ? { ...atual, ia_nunca_volta: marcada } : atual))
                  limpar("retorno_ia_minutos")
                }}
              />
            </div>
            {gerais.length > 0 ? (
              <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
                {gerais.map((g, i) => (
                  <p key={i}>{g}</p>
                ))}
              </div>
            ) : null}
            <div>
              <Button onClick={() => void salvar()} disabled={salvando}>
                {salvando ? "Salvando…" : "Salvar"}
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
    <ProgramaIndicacao cliente={cliente} lojaId={lojaId} />
    </>
  )
}

type Perfil = components["schemas"]["PerfilSchema"]

/**
 * Programa de indicação da loja (campo do perfil). Texto vazio = desligado. Salva o perfil
 * inteiro com só esse campo alterado: o resto volta como veio da API.
 */
function ProgramaIndicacao({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const toast = useToast()
  const [perfil, setPerfil] = useState<Perfil | null>(null)
  const [texto, setTexto] = useState("")
  const [erro, setErro] = useState<string | undefined>()
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    const erroCarga = "Não foi possível carregar o programa de indicação."
    cliente
      .GET("/lojas/{loja_id}/config/perfil", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) {
          setFalha(erroCarga)
          return
        }
        setPerfil(data)
        setTexto(data.programa_indicacao ?? "")
      })
      .catch(() => ativo && setFalha(erroCarga))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  async function salvar() {
    if (!perfil) return
    if (texto.trim().length > INDICACAO_MAX) {
      setErro(`No máximo ${INDICACAO_MAX} caracteres.`)
      return
    }
    setErro(undefined)
    setSalvando(true)
    try {
      const { response, error } = await cliente.PUT("/lojas/{loja_id}/config/perfil", {
        params: { path: { loja_id: lojaId } },
        body: { ...perfil, programa_indicacao: texto.trim() === "" ? null : texto.trim() },
      })
      if (response.ok) {
        setPerfil({ ...perfil, programa_indicacao: texto.trim() === "" ? null : texto.trim() })
        toast.sucesso("Programa de indicação: salvo.")
      } else {
        const campo = (errosDoCorpo(error) ?? []).find((e) => e.caminho === "programa_indicacao")
        setErro(campo?.mensagem ?? "Não foi possível salvar. Tente de novo.")
        toast.erro("Corrija o campo destacado e salve de novo.")
      }
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
    } finally {
      setSalvando(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>Programa de indicação</h2>
        </CardTitle>
        <CardDescription>
          Quando o cliente não decide a compra e não é um cliente em potencial, a IA apresenta este
          texto e pergunta se ele quer indicar alguém. As indicações ficam no lead para o vendedor
          contatar; nada é enviado automaticamente ao indicado. Vazio = programa desligado.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {falha ? (
          <p role="alert" className="text-sm text-danger">
            {falha}
          </p>
        ) : perfil === null ? (
          <div aria-busy="true" className="flex flex-col gap-2">
            <Skeleton className="h-16 w-full" />
          </div>
        ) : (
          <>
            <Campo
              label="Programa de indicação"
              dica="Ex.: Indique um amigo e ganhe uma capinha quando ele comprar."
              erro={erro}
            >
              {(p) => (
                <Textarea
                  {...p}
                  rows={3}
                  value={texto}
                  onChange={(e) => {
                    setTexto(e.target.value)
                    setErro(undefined)
                  }}
                />
              )}
            </Campo>
            <div>
              <Button onClick={() => void salvar()} disabled={salvando}>
                {salvando ? "Salvando…" : "Salvar indicação"}
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
