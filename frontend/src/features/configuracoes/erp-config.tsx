"use client"

import Link from "next/link"
import { useCallback, useEffect, useState } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Button, buttonVariants } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Expansivel } from "@/components/ui/expansivel"
import { Input } from "@/components/ui/input"
import { Interruptor } from "@/components/ui/interruptor"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { Selo } from "@/components/ui/selo"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { useAlertasCadastro } from "@/features/estoque-erp/use-cadastro-erp"
import { errosPorCampo } from "@/features/onboarding/formulario"
import { DialogoConfirmacao } from "@/features/lojas/dialogo-confirmacao"
import { executar } from "@/features/lojas/operacao"
import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"

import {
  avisosDasTaxas,
  corpoParaForm,
  estadoDaConexao,
  estadoDoErp,
  formatarData,
  formatarRelatorio,
  formParaCorpo,
  INTERVALO_MAXIMO,
  INTERVALO_MINIMO,
  itensDeUnidades,
  mensagemDoTeste,
  unidadeAposTeste,
  validarForm,
  type ConexaoErp,
  type ErrosErp,
  type EstadoErp,
  type FormErp,
  type TesteConexaoErp,
  type UnidadeErp,
} from "./erp"
import { CamposConexao, PassoAPasso, useConexaoErp, type ErpEstado } from "./erp-passos"

function mensagemDaApi(error: unknown, padrao: string): string {
  const mensagens = errosDoCorpo(error)?.map((e) => e.mensagem)
  return mensagens && mensagens.length > 0 ? mensagens.join(" ") : padrao
}

type CampoTexto = "system_unit_id" | "filtro_loja" | "intervalo_min"

