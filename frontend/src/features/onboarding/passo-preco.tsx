"use client"

import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"

import { debitoParaCorpo, parseNumero } from "./conversores"
import { errosPorCampo } from "./formulario"
import { type Cliente } from "./grades"
import { ExemploPreco } from "./exemplo-preco"
import { ImportarPlanilha } from "./importar-planilha"
import { useRegistrarSalvar, type RegistrarSalvar } from "./salvar-aba"

type Form = {
  max_parcelas: string
  repassa_taxa: "sim" | "nao"
  desconto_pix_tipo: "nenhum" | "percentual" | "valor"
  desconto_pix_valor: string
  aceita_entrada_mais_cartao: "sim" | "nao"
  desconto_teto: string
  desconto_teto_pct: string
  desconto_degrau: string
  oportunidade_ativa: "sim" | "nao"
  oportunidade_dias_minimos: string
  oportunidade_valor: string
  regra_debito: "normal" | "com_taxa" | "desconto"
  desconto_debito_pct: string
  sem_juros_ate: string
}

const PADRAO: Form = {
  max_parcelas: "12",
  repassa_taxa: "sim",
  desconto_pix_tipo: "nenhum",
  desconto_pix_valor: "",
  aceita_entrada_mais_cartao: "sim",
  desconto_teto: "0",
  desconto_teto_pct: "",
  desconto_degrau: "50",
  oportunidade_ativa: "nao",
  oportunidade_dias_minimos: "0",
  oportunidade_valor: "0",
  regra_debito: "com_taxa",
  desconto_debito_pct: "0",
  sem_juros_ate: "1",
}

const OPCOES_DEBITO: OpcaoGrupo[] = [
  { valor: "normal", rotulo: "Preço normal" },
  { valor: "com_taxa", rotulo: "Com a taxa da maquininha" },
  {
    valor: "desconto",
    rotulo: "Desconto de X%",
    campoTexto: { rotulo: "Desconto no débito (%)", placeholder: "Ex.: 3" },
  },
]

const AJUDA_SEM_JUROS =
  "Até esse número de parcelas o cliente não paga a taxa. Use 1 se a loja não parcela sem juros."

const AJUDA_ESCADA =
  "A IA libera o degrau a cada pedido do cliente até o teto. Se ele pedir mais que o teto, ou brinde/benefício, o atendimento vai para o vendedor com um resumo."

const AJUDA_TETO_PCT =
  "Percentual do preço do aparelho, de 0 a 100. Ex.: 10 num celular de R$ 3.000 libera até R$ 300 de desconto. Vazio usa o teto em reais."

const SIM_NAO: OpcaoGrupo[] = [
  { valor: "sim", rotulo: "Sim" },
  { valor: "nao", rotulo: "Não" },
]

const OUTRO = "outro"
const PARCELAS_PRONTAS = ["10", "12", "18"]
const OPCOES_PARCELAS: OpcaoGrupo[] = [
  ...PARCELAS_PRONTAS.map((n) => ({ valor: n, rotulo: `${n}x` })),
  {
    valor: OUTRO,
    rotulo: "Outro",
    campoTexto: { rotulo: "Número de parcelas (1 a 21)", placeholder: "Ex.: 6" },
  },
]

const OPCOES_PIX: OpcaoGrupo[] = [
  { valor: "nenhum", rotulo: "Sem desconto" },
  { valor: "percentual", rotulo: "Percentual (%)", campoTexto: { rotulo: "Desconto Pix (%)", placeholder: "Ex.: 5" } },
  { valor: "valor", rotulo: "Valor (R$)", campoTexto: { rotulo: "Desconto Pix (R$)", placeholder: "Ex.: 50" } },
]

function numeroTexto(valor: string | number | null | undefined): string {
  return valor === null || valor === undefined ? "" : String(Number(valor)).replace(".", ",")
}

function paraForm(d: {
  max_parcelas: number
  repassa_taxa: boolean
  desconto_pix_tipo: string
  desconto_pix_valor?: string | null
  aceita_entrada_mais_cartao: boolean
  desconto_teto: string
  desconto_teto_pct?: string | number | null
  desconto_degrau: string
  oportunidade_ativa: boolean
  oportunidade_dias_minimos: number
  oportunidade_valor: string
  regra_debito?: string
  desconto_debito_pct?: string
  sem_juros_ate?: number
}): Form {
  return {
    max_parcelas: String(d.max_parcelas),
    repassa_taxa: d.repassa_taxa ? "sim" : "nao",
    desconto_pix_tipo: d.desconto_pix_tipo as Form["desconto_pix_tipo"],
    desconto_pix_valor: numeroTexto(d.desconto_pix_valor),
    aceita_entrada_mais_cartao: d.aceita_entrada_mais_cartao ? "sim" : "nao",
    desconto_teto: numeroTexto(d.desconto_teto),
    desconto_teto_pct: numeroTexto(d.desconto_teto_pct),
    desconto_degrau: numeroTexto(d.desconto_degrau),
    oportunidade_ativa: d.oportunidade_ativa ? "sim" : "nao",
    oportunidade_dias_minimos: String(d.oportunidade_dias_minimos),
    oportunidade_valor: numeroTexto(d.oportunidade_valor),
    regra_debito: (d.regra_debito ?? "com_taxa") as Form["regra_debito"],
    desconto_debito_pct: numeroTexto(d.desconto_debito_pct ?? "0"),
    sem_juros_ate: String(d.sem_juros_ate ?? 1),
  }
}

