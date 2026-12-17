"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { useToast } from "@/components/ui/toast"
import {
  api,
  assinarEventosLoja,
  mensagemDeErro,
  type CardLead,
  type DetalheLead,
  type EventoPainel,
} from "@/lib/api"
import { avisarVistoGravado } from "@/lib/avisos"
import { useEhVendedor, useSessaoOpcional } from "@/lib/sessao"

import {
  achatarConversas,
  aplicarDono,
  incorporarMensagem,
  marcarComoVista,
  mensagemDeEvento,
  mesclarCard,
  type VendedorResumo,
} from "./regras"

/** Marca a conversa como vista no card dela, em todas as colunas. */
function comVisto<T extends { leads: CardLead[] }>(colunas: T[], id: string): T[] {
  return colunas.map((col) => ({ ...col, leads: col.leads.map((l) => (l.id === id ? marcarComoVista(l) : l)) }))
}

export type Cliente = typeof api
export type Assinar = (
  lojaId: string,
  onEvento: (evento: EventoPainel) => void,
  opcoes?: { onErro?: () => void },
) => () => void

export type StatusCarga = "carregando" | "pronto" | "erro"

type Vendedor = VendedorResumo & { telefone: string | null }

/**
 * Estado da inbox: lista de conversas, conversa aberta (detalhe) e ações assumir, devolver,
 * responder e resetar. O cliente da API e a assinatura SSE entram por parâmetro para os testes.
 * `onLeadRemovido` avisa quando um lead deixou de existir (reset aqui ou em outra aba).
 */
