"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import type { Cliente } from "@/features/onboarding/grades"
import type { components } from "@/lib/api/schema"

type Esquemas = components["schemas"]

export type ResumoCadastro = Esquemas["ResumoCadastroSaida"]
export type PendenteCadastro = Esquemas["PendenteSaida"]
export type ResultadoCadastro = Esquemas["ResultadoCadastroSaida"]
export type ResultadoLote = Esquemas["ResultadoLoteSaida"]
export type Importado = Esquemas["ImportadoSaida"]
export type CampoClassificacao = Esquemas["ClassificarEntrada"]["campo"]
export type DadosConfirmacao = Esquemas["ConfirmarEntrada"]
export type DadosCorrecao = Esquemas["CorrigirImportadoEntrada"]
export type AlertaErp = Esquemas["AlertaErp"]
export type MotivoPendencia = Esquemas["MotivoPendencia"]

/** O que uma ação devolve: o resultado, ou o erro tipado (`ja_resolvido`, `confirmacao_incompleta`, ...). */
export type ResultadoAcao<T> =
  | { ok: true; dados: T }
  | { ok: false; codigo: string | null; mensagem: string; motivos: MotivoPendencia[] }

type Leitura<T> = { tipo: "ok"; dados: T } | { tipo: "sem_conexao" } | { tipo: "falha" }

const SEM_CONEXAO = "sem_conexao_erp"
const ERRO_PADRAO = "Não foi possível salvar. Tente de novo."

type Corpo = { erros?: { mensagem?: unknown }[]; codigo?: unknown; motivos?: unknown }

function lerErro(error: unknown): Extract<ResultadoAcao<never>, { ok: false }> {
  const corpo = (typeof error === "object" && error !== null ? error : {}) as Corpo
  const mensagens = (Array.isArray(corpo.erros) ? corpo.erros : [])
    .map((e) => e?.mensagem)
    .filter((m): m is string => typeof m === "string")
  return {
    ok: false,
    codigo: typeof corpo.codigo === "string" ? corpo.codigo : null,
    mensagem: mensagens.length > 0 ? mensagens.join(" ") : ERRO_PADRAO,
    motivos: Array.isArray(corpo.motivos) ? (corpo.motivos as MotivoPendencia[]) : [],
  }
}

type Retorno<T> = { data?: T; error?: unknown; response: { ok: boolean } }

function resultado<T>(r: Retorno<T>, semCorpo?: T): ResultadoAcao<T> {
  if (!r.response.ok) return lerErro(r.error)
  return { ok: true, dados: (r.data ?? semCorpo) as T }
}

async function tentar<T>(chamada: Promise<Retorno<T>>, semCorpo?: T): Promise<ResultadoAcao<T>> {
  try {
    return resultado(await chamada, semCorpo)
  } catch {
    return { ok: false, codigo: null, mensagem: ERRO_PADRAO, motivos: [] }
  }
}

/**
 * Resumo do cadastro do ERP da loja (regras, o que o ERP trouxe, fila de pendentes, alertas) e as ações
 * da fila. Cada ação recarrega o resumo, dê certo ou não (a fila pode ter mudado por outro lado), e devolve
 * o resultado ou o erro tipado. `semConexao`: a loja ainda não conectou o ERP.
 */
