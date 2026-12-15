"use client"

import { Check } from "lucide-react"
import { useEffect, useState, type ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Interruptor } from "@/components/ui/interruptor"
import { Progresso } from "@/components/ui/progresso"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { SequenciaPassos } from "@/components/ui/sequencia-passos"
import { useToast } from "@/components/ui/toast"
import { executar } from "@/features/lojas/operacao"
import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"
import { errosPorCampo } from "@/features/onboarding/formulario"

import {
  corpoParaForm,
  formParaCorpo,
  INTERVALO_MAXIMO,
  INTERVALO_MINIMO,
  itensDeUnidades,
  mensagemDoTeste,
  PASSOS_ERP,
  passoInicial,
  precisaDePassos,
  unidadeAposTeste,
  validarForm,
  type ConexaoErp,
  type ErrosErp,
  type FormErp,
  type TesteConexaoErp,
  type UnidadeErp,
} from "./erp"

export type PassoErp = 1 | 2 | 3 | 4

type CampoTexto = "system_unit_id" | "filtro_loja" | "intervalo_min"

function mensagemDaApi(error: unknown, padrao: string): string {
  const mensagens = errosDoCorpo(error)?.map((e) => e.mensagem)
  return mensagens && mensagens.length > 0 ? mensagens.join(" ") : padrao
}

/**
 * Estado e ações da conexão com o ERP (chave, teste, conexão, sincronização), com os mesmos endpoints e
 * mensagens de sempre. `emPassos` diz se o painel mostra o passo a passo; `passo` é o passo aberto.
 * `onSalvo` avisa quem mostra o resumo (a grade de Ajustes) que algo mudou.
 */