export function useInbox(
  lojaId: string,
  leadId: string | null,
  cliente: Cliente = api,
  assinar: Assinar = assinarEventosLoja,
  onLeadRemovido?: (leadId: string) => void,
) {
  const toast = useToast()
  // a lista de vendedores é da configuração da loja (gerente): a API recusa o vendedor e o painel sairia da sessão
  const ehVendedor = useEhVendedor()
  // a pendência (Nova, contador) é de quem está logado: o vendedor ligado ao login diz quais conversas são "minhas"
  const meuVendedorId = useSessaoOpcional()?.vendedorId ?? null
  const [colunas, setColunas] = useState<{ leads: CardLead[] }[]>([])
  const [atividade, setAtividade] = useState<Record<string, string>>({})
  const [statusLista, setStatusLista] = useState<StatusCarga>("carregando")
  const [vendedores, setVendedores] = useState<Vendedor[]>([])
  const [detalhe, setDetalhe] = useState<DetalheLead | null>(null)
  const [statusDetalhe, setStatusDetalhe] = useState<StatusCarga>("carregando")
  const [tempoRealOk, setTempoRealOk] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [semCanal, setSemCanal] = useState<ReadonlySet<string>>(new Set())

  const conversasRef = useRef<CardLead[]>([])
  const vendedoresRef = useRef<Vendedor[]>([])
  const leadIdRef = useRef(leadId)
  const meuVendedorIdRef = useRef(meuVendedorId)
  const sequenciaLista = useRef(0)
  const sequenciaDetalhe = useRef(0)
  const sequenciaMensagem = useRef(0)
  const offline = useRef(false)
  const onLeadRemovidoRef = useRef(onLeadRemovido)

  const conversas = useMemo(() => achatarConversas(colunas, atividade), [colunas, atividade])

  useEffect(() => {
    conversasRef.current = conversas
    vendedoresRef.current = vendedores
    leadIdRef.current = leadId
    meuVendedorIdRef.current = meuVendedorId
    onLeadRemovidoRef.current = onLeadRemovido
  })

  const carregarLista = useCallback(
    (exibirErro: boolean) => {
      const minha = ++sequenciaLista.current
      cliente
        .GET("/lojas/{loja_id}/leads", { params: { path: { loja_id: lojaId } } })
        .then(({ data }) => {
          if (minha !== sequenciaLista.current) return
          if (data) {
            // a conversa aberta já está vista, mesmo que o servidor ainda não tenha gravado o visto
            const aberta = leadIdRef.current
            setColunas(aberta ? comVisto(data.etapas, aberta) : data.etapas)
            setStatusLista("pronto")
          } else if (exibirErro) setStatusLista("erro")
        })
        .catch(() => {
          if (minha === sequenciaLista.current && exibirErro) setStatusLista("erro")
        })
    },
    [cliente, lojaId],
  )

  const carregarDetalhe = useCallback(
    (id: string, exibirErro: boolean) => {
      const minha = ++sequenciaDetalhe.current
      cliente
        .GET("/lojas/{loja_id}/leads/{lead_id}", { params: { path: { loja_id: lojaId, lead_id: id } } })
        .then(({ data }) => {
          if (minha !== sequenciaDetalhe.current) return
          if (data) {
            setDetalhe(data)
            setStatusDetalhe("pronto")
          } else if (exibirErro) setStatusDetalhe("erro")
        })
        .catch(() => {
          if (minha === sequenciaDetalhe.current && exibirErro) setStatusDetalhe("erro")
        })
    },
    [cliente, lojaId],
  )

  /** Marca a conversa como vista pelo login: some a Nova e o contador na hora, e o servidor guarda por login. */
  const marcarVisto = useCallback(
    (id: string) => {
      setColunas((cs) => comVisto(cs, id))
      cliente
        .POST("/lojas/{loja_id}/leads/{lead_id}/visto", { params: { path: { loja_id: lojaId, lead_id: id } } })
        .then(() => avisarVistoGravado())
        .catch(() => {})
    },
    [cliente, lojaId],
  )
  const marcarVistoRef = useRef(marcarVisto)
  useEffect(() => {
    marcarVistoRef.current = marcarVisto
  })

  /** Tira o lead da lista e, se era a conversa aberta, fecha o detalhe. */
  const removerDaTela = useCallback((id: string) => {
    setColunas((cs) => cs.map((col) => ({ ...col, leads: col.leads.filter((l) => l.id !== id) })))
    setDetalhe((d) => (d && d.card.id === id ? null : d))
    onLeadRemovidoRef.current?.(id)
  }, [])

  // Vendedores da loja (para o nome do dono nos eventos de mudança de dono).
  useEffect(() => {
    if (ehVendedor) return
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/vendedores", { params: { path: { loja_id: lojaId } } })
      .then(({ data }) => {
        if (ativo && data) setVendedores(data.vendedores)
      })
      .catch(() => {})
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, ehVendedor])

  // Abrir a conversa é vê-la.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (leadId) marcarVisto(leadId)
  }, [leadId, marcarVisto])

  // Conversa aberta.
  useEffect(() => {
    sequenciaDetalhe.current++
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setDetalhe(null)
    if (!leadId) return
    setStatusDetalhe("carregando")
    carregarDetalhe(leadId, true)
  }, [leadId, carregarDetalhe])

  // Lista + tempo real.
  useEffect(() => {
    carregarLista(true)
    const fechar = assinar(
      lojaId,
      (evento) => {
        const voltou = offline.current
        offline.current = false
        setTempoRealOk(true)
        if (voltou) {
          carregarLista(false)
          if (leadIdRef.current) carregarDetalhe(leadIdRef.current, false)
        }
        aplicarEvento(evento)
      },
      {
        onErro: () => {
          offline.current = true
          setTempoRealOk(false)
        },
      },
    )
    const contador = sequenciaLista
    return () => {
      contador.current++
      fechar()
    }

    function aplicarEvento(evento: EventoPainel) {
      if (evento.evento === "LeadRemovido") {
        removerDaTela(evento.lead_id)
        return
      }
      const atual = leadIdRef.current === evento.lead_id
      const atualizarCard = (fn: (c: CardLead) => CardLead) => {
        setColunas((cs) => cs.map((col) => ({ ...col, leads: col.leads.map((l) => (l.id === evento.lead_id ? fn(l) : l)) })))
        setDetalhe((d) => (d && d.card.id === evento.lead_id ? { ...d, card: fn(d.card) } : d))
      }

      if (evento.evento === "MensagemNova") {
        setAtividade((a) => ({ ...a, [evento.lead_id]: evento.em }))
        if (!conversasRef.current.some((c) => c.id === evento.lead_id)) carregarLista(false)
        if (evento.autor === "cliente") {
          const meu = meuVendedorIdRef.current
          if (atual) marcarVistoRef.current(evento.lead_id) // com a conversa aberta, conta como vista na hora
          else if (meu) {
            atualizarCard((c) =>
              c.vendedor_id === meu ? { ...c, pendencia: { ...c.pendencia, nao_vistas: c.pendencia.nao_vistas + 1 } } : c,
            )
          }
        }
        const nova = mensagemDeEvento(evento, ++sequenciaMensagem.current)
        setDetalhe((d) =>
          d && d.card.id === evento.lead_id ? { ...d, mensagens: incorporarMensagem(d.mensagens, nova) } : d,
        )
      } else if (evento.evento === "DonoMudou") {
        const meu = meuVendedorIdRef.current
        atualizarCard((c) => aplicarDono(c, evento, vendedoresRef.current, meu))
        if (atual && evento.vendedor_id && evento.vendedor_id === meu) marcarVistoRef.current(evento.lead_id)
        // Uma recarga só quando a lista não basta:
        // - lead que a lista não conhece;
        // - dono que a lista de vendedores não conhece (o vendedor não a tem; o do gerente é novo): o nome vem da lista de conversas;
        // - conversa passada a outro vendedor: a "Nova (Ana)" do gerente e o que o vendedor deixa de ver vêm do servidor.
        const desconhecido = !conversasRef.current.some((c) => c.id === evento.lead_id)
        const outroVendedor = !!evento.vendedor_id && evento.vendedor_id !== meu
        const donoSemNome = !!evento.vendedor_id && !vendedoresRef.current.some((v) => v.id === evento.vendedor_id)
        if (desconhecido || outroVendedor || donoSemNome) carregarLista(false)
        if (atual) carregarDetalhe(evento.lead_id, false) // handoff e motivo podem ter mudado
      } else if (evento.evento === "EtapaMudou") {
        if (!conversasRef.current.some((c) => c.id === evento.lead_id)) carregarLista(false)
        atualizarCard((c) => ({ ...c, etapa: evento.para, etapa_desde: evento.em }))
      }
    }
  }, [lojaId, assinar, carregarLista, carregarDetalhe, removerDaTela])

  // assumir e devolver devolvem o card com a pendência vazia: a da lista (só o `GET /leads` a calcula) fica
  const trocarCard = useCallback((novo: CardLead) => {
    setColunas((cs) => cs.map((col) => ({ ...col, leads: col.leads.map((l) => (l.id === novo.id ? mesclarCard(l, novo) : l)) })))
    setDetalhe((d) => (d && d.card.id === novo.id ? { ...d, card: novo } : d))
  }, [])

  /**
   * Assume a conversa aberta. O servidor usa o login (vendedor: ele mesmo; gerente: o vendedor ligado a ele, que
   * nasce na primeira vez), por isso o corpo vai vazio. Devolve o card, para quem chamou saber quem assumiu.
   */
  const assumir = useCallback(
    async (): Promise<CardLead | null> => {
      if (!leadId) return null
      setOcupado(true)
      try {
        const { data, error } = await cliente.POST("/lojas/{loja_id}/leads/{lead_id}/assumir", {
          params: { path: { loja_id: lojaId, lead_id: leadId } },
          body: {},
        })
        if (data) {
          trocarCard(data)
          carregarDetalhe(leadId, false)
          return data
        }
        toast.erro("Não foi possível assumir a conversa", { descricao: mensagemDeErro(error) })
        carregarDetalhe(leadId, false)
        return null
      } catch {
        toast.erro("Não foi possível assumir a conversa", { descricao: "Falha de conexão com o servidor." })
        return null
      } finally {
        setOcupado(false)
      }
    },
    [cliente, lojaId, leadId, toast, trocarCard, carregarDetalhe],
  )

  const devolver = useCallback(async () => {
    if (!leadId) return
    setOcupado(true)
    try {
      const { data, error } = await cliente.POST("/lojas/{loja_id}/leads/{lead_id}/devolver", {
        params: { path: { loja_id: lojaId, lead_id: leadId } },
      })
      if (data) {
        trocarCard(data)
        carregarDetalhe(leadId, false)
      } else {
        toast.erro("Não foi possível devolver para a IA", { descricao: mensagemDeErro(error) })
        carregarDetalhe(leadId, false)
      }
    } catch {
      toast.erro("Não foi possível devolver para a IA", { descricao: "Falha de conexão com o servidor." })
    } finally {
      setOcupado(false)
    }
  }, [cliente, lojaId, leadId, toast, trocarCard, carregarDetalhe])

  /** Reseta a conversa aberta: apaga lead, mensagens e memória da IA (não tem volta). */
  const resetar = useCallback(async () => {
    if (!leadId) return
    setOcupado(true)
    try {
      const { error, response } = await cliente.DELETE("/lojas/{loja_id}/leads/{lead_id}", {
        params: { path: { loja_id: lojaId, lead_id: leadId } },
      })
      if (response.ok) {
        removerDaTela(leadId)
        toast.sucesso("Conversa apagada", {
          descricao: "Se o cliente escrever de novo, a IA começa um atendimento do zero.",
        })
      } else {
        toast.erro("Não foi possível apagar a conversa", { descricao: mensagemDeErro(error) })
      }
    } catch {
      toast.erro("Não foi possível apagar a conversa", { descricao: "Falha de conexão com o servidor." })
    } finally {
      setOcupado(false)
    }
  }, [cliente, lojaId, leadId, toast, removerDaTela])

  /** Envia a resposta do vendedor. Devolve true se foi aceita (o campo pode ser limpo). */
  const enviar = useCallback(
    async (texto: string): Promise<boolean> => {
      if (!leadId) return false
      try {
        const { data, error } = await cliente.POST("/lojas/{loja_id}/leads/{lead_id}/mensagens", {
          params: { path: { loja_id: lojaId, lead_id: leadId } },
          body: { texto },
        })
        if (!data) {
          toast.erro("Não foi possível enviar a mensagem", { descricao: mensagemDeErro(error) })
          return false
        }
        const { mensagem, enviada } = data
        setDetalhe((d) => (d && d.card.id === leadId ? { ...d, mensagens: incorporarMensagem(d.mensagens, mensagem) } : d))
        setAtividade((a) => ({ ...a, [leadId]: mensagem.criada_em }))
        if (!enviada) setSemCanal((s) => new Set(s).add(mensagem.id))
        return true
      } catch {
        toast.erro("Não foi possível enviar a mensagem", { descricao: "Falha de conexão com o servidor." })
        return false
      }
    },
    [cliente, lojaId, leadId, toast],
  )

  const recarregar = useCallback(() => {
    setStatusLista("carregando")
    carregarLista(true)
    if (leadId) {
      setStatusDetalhe("carregando")
      carregarDetalhe(leadId, true)
    }
  }, [carregarLista, carregarDetalhe, leadId])

  return {
    conversas,
    statusLista,
    vendedores,
    detalhe,
    statusDetalhe,
    tempoRealOk,
    ocupado,
    semCanal,
    assumir,
    devolver,
    resetar,
    enviar,
    recarregar,
  }
}