function DetalhesSincronizacao({ conexao }: { conexao: ConexaoErp }) {
  const { linhas, erro } = formatarRelatorio(conexao.ultimo_relatorio)
  const avisos = avisosDasTaxas(conexao.ultimo_relatorio)
  const falhou = conexao.ultimo_status === "erro"
  if (linhas.length === 0 && !erro && !falhou) return null
  return (
    <Expansivel titulo="Ver detalhes">
      {erro || falhou ? (
        <p className="text-sm text-danger">
          {erro}
          {falhou ? " O estoque anterior foi mantido." : null}
        </p>
      ) : null}
      {linhas.length > 0 ? (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
          {linhas.map((l) => (
            <div key={`${l.nivel}-${l.rotulo}`} className="contents">
              <dt className={l.nivel === 1 ? "pl-4 text-muted-foreground" : "text-muted-foreground"}>{l.rotulo}</dt>
              <dd className="font-mono">{l.valor}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {avisos.length > 0 ? (
        <ul className="list-disc pl-5 text-xs text-muted-foreground">
          {avisos.map((aviso) => (
            <li key={aviso}>{aviso}</li>
          ))}
        </ul>
      ) : null}
    </Expansivel>
  )
}

export function ErpConfig({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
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
  const [ajusteAberto, setAjusteAberto] = useState(false)
  const [unidades, setUnidades] = useState<UnidadeErp[]>([])
  const [trocando, setTrocando] = useState(false)
  const [chaveTexto, setChaveTexto] = useState("")
  const [erroChave, setErroChave] = useState<string | undefined>(undefined)
  const [avisoChave, setAvisoChave] = useState<string | null>(null)
  const [salvandoChave, setSalvandoChave] = useState(false)
  const [confirmandoRemocao, setConfirmandoRemocao] = useState(false)
  const [removendo, setRemovendo] = useState(false)
  const [erroRemocao, setErroRemocao] = useState<string | null>(null)
  const ajuda = useAjuda()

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
          setAjusteAberto(!data.configurada)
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

  async function salvar() {
    if (!form) return
    const locais = validarForm(form)
    setErros(locais)
    setGerais([])
    if (Object.keys(locais).length > 0) {
      setAjusteAberto(true)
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
        setAjusteAberto(false)
        toast.sucesso("Conexão com o ERP: salva.")
      } else {
        setAjusteAberto(true)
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
          setAjusteAberto(true)
          setForm((atual) =>
            atual ? { ...atual, system_unit_id: unidadeAposTeste(atual.system_unit_id, data.unidades) } : atual,
          )
        }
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
      setTrocando(false)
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
      setTrocando(false)
      setChaveTexto("")
      setTeste(null)
      setUnidades([])
      setConexao((atual) => (atual ? { ...atual, chave_configurada: false, chave_atualizada_em: null } : atual))
      toast.sucesso("Chave do Mercado Phone: removida.")
    } catch {
      setErroRemocao("Não foi possível remover a chave. Verifique a rede e tente de novo.")
    } finally {
      setRemovendo(false)
    }
  }

  function cancelarTroca() {
    setTrocando(false)
    setChaveTexto("")
    setErroChave(undefined)
    setAvisoChave(null)
  }

  const acaoEmCurso = testando || sincronizando
  const semChave = conexao !== null && !conexao.chave_configurada
  const semConexaoSalva = conexao !== null && !conexao.configurada
  const mostrarCampoChave = semChave || trocando
  const estado = conexao
    ? estadoDoErp(conexao, conexao.ultimo_status ? { status: conexao.ultimo_status } : null)
    : null

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <h2>Conexão com o ERP</h2>
          {estado ? <Selo tom={estado.tom}>{estado.rotulo}</Selo> : null}
          <AjudaBotao
            rotulo="Conexão com o ERP"
            aberta={ajuda.aberta}
            textoId={ajuda.textoId}
            aoAlternar={ajuda.alternar}
          />
        </CardTitle>
        <AjudaTexto id={ajuda.textoId} aberta={ajuda.aberta}>
          A chave fica guardada com segurança e nunca é mostrada de novo.
        </AjudaTexto>
        <CardDescription>Estoque e preços vêm do Mercado Phone.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {falha ? (
          <p role="alert" className="text-sm text-danger">
            {falha}
          </p>
        ) : form === null || conexao === null ? (
          <div aria-busy="true" className="flex flex-col gap-2">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : (
          <>
            <div className="flex flex-col gap-2">
              {mostrarCampoChave ? (
                <>
                  <Campo
                    label="Chave do Mercado Phone"
                    erro={erroChave}
                    ajuda={
                      <>
                        Em platform.mercadophone.tech/account, crie uma chave nova. Marque a loja e escolha
                        Somente leitura. Depois copie o link MCP e cole aqui.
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
                        onChange={(e) => {
                          setChaveTexto(e.target.value)
                          setErroChave(undefined)
                        }}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && chaveTexto.trim() && !salvandoChave) void salvarChave()
                        }}
                      />
                    )}
                  </Campo>
                  {avisoChave ? (
                    <p role="alert" className="text-sm text-danger">
                      {avisoChave}
                    </p>
                  ) : null}
                  <div className="flex flex-wrap items-center gap-2">
                    <Button onClick={() => void salvarChave()} disabled={salvandoChave || !chaveTexto.trim()}>
                      {salvandoChave ? "Salvando…" : "Salvar chave"}
                    </Button>
                    {trocando ? (
                      <Button variant="outline" onClick={cancelarTroca} disabled={salvandoChave}>
                        Cancelar
                      </Button>
                    ) : null}
                  </div>
                </>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <Selo tom="sucesso">Chave configurada</Selo>
                  <Button variant="outline" onClick={() => setTrocando(true)}>
                    Trocar chave
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setErroRemocao(null)
                      setConfirmandoRemocao(true)
                    }}
                  >
                    Remover chave
                  </Button>
                </div>
              )}
              {conexao.ultimo_status === "chave_recusada" ? (
                <p role="alert" className="text-sm text-danger">
                  Gere uma nova chave e cole aqui
                </p>
              ) : null}
            </div>
            <p className="text-sm text-muted-foreground">
              {conexao.ultima_sincronizacao_em
                ? `Última sincronização: ${formatarData(conexao.ultima_sincronizacao_em)}`
                : "Ainda não sincronizou."}
            </p>
            <div className="flex flex-col gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  onClick={() => void sincronizar()}
                  disabled={semChave || semConexaoSalva || acaoEmCurso}
                >
                  {sincronizando ? "Sincronizando…" : "Sincronizar agora"}
                </Button>
                <Button
                  variant="outline"
                  onClick={() => void testar()}
                  disabled={semChave || acaoEmCurso}
                >
                  {testando ? "Testando…" : "Testar conexão"}
                </Button>
              </div>
              {semChave ? (
                <p className="text-xs text-muted-foreground">Cole a chave primeiro</p>
              ) : semConexaoSalva ? (
                <p className="text-xs text-muted-foreground">Escolha a unidade e salve para sincronizar.</p>
              ) : null}
              {teste ? (
                <p
                  role={teste.ok ? "status" : "alert"}
                  className={teste.ok ? "text-sm text-success" : "text-sm text-danger"}
                >
                  {mensagemDoTeste(teste)}
                </p>
              ) : null}
              {erroAcao ? (
                <p role="alert" className="text-sm text-danger">
                  {erroAcao}
                </p>
              ) : null}
            </div>
            <DetalhesSincronizacao conexao={conexao} />
            <Expansivel titulo="Ajustar conexão" aberto={ajusteAberto} aoMudar={setAjusteAberto}>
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
                  <Campo
                    label="Unidade do ERP"
                    dica="Número da unidade no Mercado Phone."
                    erro={erros.system_unit_id}
                  >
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
                <Campo
                  label="Filtro da loja"
                  dica="Só se outra loja dividir a mesma unidade."
                  erro={erros.filtro_loja}
                >
                  {(p) => (
                    <Input
                      {...p}
                      value={form.filtro_loja}
                      onChange={(e) => alterar("filtro_loja", e.target.value)}
                    />
                  )}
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
                  onCheckedChange={(ativo) => setForm((atual) => (atual ? { ...atual, ativo } : atual))}
                />
                <Checkbox
                  rotulo="Exportar para o ERP"
                  descricao="Ao passar para o vendedor, registra cliente e orçamento."
                  checked={form.exportar_handoff}
                  onCheckedChange={(exportar_handoff) =>
                    setForm((atual) => (atual ? { ...atual, exportar_handoff } : atual))
                  }
                />
              </div>
              <div className="flex flex-col gap-1">
                <p className="text-sm font-medium text-foreground">Usar as taxas do cartão do ERP</p>
                <p className="text-sm text-muted-foreground">
                  Ligado, as taxas vêm do ERP e a grade fica só leitura.
                </p>
                <Interruptor
                  rotulo="Usar as taxas do cartão do ERP"
                  marcado={form.usar_taxas_erp}
                  aoMudar={(usar_taxas_erp) => setForm((atual) => (atual ? { ...atual, usar_taxas_erp } : atual))}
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
            </Expansivel>
          </>
        )}
      </CardContent>
      {confirmandoRemocao ? (
        <DialogoConfirmacao
          titulo="Remover a chave do Mercado Phone?"
          descricao="O estoque salvo continua, mas a sincronização para."
          confirmar="Remover chave"
          destrutivo
          erro={erroRemocao}
          enviando={removendo}
          onConfirmar={() => void removerChave()}
          onFechar={() => setConfirmandoRemocao(false)}
        />
      ) : null}
    </Card>
  )
}