export function useConexaoErp(cliente: Cliente, lojaId: string, onSalvo?: () => void) {
  const toast = useToast()
  const [conexao, setConexao] = useState<ConexaoErp | null>(null)
  const [form, setForm] = useState<FormErp | null>(null)
  const [erros, setErros] = useState<ErrosErp>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [testando, setTestando] = useState(false)
  const [sincronizando, setSincronizando] = useState(false)
  const [teste, setTeste] = useState<TesteConexaoErp | null>(null)
  const [erroAcao, setErroAcao] = useState<string | null>(null)
  const [unidades, setUnidades] = useState<UnidadeErp[]>([])
  const [emPassos, setEmPassos] = useState(false)
  const [passo, setPasso] = useState<PassoErp>(1)
  const [chaveTexto, setChaveTexto] = useState("")
  const [erroChave, setErroChave] = useState<string | undefined>(undefined)
  const [avisoChave, setAvisoChave] = useState<string | null>(null)
  const [salvandoChave, setSalvandoChave] = useState(false)
  const [confirmandoRemocao, setConfirmandoRemocao] = useState(false)
  const [removendo, setRemovendo] = useState(false)
  const [erroRemocao, setErroRemocao] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    const erroCarga = "Não foi possível carregar a conexão com o ERP."
    cliente
      .GET("/lojas/{loja_id}/config/erp", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) {
          setFalha(erroCarga)
        } else {
          setConexao(data)
          setForm(corpoParaForm(data))
          setEmPassos(precisaDePassos(data))
          setPasso(passoInicial(data))
        }
      })
      .catch(() => ativo && setFalha(erroCarga))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  function alterar(campo: CampoTexto, valor: string) {
    setForm((atual) => (atual ? { ...atual, [campo]: valor } : atual))
    setErros((atual) => {
      const resto = { ...atual }
      delete resto[campo]
      return resto
    })
  }

  function ajustar(parte: Partial<FormErp>) {
    setForm((atual) => (atual ? { ...atual, ...parte } : atual))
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
      const { data, response, error } = await cliente.PUT("/lojas/{loja_id}/config/erp", {
        params: { path: { loja_id: lojaId } },
        body: formParaCorpo(form),
      })
      if (response.ok && data) {
        setConexao(data)
        toast.sucesso("Conexão com o ERP: salva.")
        if (emPassos) setPasso(4)
        onSalvo?.()
      } else {
        const r = errosPorCampo(error)
        setErros(r.campos as ErrosErp)
        setGerais(r.gerais)
        toast.erro("Corrija os campos destacados e salve de novo.")
      }
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
    } finally {
      setSalvando(false)
    }
  }

  async function testar() {
    setTestando(true)
    setTeste(null)
    setErroAcao(null)
    try {
      const { data, response, error } = await cliente.POST("/lojas/{loja_id}/config/erp/testar", {
        params: { path: { loja_id: lojaId } },
      })
      if (response.ok && data) {
        setTeste(data)
        setUnidades(data.unidades)
        if (data.unidades.length > 0) {
          setForm((atual) =>
            atual ? { ...atual, system_unit_id: unidadeAposTeste(atual.system_unit_id, data.unidades) } : atual,
          )
        }
        if (data.ok && emPassos) setPasso(3)
      } else setErroAcao(mensagemDaApi(error, "Não foi possível testar a conexão."))
    } catch {
      setErroAcao("Não foi possível testar a conexão. Verifique a rede e tente de novo.")
    } finally {
      setTestando(false)
    }
  }

  async function sincronizar() {
    setSincronizando(true)
    setTeste(null)
    setErroAcao(null)
    try {
      const { data, response, error } = await cliente.POST("/lojas/{loja_id}/config/erp/sincronizar", {
        params: { path: { loja_id: lojaId } },
      })
      if (response.ok && data) {
        setConexao(data)
        if (data.ultimo_status === "ok") toast.sucesso("Estoque sincronizado com o ERP.")
        else toast.erro("A sincronização falhou. O estoque anterior foi mantido.")
        setEmPassos(false)
        onSalvo?.()
      } else {
        setErroAcao(mensagemDaApi(error, "Não foi possível sincronizar agora."))
      }
    } catch {
      setErroAcao("Não foi possível sincronizar. Verifique a rede e tente de novo.")
    } finally {
      setSincronizando(false)
    }
  }

  async function salvarChave() {
    setSalvandoChave(true)
    setErroChave(undefined)
    setAvisoChave(null)
    const r = await executar(() =>
      cliente.PUT("/lojas/{loja_id}/config/erp/chave", {
        params: { path: { loja_id: lojaId } },
        body: { chave: chaveTexto },
      }),
    )
    setSalvandoChave(false)
    if (r.ok) {
      setChaveTexto("")
      setTeste(null)
      setUnidades([])
      setConexao((atual) =>
        atual
          ? {
              ...atual,
              chave_configurada: r.dados.configurada,
              chave_atualizada_em: r.dados.atualizada_em,
              ultimo_status: atual.ultimo_status === "chave_recusada" ? null : atual.ultimo_status,
            }
          : atual,
      )
      toast.sucesso("Chave do Mercado Phone: salva.")
      setPasso(2)
      onSalvo?.()
    } else if (r.erro.codigo === "credencial_invalida") {
      setErroChave(r.erro.mensagem)
    } else {
      setAvisoChave(r.erro.mensagem)
    }
  }

  async function removerChave() {
    setRemovendo(true)
    setErroRemocao(null)
    try {
      const { response } = await cliente.DELETE("/lojas/{loja_id}/config/erp/chave", {
        params: { path: { loja_id: lojaId } },
      })
      if (!response.ok) {
        setErroRemocao("Não foi possível remover a chave. Tente de novo.")
        return
      }
      setConfirmandoRemocao(false)
      setChaveTexto("")
      setTeste(null)
      setUnidades([])
      setConexao((atual) => (atual ? { ...atual, chave_configurada: false, chave_atualizada_em: null } : atual))
      setEmPassos(true)
      setPasso(1)
      toast.sucesso("Chave do Mercado Phone: removida.")
      onSalvo?.()
    } catch {
      setErroRemocao("Não foi possível remover a chave. Verifique a rede e tente de novo.")
    } finally {
      setRemovendo(false)
    }
  }

  function limparChave() {
    setChaveTexto("")
    setErroChave(undefined)
    setAvisoChave(null)
  }

  /** "Trocar chave": refaz o passo a passo a partir do passo 1. */
  function trocarChave() {
    limparChave()
    setEmPassos(true)
    setPasso(1)
  }

  /** Sai do passo a passo para a visão da conexão pronta (só quando a conexão já está salva). */
  function sairDosPassos() {
    limparChave()
    setEmPassos(false)
  }

  function voltarAoPasso(n: PassoErp) {
    if (n < passo) {
      setErroAcao(null)
      limparChave()
      setPasso(n)
    }
  }

  return {
    conexao,
    form,
    erros,
    gerais,
    falha,
    salvando,
    testando,
    sincronizando,
    teste,
    erroAcao,
    unidades,
    emPassos,
    passo,
    chaveTexto,
    erroChave,
    avisoChave,
    salvandoChave,
    confirmandoRemocao,
    removendo,
    erroRemocao,
    setChaveTexto: (texto: string) => {
      setChaveTexto(texto)
      setErroChave(undefined)
    },
    setConfirmandoRemocao: (confirmando: boolean) => {
      setErroRemocao(null)
      setConfirmandoRemocao(confirmando)
    },
    alterar,
    ajustar,
    salvar,
    testar,
    sincronizar,
    salvarChave,
    removerChave,
    trocarChave,
    sairDosPassos,
    voltarAoPasso,
    manterChave: () => setPasso(2),
  }
}