export function useCadastroErp(cliente: Cliente, lojaId: string) {
  const [resumo, setResumo] = useState<ResumoCadastro | null>(null)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)
  const [semConexao, setSemConexao] = useState(false)
  const pedido = useRef(0)
  const montado = useRef(true)

  useEffect(() => {
    montado.current = true
    return () => {
      montado.current = false
    }
  }, [])

  const buscar = useCallback(async (): Promise<Leitura<ResumoCadastro>> => {
    try {
      const { data, error, response } = await cliente.GET("/lojas/{loja_id}/cadastro-erp", {
        params: { path: { loja_id: lojaId } },
      })
      if (response.ok && data) return { tipo: "ok", dados: data }
      if (lerErro(error).codigo === SEM_CONEXAO) return { tipo: "sem_conexao" }
    } catch {
      // cai na falha genérica
    }
    return { tipo: "falha" }
  }, [cliente, lojaId])

  const aplicarLeitura = useCallback((meu: number, leitura: Leitura<ResumoCadastro>) => {
    if (!montado.current || meu !== pedido.current) return
    setCarregando(false)
    if (leitura.tipo === "ok") {
      setResumo(leitura.dados)
      setSemConexao(false)
      setErro(null)
    } else if (leitura.tipo === "sem_conexao") {
      setResumo(null)
      setSemConexao(true)
      setErro(null)
    } else {
      setErro("Não foi possível carregar o cadastro do ERP.")
    }
  }, [])

  const recarregar = useCallback(async () => {
    const meu = ++pedido.current
    aplicarLeitura(meu, await buscar())
  }, [buscar, aplicarLeitura])

  useEffect(() => {
    const meu = ++pedido.current
    void buscar().then((leitura) => aplicarLeitura(meu, leitura))
  }, [buscar, aplicarLeitura])

  async function aplicar<T>(chamada: Promise<ResultadoAcao<T>>): Promise<ResultadoAcao<T>> {
    const r = await chamada
    await recarregar()
    return r
  }

  const caminho = (erpId: number) => ({ params: { path: { loja_id: lojaId, erp_id: erpId } } })

  return {
    resumo,
    carregando,
    erro,
    semConexao,
    recarregar,
    classificar: (campo: CampoClassificacao, texto: string, valor: boolean) =>
      aplicar(
        tentar(
          cliente.POST("/lojas/{loja_id}/cadastro-erp/classificar", {
            params: { path: { loja_id: lojaId } },
            body: { campo, texto, valor },
          }),
        ),
      ),
    confirmar: (erpId: number, dados: DadosConfirmacao) =>
      aplicar(
        tentar(
          cliente.POST("/lojas/{loja_id}/cadastro-erp/pendentes/{erp_id}/confirmar", {
            ...caminho(erpId),
            body: dados,
          }),
        ),
      ),
    naoCelular: (erpId: number) =>
      aplicar(
        tentar(cliente.POST("/lojas/{loja_id}/cadastro-erp/pendentes/{erp_id}/nao-celular", caminho(erpId))),
      ),
    confirmarSugestoes: (erpIds: number[]) =>
      aplicar(
        tentar(
          cliente.POST("/lojas/{loja_id}/cadastro-erp/pendentes/confirmar-sugestoes", {
            params: { path: { loja_id: lojaId } },
            body: { erp_ids: erpIds },
          }),
        ),
      ),
    voltar: (erpId: number) =>
      aplicar(
        tentar<undefined>(
          cliente.POST("/lojas/{loja_id}/cadastro-erp/ignorados/{erp_id}/voltar", caminho(erpId)),
        ),
      ),
  }
}

/** Aparelhos que a sincronização trouxe do ERP, com busca por modelo ou marca (o servidor filtra). */
export function useImportados(cliente: Cliente, lojaId: string, busca: string) {
  const [itens, setItens] = useState<Importado[]>([])
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)
  const pedido = useRef(0)
  const montado = useRef(true)

  useEffect(() => {
    montado.current = true
    return () => {
      montado.current = false
    }
  }, [])

  const buscar = useCallback(async (): Promise<Leitura<Importado[]>> => {
    const texto = busca.trim()
    try {
      const { data, response } = await cliente.GET("/lojas/{loja_id}/cadastro-erp/importados", {
        params: { path: { loja_id: lojaId }, query: texto ? { busca: texto } : {} },
      })
      if (response.ok && data) return { tipo: "ok", dados: data }
    } catch {
      // cai na falha genérica
    }
    return { tipo: "falha" }
  }, [cliente, lojaId, busca])

  const aplicarLeitura = useCallback((meu: number, leitura: Leitura<Importado[]>) => {
    if (!montado.current || meu !== pedido.current) return
    setCarregando(false)
    if (leitura.tipo === "ok") {
      setItens(leitura.dados)
      setErro(null)
    } else {
      setErro("Não foi possível carregar os aparelhos.")
    }
  }, [])

  const recarregar = useCallback(async () => {
    const meu = ++pedido.current
    aplicarLeitura(meu, await buscar())
  }, [buscar, aplicarLeitura])

  useEffect(() => {
    const meu = ++pedido.current
    void buscar().then((leitura) => aplicarLeitura(meu, leitura))
  }, [buscar, aplicarLeitura])

  async function corrigir(sku: string, dados: DadosCorrecao): Promise<ResultadoAcao<Importado>> {
    const r = await tentar(
      cliente.PUT("/lojas/{loja_id}/cadastro-erp/importados/{sku}", {
        params: { path: { loja_id: lojaId, sku } },
        body: dados,
      }),
    )
    await recarregar()
    return r
  }

  return { itens, carregando, erro, recarregar, corrigir }
}

/** Alertas e quantos pendentes esperam revisão (faixa do painel); sem alerta quando a API falha. */
export function useAlertasCadastro(cliente: Cliente, lojaId: string) {
  const [alertas, setAlertas] = useState<AlertaErp[]>([])
  const [pendentes, setPendentes] = useState(0)
  const pedido = useRef(0)
  const montado = useRef(true)

  useEffect(() => {
    montado.current = true
    return () => {
      montado.current = false
    }
  }, [])

  const recarregar = useCallback(() => {
    const meu = ++pedido.current
    const vigente = () => montado.current && meu === pedido.current
    cliente
      .GET("/lojas/{loja_id}/cadastro-erp/alertas", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!vigente()) return
        setAlertas(response.ok && data ? data.alertas : [])
        setPendentes(response.ok && data ? data.pendentes : 0)
      })
      .catch(() => {
        if (!vigente()) return
        setAlertas([])
        setPendentes(0)
      })
  }, [cliente, lojaId])

  useEffect(() => {
    recarregar()
  }, [recarregar])

  return { alertas, pendentes, recarregar }
}