/** Estado do ERP para o bloco da grade de Ajustes (um GET leve; `recarregar` depois de salvar no painel). */
export function useResumoErp(
  cliente: Cliente,
  lojaId: string,
): { estado: EstadoErp | null; falhou: boolean; recarregar: () => void } {
  const [estado, setEstado] = useState<EstadoErp | null>(null)
  const [falhou, setFalhou] = useState(false)
  const [versao, setVersao] = useState(0)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/erp", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) {
          setFalhou(true)
        } else {
          setFalhou(false)
          setEstado(estadoDaConexao(data))
        }
      })
      .catch(() => ativo && setFalhou(true))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, versao])

  const recarregar = useCallback(() => setVersao((v) => v + 1), [])
  return { estado, falhou, recarregar }
}

/** Linha com quantos aparelhos esperam revisão e o atalho para a tela do estoque do ERP; some com 0. */
function LinhaPendentes({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const { pendentes } = useAlertasCadastro(cliente, lojaId)
  if (pendentes <= 0) return null
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <p className="text-sm text-foreground">
        {pendentes === 1 ? "1 aparelho esperando revisão" : `${pendentes} aparelhos esperando revisão`}
      </p>
      <Link href="/estoque-erp" className={buttonVariants({ variant: "outline", size: "sm" })}>
        Revisar
      </Link>
    </div>
  )
}