export type ErpEstado = ReturnType<typeof useConexaoErp>

/** Campos da conexão: unidade (lista depois do teste, número antes), filtro, intervalo e opções. */
export function CamposConexao({
  erp,
  form,
  mostrarTaxas,
}: {
  erp: ErpEstado
  form: FormErp
  mostrarTaxas: boolean
}) {
  const { erros, unidades, alterar, ajustar } = erp
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {unidades.length > 0 ? (
          <Campo label="Unidade do ERP" dica="Escolha a loja pelo nome." erro={erros.system_unit_id}>
            {(p) => (
              <SeletorCampo
                controle={p}
                valor={form.system_unit_id}
                itens={itensDeUnidades(unidades)}
                aoMudar={(v) => alterar("system_unit_id", v)}
                placeholder="Escolha a unidade"
              />
            )}
          </Campo>
        ) : (
          <Campo label="Unidade do ERP" dica="Número da unidade no Mercado Phone." erro={erros.system_unit_id}>
            {(p) => (
              <Input
                {...p}
                type="number"
                inputMode="numeric"
                min={1}
                value={form.system_unit_id}
                onChange={(e) => alterar("system_unit_id", e.target.value)}
              />
            )}
          </Campo>
        )}
        <Campo label="Filtro da loja" dica="Só se outra loja dividir a mesma unidade." erro={erros.filtro_loja}>
          {(p) => <Input {...p} value={form.filtro_loja} onChange={(e) => alterar("filtro_loja", e.target.value)} />}
        </Campo>
        <Campo
          label="Intervalo de sincronização (minutos)"
          dica={`De ${INTERVALO_MINIMO} a ${INTERVALO_MAXIMO} minutos.`}
          erro={erros.intervalo_min}
        >
          {(p) => (
            <Input
              {...p}
              type="number"
              inputMode="numeric"
              min={INTERVALO_MINIMO}
              max={INTERVALO_MAXIMO}
              value={form.intervalo_min}
              onChange={(e) => alterar("intervalo_min", e.target.value)}
            />
          )}
        </Campo>
      </div>
      <div className="flex flex-col gap-3">
        <Checkbox
          rotulo="Sincronização ativa"
          descricao="Busca estoque e preços do ERP no intervalo."
          checked={form.ativo}
          onCheckedChange={(ativo) => ajustar({ ativo })}
        />
        <Checkbox
          rotulo="Exportar para o ERP"
          descricao="Ao passar para o vendedor, registra cliente e orçamento."
          checked={form.exportar_handoff}
          onCheckedChange={(exportar_handoff) => ajustar({ exportar_handoff })}
        />
      </div>
      {mostrarTaxas ? (
        <div className="flex flex-col gap-1">
          <p className="text-sm font-medium text-foreground">Usar as taxas do cartão do ERP</p>
          <p className="text-sm text-muted-foreground">Ligado, as taxas vêm do ERP e a grade fica só leitura.</p>
          <Interruptor
            rotulo="Usar as taxas do cartão do ERP"
            marcado={form.usar_taxas_erp}
            aoMudar={(usar_taxas_erp) => ajustar({ usar_taxas_erp })}
          />
        </div>
      ) : null}
      {erp.gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {erp.gerais.map((g, i) => (
            <p key={i}>{g}</p>
          ))}
        </div>
      ) : null}
    </div>
  )
}

/** Campo da chave do Mercado Phone com o botão de salvar (passo 1). */
export function CampoChave({ erp, extras }: { erp: ErpEstado; extras?: ReactNode }) {
  const { chaveTexto, salvandoChave, erroChave, avisoChave, conexao } = erp
  return (
    <div className="flex flex-col gap-2">
      <Campo
        label="Chave do Mercado Phone"
        erro={erroChave}
        ajuda={
          <>
            Em platform.mercadophone.tech/account, crie uma chave nova. Marque a loja e escolha Somente leitura.
            Depois copie o link MCP e cole aqui.
          </>
        }
      >
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="off"
            placeholder="Cole o link MCP do Mercado Phone"
            value={chaveTexto}
            onChange={(e) => erp.setChaveTexto(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && chaveTexto.trim() && !salvandoChave) void erp.salvarChave()
            }}
          />
        )}
      </Campo>
      {avisoChave ? (
        <p role="alert" className="text-sm text-danger">
          {avisoChave}
        </p>
      ) : null}
      {conexao?.ultimo_status === "chave_recusada" ? (
        <p role="alert" className="text-sm text-danger">
          Gere uma nova chave e cole aqui
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => void erp.salvarChave()} disabled={salvandoChave || !chaveTexto.trim()}>
          {salvandoChave ? "Salvando…" : "Salvar chave"}
        </Button>
        {extras}
      </div>
    </div>
  )
}