/** Número quando dá; texto cru caso contrário (a API aponta o erro no campo). */
function envio(texto: string): number | string {
  return parseNumero(texto) ?? texto.trim()
}

function paraCorpo(f: Form) {
  return {
    max_parcelas: envio(f.max_parcelas) as number,
    repassa_taxa: f.repassa_taxa === "sim",
    desconto_pix_tipo: f.desconto_pix_tipo,
    desconto_pix_valor: f.desconto_pix_tipo === "nenhum" ? null : envio(f.desconto_pix_valor),
    aceita_entrada_mais_cartao: f.aceita_entrada_mais_cartao === "sim",
    desconto_teto: envio(f.desconto_teto),
    // vazio = sem teto em %: vale o teto em reais
    desconto_teto_pct: f.desconto_teto_pct.trim() === "" ? null : envio(f.desconto_teto_pct),
    desconto_degrau: envio(f.desconto_degrau),
    oportunidade_ativa: f.oportunidade_ativa === "sim",
    oportunidade_dias_minimos: envio(f.oportunidade_dias_minimos) as number,
    oportunidade_valor: envio(f.oportunidade_valor),
    oportunidade_conta_no_teto: false,
    ...debitoParaCorpo(f.regra_debito, f.desconto_debito_pct),
    // sem repasse tudo já é sem juros: o campo fica desligado e não deve travar o salvar
    sem_juros_ate: f.repassa_taxa === "sim" ? (envio(f.sem_juros_ate) as number) : 1,
  }
}