function ConexaoPronta({
  erp,
  conexao,
  form,
  cliente,
  lojaId,
}: {
  erp: ErpEstado
  conexao: ConexaoErp
  form: FormErp
  cliente: Cliente
  lojaId: string
}) {
  const estado = estadoDaConexao(conexao)
  const acaoEmCurso = erp.testando || erp.sincronizando
  const nuncaSincronizou = !conexao.ultima_sincronizacao_em
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Selo tom={estado.tom}>{estado.rotulo}</Selo>
          <Selo tom="sucesso">Chave configurada</Selo>
        </div>
        <p className="text-sm text-muted-foreground">
          {conexao.ultima_sincronizacao_em
            ? `Última sincronização: ${formatarData(conexao.ultima_sincronizacao_em)}`
            : "Ainda não sincronizou."}
        </p>
        {conexao.ultimo_status === "chave_recusada" ? (
          <p role="alert" className="text-sm text-danger">
            Gere uma nova chave e cole aqui
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={nuncaSincronizou ? "default" : "outline"}
            onClick={() => void erp.sincronizar()}
            disabled={acaoEmCurso}
          >
            {erp.sincronizando ? "Sincronizando…" : "Sincronizar agora"}
          </Button>
          <Button variant="outline" onClick={() => void erp.testar()} disabled={acaoEmCurso}>
            {erp.testando ? "Testando…" : "Testar conexão"}
          </Button>
        </div>
        {erp.teste ? (
          <p
            role={erp.teste.ok ? "status" : "alert"}
            className={erp.teste.ok ? "text-sm text-success" : "text-sm text-danger"}
          >
            {mensagemDoTeste(erp.teste)}
          </p>
        ) : null}
        {erp.erroAcao ? (
          <p role="alert" className="text-sm text-danger">
            {erp.erroAcao}
          </p>
        ) : null}
        <LinhaPendentes cliente={cliente} lojaId={lojaId} />
      </div>
      <DetalhesSincronizacao conexao={conexao} />
      <section className="flex flex-col gap-3">
        <h3 className="text-sm font-semibold text-foreground">Ajustes finos</h3>
        <CamposConexao erp={erp} form={form} mostrarTaxas />
        <div>
          <Button onClick={() => void erp.salvar()} disabled={erp.salvando}>
            {erp.salvando ? "Salvando…" : "Salvar"}
          </Button>
        </div>
      </section>
      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
        <Button variant="outline" onClick={erp.trocarChave}>
          Trocar chave
        </Button>
        <Button variant="outline" onClick={() => erp.setConfirmandoRemocao(true)}>
          Remover chave
        </Button>
      </div>
    </div>
  )
}

/**
 * Conteúdo do painel "Conexão com o ERP" (sem cartão nem título: o título é do painel). Sem a conexão pronta
 * mostra o passo a passo de 4 passos; com ela, a visão enxuta (sincronizar, detalhes e ajustes finos).
 */
export function ErpPainel({
  cliente,
  lojaId,
  onSalvo,
}: {
  cliente: Cliente
  lojaId: string
  onSalvo?: () => void
}) {
  const erp = useConexaoErp(cliente, lojaId, onSalvo)
  const { conexao, form } = erp

  if (erp.falha) {
    return (
      <p role="alert" className="text-sm text-danger">
        {erp.falha}
      </p>
    )
  }
  if (conexao === null || form === null) {
    return (
      <div aria-busy="true" className="flex flex-col gap-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
      </div>
    )
  }
  return (
    <>
      {erp.emPassos ? <PassoAPasso erp={erp} /> : <ConexaoPronta erp={erp} conexao={conexao} form={form} cliente={cliente} lojaId={lojaId} />}
      {erp.confirmandoRemocao ? (
        <DialogoConfirmacao
          titulo="Remover a chave do Mercado Phone?"
          descricao="O estoque salvo continua, mas a sincronização para."
          confirmar="Remover chave"
          destrutivo
          erro={erp.erroRemocao}
          enviando={erp.removendo}
          onConfirmar={() => void erp.removerChave()}
          onFechar={() => erp.setConfirmandoRemocao(false)}
        />
      ) : null}
    </>
  )
}