const ROTULOS_FEITOS: Record<1 | 2 | 3, string> = {
  1: "Chave salva",
  2: "Conexão testada",
  3: "Conexão salva",
}

/** O passo a passo de quem ainda não tem a conexão pronta: 4 passos, os feitos marcados e com volta. */
export function PassoAPasso({ erp }: { erp: ErpEstado }) {
  const { conexao, form, passo, teste, erroAcao } = erp
  if (!conexao || !form) return null
  const feitos = ([1, 2, 3] as const).filter((n) => n < passo)
  const ocupado = erp.testando || erp.sincronizando
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3">
        <SequenciaPassos passos={[...PASSOS_ERP]} rotulo="Passos da conexão com o ERP" />
        <Progresso atual={passo} total={PASSOS_ERP.length} rotulo="Progresso da conexão com o ERP" />
      </div>
      {feitos.length > 0 ? (
        <ul className="flex flex-col gap-1">
          {feitos.map((n) => (
            <li key={n} className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <Check aria-hidden="true" className="size-4 text-success" />
              <span>{ROTULOS_FEITOS[n]}</span>
              <Button
                variant="ghost"
                size="xs"
                onClick={() => erp.voltarAoPasso(n)}
                disabled={ocupado}
                aria-label={`Voltar ao passo ${n}`}
              >
                Voltar
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {passo === 1 ? (
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-semibold text-foreground">Cole a chave do Mercado Phone</h3>
          <p className="text-sm text-muted-foreground">
            A chave fica guardada e nunca é mostrada de novo.
          </p>
          <CampoChave
            erp={erp}
            extras={
              conexao.chave_configurada ? (
                precisaDePassos(conexao) ? (
                  <Button variant="outline" onClick={erp.manterChave} disabled={erp.salvandoChave}>
                    Manter a chave atual
                  </Button>
                ) : (
                  <Button variant="outline" onClick={erp.sairDosPassos} disabled={erp.salvandoChave}>
                    Cancelar
                  </Button>
                )
              ) : null
            }
          />
        </section>
      ) : null}
      {passo === 2 ? (
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-semibold text-foreground">Teste a conexão</h3>
          <p className="text-sm text-muted-foreground">Vamos listar as lojas que essa chave libera.</p>
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => void erp.testar()} disabled={erp.testando}>
              {erp.testando ? "Testando…" : "Testar conexão"}
            </Button>
          </div>
          {teste && !teste.ok ? (
            <p role="alert" className="text-sm text-danger">
              {mensagemDoTeste(teste)}
            </p>
          ) : null}
          {erroAcao ? (
            <p role="alert" className="text-sm text-danger">
              {erroAcao}
            </p>
          ) : null}
        </section>
      ) : null}
      {passo === 3 ? (
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-semibold text-foreground">Escolha a loja do ERP</h3>
          {teste?.ok ? (
            <p role="status" className="text-sm text-success">
              {mensagemDoTeste(teste)}
            </p>
          ) : null}
          <CamposConexao erp={erp} form={form} mostrarTaxas={false} />
          <div>
            <Button onClick={() => void erp.salvar()} disabled={erp.salvando}>
              {erp.salvando ? "Salvando…" : "Salvar conexão"}
            </Button>
          </div>
        </section>
      ) : null}
      {passo === 4 ? (
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-semibold text-foreground">Sincronize pela primeira vez</h3>
          <p className="text-sm text-muted-foreground">
            Traz o estoque e os preços do Mercado Phone.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => void erp.sincronizar()} disabled={erp.sincronizando}>
              {erp.sincronizando ? "Sincronizando…" : "Sincronizar agora"}
            </Button>
            <Button variant="outline" onClick={erp.sairDosPassos} disabled={erp.sincronizando}>
              Sincronizar depois
            </Button>
          </div>
          {erroAcao ? (
            <p role="alert" className="text-sm text-danger">
              {erroAcao}
            </p>
          ) : null}
        </section>
      ) : null}
    </div>
  )
}