export function PassoPreco({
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
  const [erros, setErros] = useState<Record<string, string>>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [versao, setVersao] = useState(0)
  // "Outro" escolhido nas parcelas: sem isso a opção desmarcaria ao apagar o número.
  const [parcelasOutro, setParcelasOutro] = useState(false)
  // null = ainda sem dado (ou erro ao ler): a regra do débito aparece, como se o débito estivesse ligado.
  const [aceitaDebito, setAceitaDebito] = useState<boolean | null>(null)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/pagamento", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (ativo && response.ok && data) setAceitaDebito(data.aceita_debito)
      })
      .catch(() => undefined)
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/preco", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok) {
          setFalha("Não foi possível carregar as regras de preço.")
          return
        }
        const carregado = data ? paraForm(data) : PADRAO
        setForm(carregado)
        setParcelasOutro(!PARCELAS_PRONTAS.includes(carregado.max_parcelas))
        setErros({})
      })
      .catch(() => ativo && setFalha("Não foi possível carregar as regras de preço."))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, versao])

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
      const { response, error } = await cliente.PUT("/lojas/{loja_id}/config/preco", {
        params: { path: { loja_id: lojaId } },
        body: paraCorpo(form),
      })
      if (response.ok) {
        setErros({})
        setGerais([])
        toast.sucesso("Regras de preço: salvo.")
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

  const cartaoTexto = (
    campo: keyof Form,
    titulo: string,
    extra?: { dica?: string; ajuda?: string; inteiro?: boolean; desabilitado?: boolean },
  ) =>
    form ? (
      <CartaoPergunta titulo={titulo} dica={extra?.dica} ajuda={extra?.ajuda} erro={erros[campo]}>
        {(p) => (
          <Input
            {...p}
            inputMode={extra?.inteiro ? "numeric" : "decimal"}
            disabled={extra?.desabilitado}
            className="font-mono sm:max-w-48"
            value={form[campo]}
            onChange={(e) => alterar(campo, e.target.value as never)}
          />
        )}
      </CartaoPergunta>
    ) : null

  const cartaoSimNao = (
    campo: "repassa_taxa" | "aceita_entrada_mais_cartao" | "oportunidade_ativa",
    titulo: string,
    dica?: string,
  ) =>
    form ? (
      <CartaoPergunta titulo={titulo} dica={dica} erro={erros[campo]}>
        {(p) => (
          <GrupoOpcoes
            {...p}
            modo="unica"
            opcoes={SIM_NAO}
            valor={form[campo]}
            onChange={(v) => alterar(campo, v as "sim" | "nao")}
          />
        )}
      </CartaoPergunta>
    ) : null

  const valorPix = form?.desconto_pix_tipo === "nenhum" ? "" : (form?.desconto_pix_valor ?? "")

  useRegistrarSalvar(registrarSalvar, "preco", salvar)

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Quem calcula o preço é o sistema, não a IA.
      </p>
      <ImportarPlanilha
        tipo="taxas"
        lojaId={lojaId}
        cliente={cliente}
        aoAplicar={() => {
          setVersao((v) => v + 1)
          aoSalvar()
        }}
      />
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
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start">
          <div className="flex flex-col gap-4">
          <CartaoPergunta
            titulo="Máximo de parcelas no cartão"
            erro={erros.max_parcelas}
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="unica"
                opcoes={OPCOES_PARCELAS}
                valor={parcelasOutro ? OUTRO : form.max_parcelas}
                onChange={(v) => {
                  setParcelasOutro(v === OUTRO)
                  if (v === OUTRO) {
                    if (PARCELAS_PRONTAS.includes(form.max_parcelas)) alterar("max_parcelas", "")
                  } else {
                    alterar("max_parcelas", v)
                  }
                }}
                textos={{ [OUTRO]: form.max_parcelas }}
                onTextoChange={(_, texto) => alterar("max_parcelas", texto)}
              />
            )}
          </CartaoPergunta>
          {cartaoSimNao("repassa_taxa", "Repassa a taxa da maquininha ao cliente?")}
          {cartaoTexto("sem_juros_ate", "Parcelas sem juros até", {
            ajuda: form.repassa_taxa === "sim" ? AJUDA_SEM_JUROS : undefined,
            dica: form.repassa_taxa === "sim" ? undefined : "Sem repasse da taxa, o parcelamento já é sem juros.",
            inteiro: true,
            desabilitado: form.repassa_taxa !== "sim",
          })}
          {cartaoSimNao("aceita_entrada_mais_cartao", "Aceita entrada + cartão?")}
          <CartaoPergunta
            titulo="Desconto no Pix/dinheiro"
            erro={erros.desconto_pix_tipo ?? erros.desconto_pix_valor}
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="unica"
                opcoes={OPCOES_PIX}
                valor={form.desconto_pix_tipo}
                onChange={(v) => alterar("desconto_pix_tipo", v as Form["desconto_pix_tipo"])}
                textos={{ percentual: valorPix, valor: valorPix }}
                onTextoChange={(_, texto) => alterar("desconto_pix_valor", texto)}
              />
            )}
          </CartaoPergunta>
          {aceitaDebito === false ? null : (
            <CartaoPergunta
              titulo="Débito"
              dica="Como o débito entra no preço."
              erro={erros.regra_debito ?? erros.desconto_debito_pct}
            >
              {(p) => (
                <GrupoOpcoes
                  {...p}
                  modo="unica"
                  opcoes={OPCOES_DEBITO}
                  valor={form.regra_debito}
                  onChange={(v) => alterar("regra_debito", v as Form["regra_debito"])}
                  textos={{ desconto: form.desconto_debito_pct }}
                  onTextoChange={(_, texto) => alterar("desconto_debito_pct", texto)}
                />
              )}
            </CartaoPergunta>
          )}
          {cartaoTexto("desconto_degrau", "Desconto por pedido (degrau)")}
          {cartaoTexto("desconto_teto_pct", "Desconto máximo (% do preço)", {
            dica: "Opcional: se preenchido, vale no lugar do teto em reais.",
            ajuda: AJUDA_TETO_PCT,
          })}
          {form.desconto_teto_pct.trim() === ""
            ? cartaoTexto("desconto_teto", "Desconto máximo (teto)", { ajuda: AJUDA_ESCADA })
            : null}
          {cartaoSimNao("oportunidade_ativa", "Oportunidade única ativa?")}
          {form.oportunidade_ativa === "sim"
            ? cartaoTexto("oportunidade_dias_minimos", "Oportunidade: dias mínimos até a compra", {
                inteiro: true,
              })
            : null}
          {form.oportunidade_ativa === "sim"
            ? cartaoTexto("oportunidade_valor", "Oportunidade: valor (R$)")
            : null}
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
          </div>
          <aside className="lg:sticky lg:top-4">
            <ExemploPreco cliente={cliente} lojaId={lojaId} corpo={paraCorpo(form)} />
          </aside>
        </div>
      )}
    </div>
  )
}
